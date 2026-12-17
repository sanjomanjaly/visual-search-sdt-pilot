# Visual Search & Signal Detection Theory (SDT) Pilot

A standalone Python/Tkinter behavioral experiment measuring how **target–distractor feature similarity** and **speed–accuracy instructions** jointly affect visual search latency, perceptual sensitivity ($d'$), and decision criterion ($c$).

> **Project Status:** Experimental code frozen at release **`v1.0`** prior to data collection. Formal pilot testing with $N = 10$ naive adult volunteers (800 experimental trials) is the next phase, followed by a reproducible Python analysis script (`analyze_pilot.py`) and exploratory report.

---

## Experimental Design

| Parameter | Specification |
| :--- | :--- |
| **Design** | 2 × 2 within-subjects factorial |
| **Factor 1 — Instruction** | **Speed** vs. **Accuracy** (blocked) |
| **Factor 2 — Feature Similarity** | **Curved** distractors (`O, C, Q, U, G`) vs. **Angular** distractors (`K, Y, V, N, Z`) |
| **Target & Array** | Target letter **`X`** in an 18-character horizontal monospace array (50% target-present) |
| **Trials per Session** | 8 practice trials (with feedback) + 80 experimental trials (20 per cell; ~7–10 min) |
| **Counterbalancing** | Automated AB/BA block ordering via anonymous ID (odd: Speed → Accuracy; even: Accuracy → Speed) |
| **Primary Metrics** | Trial-level RT, median/mean RT, accuracy, and log-linear corrected $d'$ and $c$ (Hautus, 1995) |

---

## Psychophysical & Methodological Controls

* **Zero External Dependencies:** Built solely on the Python standard library (`tkinter`, `csv`, `random`, `statistics`, `time`, `pathlib`) and compiled into a standalone Windows executable (`SDT_Pilot.exe`) via PyInstaller.
* **DPI-Adaptive Display:** Full-screen dark-mode interface (`Consolas` bold) dynamically scales the 18-character array within 80% of screen width so stimuli never wrap or clip across display resolutions.
* **High-Resolution Timing & Artifact Filtering:** Stimulus-to-response latency is recorded using monotonic `time.perf_counter()` after a variable central `+` fixation delay. Responses faster than `150 ms` are flagged as premature and automatically repeated; held-key auto-repeats are ignored.
* **Privacy & Voluntary Withdrawal:** No personally identifiable information is stored—only the anonymous participant ID, keypresses, and reaction times are logged locally, and pressing `ESC` opens a withdrawal confirmation prompt on every screen.

---

## Task Interface Walkthrough

### 1. Anonymous ID Entry & Automatic Counterbalancing
Prompts for a standardized anonymous ID (e.g., `P001`), which configures the output folder and deterministically assigns block order.

![ID Entry Screen](Screenshot/01_id_entry.png)

### 2. Voluntary Consent & Block Assignment Check
Displays task structure, privacy guarantees, withdrawal instructions, and the assigned AB/BA block sequence before consent is confirmed with `SPACE`.

![Consent Screen](Screenshot/02_consent.png)

### 3. Practice Block Instructions
Introduces the `Y` (target present) / `N` (target absent) response keys, central `+` fixation cue, and brief accuracy feedback across 8 warm-up trials.

![Practice Block Screen](Screenshot/03_practice.png)

### 4. Pre-Trial Fixation Cue
Displays a variable central fixation cross (`+`) before each stimulus array to standardize gaze and filter premature responses (`< 150 ms`).

![Fixation Cross Screen](Screenshot/04_start.png)

### 5. Experimental Stimulus Display
Example of a low-similarity **Curved** target-absent trial (`O, C, Q, U, G`, no target `X`) rendered in high-contrast monochrome with a low-salience withdrawal footer.

![Curved Stimulus Trial](Screenshot/05_stimulus_angular.png)

---

## Running the Experiment

### Option A: Standalone Windows Executable (Recommended)
Download **`SDT_Pilot.exe`** from the **[Releases](https://github.com/sanjomanjaly/visual-search-sdt-pilot/releases)** page (`v1.0`) and double-click to run. Results save automatically to a local `results/` directory alongside the executable.

### Option B: Run from Source (Python 3)
No `pip` packages required:
```bash
python sdt_pilot.py
```

---

## Output Data Format

Each session writes two CSV files to `results/<PARTICIPANT_ID>/` (auto-incrementing `_run2`, etc., to prevent accidental overwrites):

* **`trials.csv`** — Trial-level log including participant ID, block order, phase, instruction, distractor type, fixation delay, target presence/position, stimulus string, response key, SDT outcome (`Hit`, `Miss`, `False Alarm`, `Correct Rejection`), premature-attempt count, and RT (seconds).
* **`summary.csv`** — Condition-level and overall accuracy, mean/median RT, corrected Hit Rate, corrected False Alarm Rate, sensitivity ($d'$), decision criterion ($c$), and session completion status (`completed` / `withdrawn`).

---

## Repository Roadmap

- [x] Build and validate 2 × 2 Tkinter visual-search & SDT experiment (`sdt_pilot.py`)
- [x] Package frozen standalone Windows build (`v1.0` Release)
- [ ] Collect pilot data from $N = 10$ naive adult volunteers (`P001`–`P010`)
- [ ] Add reproducible group-analysis script (`analyze_pilot.py`), figures, and exploratory pilot report
