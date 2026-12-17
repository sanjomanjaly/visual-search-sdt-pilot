import sys
import csv
import random
import re
import time
import tkinter as tk
from tkinter import font as tkfont
from datetime import datetime
from pathlib import Path
from statistics import NormalDist, median

# ---------------- EXPERIMENTAL CONFIGURATION (FREEZE BEFORE DATA COLLECTION) ----------------
TARGET = "X"
GRID_SIZE = 18
DISTRACTOR_SETS = {
    "curved": ["O", "C", "Q", "U", "G"],
    "angular": ["K", "Y", "V", "N", "Z"],
}

PRACTICE_PER_DISTRACTOR = 4     # 4 curved (2T/2F) + 4 angular (2T/2F) = 8 practice trials
TRIALS_PER_CELL = 20            # 20 per (instruction x distractor) = 40/block, 80 total
FIXATION_MIN_SEC = 0.45
FIXATION_MAX_SEC = 0.90
MIN_VALID_RT_SEC = 0.150
ITI_MS = 400
PRACTICE_FEEDBACK_MS = 850
PREMATURE_WARNING_MS = 1200

BG_COLOR = "#181818"
FG_COLOR = "#F5F5F5"
MUTED_COLOR = "#A8A8A8"
ACCENT_COLOR = "#64B5F6"
WARN_COLOR = "#EF5350"
OK_COLOR = "#81C784"


def parse_participant_id(raw_id):
    cleaned = raw_id.strip().upper()
    match = re.fullmatch(r"P(\d{3,4})", cleaned)
    if not match:
        return None, None
    num = int(match.group(1))
    # AB/BA counterbalancing: odd IDs -> Speed first, even IDs -> Accuracy first
    block_order = ("speed", "accuracy") if num % 2 == 1 else ("accuracy", "speed")
    return cleaned, block_order


def build_block_schedule(trials_per_distractor):
    half = trials_per_distractor // 2
    schedule = []
    for distractor_type in ("curved", "angular"):
        for _ in range(half):
            schedule.append((distractor_type, True))
            schedule.append((distractor_type, False))
    random.shuffle(schedule)
    return schedule


def generate_stimulus(distractor_type, has_target):
    pool = DISTRACTOR_SETS[distractor_type]
    row = [random.choice(pool) for _ in range(GRID_SIZE)]
    pos = -1
    if has_target:
        pos = random.randint(0, GRID_SIZE - 1)
        row[pos] = TARGET
    return " ".join(row), pos


def classify_trial(has_target, responded_yes):
    if has_target and responded_yes:
        return "Hit"
    if not has_target and responded_yes:
        return "False Alarm"
    if has_target and not responded_yes:
        return "Miss"
    return "Correct Rejection"


def compute_sdt_metrics(counts):
    present_n = counts["Hit"] + counts["Miss"]
    absent_n = counts["False Alarm"] + counts["Correct Rejection"]
    # Hautus (1995) log-linear correction handles 0 or 1 hit/FA rates cleanly
    hit_rate = (counts["Hit"] + 0.5) / (present_n + 1.0)
    fa_rate = (counts["False Alarm"] + 0.5) / (absent_n + 1.0)
    norm = NormalDist()
    z_hit = norm.inv_cdf(hit_rate)
    z_fa = norm.inv_cdf(fa_rate)
    d_prime = z_hit - z_fa
    criterion_c = -0.5 * (z_hit + z_fa)
    return hit_rate, fa_rate, d_prime, criterion_c


def make_output_dir(participant_id):
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
    else:
        app_dir = Path(__file__).resolve().parent

    base_dir = app_dir / "results"
    base_dir.mkdir(exist_ok=True)
    candidate = base_dir / participant_id
    run_idx = 2
    while candidate.exists():
        candidate = base_dir / f"{participant_id}_run{run_idx}"
        run_idx += 1
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate

class SDTPilotApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Visual Search & Signal Detection Pilot")
        self.root.configure(bg=BG_COLOR)
        self.root.attributes("-fullscreen", True)
        self.root.focus_force()

        self.screen_w = self.root.winfo_screenwidth()

        # Fit 18 spaced characters safely within 80% of screen width at any DPI
        stim_px = max(20, min(52, int(self.screen_w / 32)))
        self.stim_font = tkfont.Font(family="Consolas", size=-stim_px, weight="bold")
        sample_str = " ".join(["W"] * GRID_SIZE)
        while self.stim_font.measure(sample_str) > int(self.screen_w * 0.80) and stim_px > 14:
            stim_px -= 2
            self.stim_font.configure(size=-stim_px)

        self.fix_font = tkfont.Font(family="Consolas", size=-(stim_px + 12), weight="bold")
        self.title_font = tkfont.Font(family="Segoe UI", size=-30, weight="bold")
        self.body_font = tkfont.Font(family="Segoe UI", size=-20)
        self.small_font = tkfont.Font(family="Segoe UI", size=-16)

        # Session state
        self.state = "id_entry"
        self.resume_state = None
        self.held_keys = set()
        self.pending_after_id = None

        self.participant_id = None
        self.block_order = None
        self.session_start_perf = None
        self.session_start_iso = None
        self.trial_records = []

        # Block / trial cursors
        self.phases = []
        self.phase_idx = 0
        self.trial_idx = 0
        self.global_trial_counter = 0
        self.current_attempt = 0
        self.current_fixation_delay = 0.0
        self.current_distractor_type = None
        self.current_has_target = False
        self.current_stimulus = ""
        self.current_target_pos = -1
        self.stim_onset = 0.0

        # Centered content container
        self.container = tk.Frame(self.root, bg=BG_COLOR)
        self.container.place(relx=0.5, rely=0.5, anchor="center")

        self.footer_label = tk.Label(
            self.root,
            text="Press ESC at any time to withdraw",
            bg=BG_COLOR,
            fg="#5A5A5A",
            font=self.small_font,
        )
        self.footer_label.place(relx=0.5, rely=0.96, anchor="center")

        self.root.bind("<KeyPress>", self.on_key_press)
        self.root.bind("<KeyRelease>", self.on_key_release)
        self.root.bind("<FocusOut>", lambda _e: self.held_keys.clear())
        self.root.protocol("WM_DELETE_WINDOW", self.on_window_close)

        self.show_id_screen()

    # ---------------- UI HELPERS ----------------
    def clear_container(self):
        self.cancel_timer()
        for widget in self.container.winfo_children():
            widget.destroy()

    def cancel_timer(self):
        if self.pending_after_id is not None:
            try:
                self.root.after_cancel(self.pending_after_id)
            except tk.TclError:
                pass
            self.pending_after_id = None

    def schedule_timer(self, ms, callback):
        self.cancel_timer()
        self.pending_after_id = self.root.after(ms, callback)

    def on_window_close(self):
        if self.state != "done" and self.trial_records:
            self.export_data(status="withdrawn")
        self.root.destroy()

    # ---------------- SCREENS ----------------
    def show_id_screen(self):
        self.clear_container()
        self.state = "id_entry"

        tk.Label(
            self.container,
            text="Visual Search & Signal Detection Study",
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.title_font,
        ).pack(pady=(0, 18))

        tk.Label(
            self.container,
            text="Enter Anonymous Participant ID (e.g., P001, P901):",
            bg=BG_COLOR,
            fg=MUTED_COLOR,
            font=self.body_font,
        ).pack(pady=(0, 12))

        self.id_var = tk.StringVar()
        self.id_entry = tk.Entry(
            self.container,
            textvariable=self.id_var,
            font=self.title_font,
            width=12,
            justify="center",
            bg="#262626",
            fg=FG_COLOR,
            insertbackground=FG_COLOR,
            relief="flat",
        )
        self.id_entry.pack(pady=(0, 10), ipady=6)
        self.id_entry.focus_set()
        self.id_entry.bind("<Return>", lambda _e: self.submit_id())

        self.id_error_label = tk.Label(
            self.container,
            text="",
            bg=BG_COLOR,
            fg=WARN_COLOR,
            font=self.small_font,
        )
        self.id_error_label.pack(pady=(0, 14))

        tk.Button(
            self.container,
            text="Continue",
            command=self.submit_id,
            font=self.body_font,
            bg=ACCENT_COLOR,
            fg="#111111",
            activebackground="#90CAF9",
            relief="flat",
            padx=24,
            pady=6,
            cursor="hand2",
        ).pack()

    def submit_id(self):
        pid, order = parse_participant_id(self.id_var.get())
        if pid is None:
            self.id_error_label.config(text="Invalid ID. Use 'P' followed by 3-4 digits (e.g., P001, P901).")
            return
        self.participant_id = pid
        self.block_order = order
        self.build_session_phases()
        self.show_consent_screen()

    def build_session_phases(self):
        self.phases = [
            {
                "phase": "practice",
                "block_num": 0,
                "instruction": "practice",
                "schedule": build_block_schedule(PRACTICE_PER_DISTRACTOR),
            },
            {
                "phase": "experimental",
                "block_num": 1,
                "instruction": self.block_order[0],
                "schedule": build_block_schedule(TRIALS_PER_CELL),
            },
            {
                "phase": "experimental",
                "block_num": 2,
                "instruction": self.block_order[1],
                "schedule": build_block_schedule(TRIALS_PER_CELL),
            },
        ]

    def show_consent_screen(self):
        self.clear_container()
        self.state = "consent"
        self.root.focus_force()

        order_text = f"{self.block_order[0].capitalize()} -> {self.block_order[1].capitalize()}"
        consent_text = (
            "PARTICIPANT INFORMATION & VOLUNTARY CONSENT\n\n"
            "This is a non-clinical exploratory visual-search study examining how\n"
            "speed-accuracy instructions and letter similarity affect target detection.\n\n"
            "• Task: Search an 18-letter line for the target 'X' and press Y (present) or N (absent).\n"
            "• Structure: 8 practice trials + 80 experimental trials (2 blocks, ~12–15 minutes).\n"
            "• Privacy: Only your anonymous ID, keypresses, and reaction times are recorded.\n"
            "• Voluntary: You may stop and withdraw at any time by pressing ESC.\n\n"
            f"Assigned ID: {self.participant_id}   |   Block Order: {order_text}\n\n"
            "Press SPACE to confirm you are an adult volunteer and consent to begin.\n"
            "Press ESC to decline and exit."
        )

        tk.Label(
            self.container,
            text=consent_text,
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.body_font,
            justify="left",
        ).pack()

    def show_phase_instructions(self):
        self.clear_container()
        self.state = "instructions"
        phase_info = self.phases[self.phase_idx]
        inst = phase_info["instruction"]
        n_trials = len(phase_info["schedule"])

        if inst == "practice":
            heading = f"PRACTICE BLOCK ({n_trials} trials)"
            body = (
                f"Find whether the letter '{TARGET}' is hidden in each 18-letter line.\n\n"
                "• Press  Y  if 'X' IS present.\n"
                "• Press  N  if 'X' is NOT present.\n\n"
                "A '+' will appear briefly at the center before each line.\n"
                "Wait until the letters appear before pressing a key.\n"
                "You will see brief accuracy feedback during practice.\n\n"
                "Press SPACE to start practice."
            )
            accent = ACCENT_COLOR
        elif inst == "speed":
            heading = f"BLOCK {phase_info['block_num']} of 2 — PRIORITIZE SPEED ({n_trials} trials)"
            body = (
                "Instruction: RESPOND AS FAST AS POSSIBLE.\n\n"
                f"Decide quickly whether '{TARGET}' is present (Y) or absent (N).\n"
                "Keep your responses rapid without pressing before the letters appear.\n"
                "No trial-by-trial feedback will be shown.\n\n"
                "Press SPACE when ready to begin."
            )
            accent = "#FFB74D"
        else:
            heading = f"BLOCK {phase_info['block_num']} of 2 — PRIORITIZE ACCURACY ({n_trials} trials)"
            body = (
                "Instruction: RESPOND AS ACCURATELY AS POSSIBLE.\n\n"
                f"Take the time you need to verify whether '{TARGET}' is present (Y) or absent (N).\n"
                "Aim to avoid misses and false alarms.\n"
                "No trial-by-trial feedback will be shown.\n\n"
                "Press SPACE when ready to begin."
            )
            accent = OK_COLOR

        tk.Label(
            self.container,
            text=heading,
            bg=BG_COLOR,
            fg=accent,
            font=self.title_font,
        ).pack(pady=(0, 22))

        tk.Label(
            self.container,
            text=body,
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.body_font,
            justify="center",
        ).pack()

    def show_break_screen(self):
        self.clear_container()
        self.state = "break"

        tk.Label(
            self.container,
            text="Short Rest Break",
            bg=BG_COLOR,
            fg=ACCENT_COLOR,
            font=self.title_font,
        ).pack(pady=(0, 18))

        tk.Label(
            self.container,
            text=(
                "Block 1 is complete. Rest your eyes for a moment.\n"
                "The next block will use the other speed/accuracy instruction.\n\n"
                "Press SPACE when ready to view Block 2 instructions."
            ),
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.body_font,
            justify="center",
        ).pack()

    def show_withdraw_confirmation(self):
        self.resume_state = self.state
        self.clear_container()
        self.state = "confirm_exit"

        tk.Label(
            self.container,
            text="Withdraw From Study?",
            bg=BG_COLOR,
            fg=WARN_COLOR,
            font=self.title_font,
        ).pack(pady=(0, 18))

        tk.Label(
            self.container,
            text="Press  Y  to withdraw and exit.\nPress  N  to return to the task.",
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.body_font,
            justify="center",
        ).pack()

    # ---------------- TRIAL ENGINE ----------------
    def start_next_trial(self, mode="new"):
        phase_info = self.phases[self.phase_idx]
        if self.trial_idx >= len(phase_info["schedule"]):
            self.advance_phase()
            return

        if mode == "new":
            self.current_attempt = 1
            self.global_trial_counter += 1
        elif mode == "repeat":
            self.current_attempt += 1

        d_type, has_target = phase_info["schedule"][self.trial_idx]
        self.current_distractor_type = d_type
        self.current_has_target = has_target
        self.current_stimulus, self.current_target_pos = generate_stimulus(d_type, has_target)
        self.current_fixation_delay = random.uniform(FIXATION_MIN_SEC, FIXATION_MAX_SEC)

        self.clear_container()
        self.state = "iti"
        self.schedule_timer(ITI_MS, self.show_fixation)

    def show_fixation(self):
        self.clear_container()
        self.state = "fixation"

        tk.Label(
            self.container,
            text="+",
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.fix_font,
        ).pack()

        delay_ms = int(round(self.current_fixation_delay * 1000))
        self.schedule_timer(delay_ms, self.show_stimulus)

    def show_stimulus(self):
        self.clear_container()
        tk.Label(
            self.container,
            text=self.current_stimulus,
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=self.stim_font,
        ).pack()

        self.root.update_idletasks()
        self.stim_onset = time.perf_counter()
        self.state = "stimulus"

    def handle_trial_response(self, response_key):
        elapsed = time.perf_counter() - self.stim_onset
        phase_info = self.phases[self.phase_idx]
        block_order_str = f"{self.block_order[0]}_{self.block_order[1]}"
        is_premature = elapsed < MIN_VALID_RT_SEC

        if is_premature:
            outcome = "Premature"
            is_valid = False
        else:
            outcome = classify_trial(self.current_has_target, response_key == "y")
            is_valid = True

        self.trial_records.append({
            "participant_id": self.participant_id,
            "block_order": block_order_str,
            "phase": phase_info["phase"],
            "block_num": phase_info["block_num"],
            "instruction": phase_info["instruction"],
            "distractor_type": self.current_distractor_type,
            "trial_in_block": self.trial_idx + 1,
            "global_trial": self.global_trial_counter,
            "attempt": self.current_attempt,
            "is_valid": is_valid,
            "fixation_delay_sec": round(self.current_fixation_delay, 3),
            "has_target": self.current_has_target,
            "target_pos": self.current_target_pos,
            "stimulus": self.current_stimulus,
            "response": response_key,
            "outcome": outcome,
            "reaction_time_sec": round(elapsed, 4),
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        })

        if is_premature:
            self.clear_container()
            self.state = "premature_warn"
            tk.Label(
                self.container,
                text=f"Too fast ({elapsed * 1000:.0f} ms)! Wait for the letters to appear.",
                bg=BG_COLOR,
                fg=WARN_COLOR,
                font=self.body_font,
            ).pack()
            self.schedule_timer(PREMATURE_WARNING_MS, lambda: self.start_next_trial(mode="repeat"))
            return

        self.trial_idx += 1

        if phase_info["phase"] == "practice":
            self.clear_container()
            self.state = "feedback"
            is_correct = outcome in ("Hit", "Correct Rejection")
            fb_color = OK_COLOR if is_correct else WARN_COLOR
            tk.Label(
                self.container,
                text=f"{outcome}  ({elapsed:.2f}s)",
                bg=BG_COLOR,
                fg=fb_color,
                font=self.body_font,
            ).pack()
            self.schedule_timer(PRACTICE_FEEDBACK_MS, lambda: self.start_next_trial(mode="new"))
        else:
            self.start_next_trial(mode="new")

    def advance_phase(self):
        self.phase_idx += 1
        self.trial_idx = 0

        if self.phase_idx >= len(self.phases):
            self.finish_session(status="completed")
        elif self.phase_idx == 2:
            self.show_break_screen()
        else:
            self.show_phase_instructions()

    # ---------------- EXPORT & SUMMARY ----------------
    def export_data(self, status):
        if not self.participant_id:
            return None

        out_dir = make_output_dir(self.participant_id)
        trials_path = out_dir / "trials.csv"
        summary_path = out_dir / "summary.csv"

        trial_fields = [
            "participant_id",
            "block_order",
            "phase",
            "block_num",
            "instruction",
            "distractor_type",
            "trial_in_block",
            "global_trial",
            "attempt",
            "is_valid",
            "fixation_delay_sec",
            "has_target",
            "target_pos",
            "stimulus",
            "response",
            "outcome",
            "reaction_time_sec",
            "timestamp",
        ]

        with open(trials_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=trial_fields)
            writer.writeheader()
            writer.writerows(self.trial_records)

        duration_sec = (
            round(time.perf_counter() - self.session_start_perf, 2)
            if self.session_start_perf is not None
            else 0.0
        )
        block_order_str = f"{self.block_order[0]}_{self.block_order[1]}"

        exp_records = [r for r in self.trial_records if r["phase"] == "experimental"]
        summary_rows = []

        cells = [
            ("speed", "curved"),
            ("speed", "angular"),
            ("accuracy", "curved"),
            ("accuracy", "angular"),
            ("overall", "overall"),
        ]

        for inst, d_type in cells:
            if inst == "overall":
                subset = exp_records
            else:
                subset = [
                    r for r in exp_records
                    if r["instruction"] == inst and r["distractor_type"] == d_type
                ]

            valid = [r for r in subset if r["is_valid"]]
            premature = sum(1 for r in subset if not r["is_valid"])

            counts = {"Hit": 0, "Miss": 0, "False Alarm": 0, "Correct Rejection": 0}
            for r in valid:
                counts[r["outcome"]] += 1

            n_valid = len(valid)
            if n_valid > 0:
                correct_n = counts["Hit"] + counts["Correct Rejection"]
                acc_pct = round((correct_n / n_valid) * 100.0, 2)
                hr, far, d_prime, crit_c = compute_sdt_metrics(counts)
                rts = [r["reaction_time_sec"] for r in valid]
                mean_rt = round(sum(rts) / n_valid, 4)
                med_rt = round(median(rts), 4)
                hr, far, d_prime, crit_c = (
                    round(hr, 4),
                    round(far, 4),
                    round(d_prime, 4),
                    round(crit_c, 4),
                )
            else:
                acc_pct = hr = far = d_prime = crit_c = mean_rt = med_rt = ""

            summary_rows.append({
                "participant_id": self.participant_id,
                "block_order": block_order_str,
                "instruction": inst,
                "distractor_type": d_type,
                "valid_trials": n_valid,
                "premature_repeats": premature,
                "hits": counts["Hit"],
                "misses": counts["Miss"],
                "false_alarms": counts["False Alarm"],
                "correct_rejections": counts["Correct Rejection"],
                "accuracy_pct": acc_pct,
                "hit_rate_corrected": hr,
                "fa_rate_corrected": far,
                "d_prime": d_prime,
                "criterion_c": crit_c,
                "mean_rt_sec": mean_rt,
                "median_rt_sec": med_rt,
                "session_duration_sec": duration_sec,
                "status": status,
                "session_start": self.session_start_iso or "",
            })

        summary_fields = list(summary_rows[0].keys())
        with open(summary_path, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=summary_fields)
            writer.writeheader()
            writer.writerows(summary_rows)

        return out_dir, summary_rows

    def finish_session(self, status="completed"):
        self.clear_container()
        self.state = "done"

        result = self.export_data(status=status)
        if result is None:
            self.root.destroy()
            return

        out_dir, summary_rows = result

        if status == "withdrawn":
            self.root.destroy()
            return

        lines = [
            f"Session Complete — {self.participant_id}",
            f"Saved to: {out_dir}",
            "",
            f"{'Condition':<20} {'Acc%':>6} {'Med RT':>8} {'d-prime':>8} {'Crit c':>8}",
            "-" * 56,
        ]
        for row in summary_rows:
            if row["instruction"] == "overall":
                lines.append("-" * 56)
                label = "OVERALL"
            else:
                label = f"{row['instruction'].capitalize()} x {row['distractor_type'].capitalize()}"
            lines.append(
                f"{label:<20} {str(row['accuracy_pct']):>6} "
                f"{str(row['median_rt_sec']):>7}s {str(row['d_prime']):>8} {str(row['criterion_c']):>8}"
            )
        lines.append("\nThank you for participating! Press SPACE or ESC to exit.")

        tk.Label(
            self.container,
            text="\n".join(lines),
            bg=BG_COLOR,
            fg=FG_COLOR,
            font=tkfont.Font(family="Consolas", size=-18),
            justify="left",
        ).pack()

    # ---------------- KEYBOARD HANDLER ----------------
    def on_key_press(self, event):
        key = event.keysym.lower()

        if self.state == "id_entry":
            if key == "escape":
                self.root.destroy()
            return

        # Block Windows keyboard auto-repeat completely
        if key in self.held_keys:
            return
        self.held_keys.add(key)

        if self.state == "done":
            if key in ("space", "escape", "return"):
                self.root.destroy()
            return

        if self.state == "confirm_exit":
            if key == "y":
                if self.trial_records:
                    self.export_data(status="withdrawn")
                self.root.destroy()
            elif key == "n":
                self.resume_after_cancel()
            return

        if key == "escape":
            if self.state == "consent":
                self.root.destroy()
            else:
                self.show_withdraw_confirmation()
            return

        if self.state == "consent":
            if key == "space":
                self.session_start_perf = time.perf_counter()
                self.session_start_iso = datetime.now().isoformat(timespec="seconds")
                self.show_phase_instructions()
        elif self.state == "instructions":
            if key == "space":
                self.start_next_trial(mode="new")
        elif self.state == "break":
            if key == "space":
                self.show_phase_instructions()
        elif self.state == "stimulus":
            if key in ("y", "n"):
                self.handle_trial_response(key)

    def resume_after_cancel(self):
        prev = self.resume_state
        self.resume_state = None
        if prev == "instructions":
            self.show_phase_instructions()
        elif prev == "break":
            self.show_break_screen()
        elif prev == "feedback":
            self.start_next_trial(mode="new")
        elif prev == "premature_warn":
            self.start_next_trial(mode="repeat")
        else:
            # Restart current trial cleanly so pause time never corrupts RT
            self.start_next_trial(mode="resume")

    def on_key_release(self, event):
        self.held_keys.discard(event.keysym.lower())


def main():
    root = tk.Tk()
    SDTPilotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()