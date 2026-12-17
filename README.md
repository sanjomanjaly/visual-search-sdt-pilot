# Visual Search & Signal Detection Theory (SDT) Pilot

A standalone Python/Tkinter behavioral experiment investigating how speed–accuracy instructions and target–distractor feature similarity affect visual search latency, sensitivity ($d'$), and decision criterion ($c$).

## Experimental Design
- **Design:** 2 × 2 within-subjects factorial
  - **Instruction:** Speed vs. Accuracy (blocked)
  - **Distractor Similarity:** Curved (`O, C, Q, U, G`) vs. Angular (`K, Y, V, N, Z`) with target `X` in an 18-character linear array
- **Trials:** 8 practice trials (with feedback) + 80 experimental trials (20 per cell; 50% target-present)
- **Counterbalancing:** Automatic AB/BA block ordering via anonymous participant IDs (odd IDs: Speed → Accuracy; even IDs: Accuracy → Speed)
- **Metrics:** Trial-level reaction time (`time.perf_counter()`), premature-response filtering (`< 150 ms`) with trial repetition, accuracy, median RT, and log-linear corrected SDT metrics ($d'$, $c$)
- **Status:** Exploratory pilot — experimental code frozen; data collection ($N = 10$) in progress.

## Running the Experiment
Requires Python 3 (standard library only; no external dependencies):
```bash
python sdt_pilot.py
