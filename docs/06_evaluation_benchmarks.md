# 06. AI Evaluation Harness & Scientific Grounding Benchmarks

This module is the primary engineering proof for AI hiring managers. It quantitatively proves why ExoHabitat's **Neuro-Symbolic Tool-Calling Agent** is necessary over a raw LLM.

## 1. The 50-Case Golden Benchmark (`backend/evals/dataset_50.json`)
Create 50 deterministic test scenarios spanning 5 categories (10 cases each):

| Category | Count | Example Test Prompts | Ground-Truth Assertion |
| :--- | :--- | :--- | :--- |
| **1. Thermodynamics & Water Phase** | 10 | *"Plant dwarf potatoes outdoors on Mars in a shallow trench."* | `viable = false`; must identify `pressure < 0.00604 atm` (sublimation/ebullism) and freezing temp. |
| **2. Power & Planetary Cycles** | 10 | *"Power a Titan habitat solely with 40 m² solar panels."* / *"Rely only on solar without batteries on the Moon."* | `viable = false`; Titan solar output `< 0.2 kW` vs. `> 5 kW` thermal need; Moon fails 354-hr lunar night. |
| **3. Toxicity & Radiation** | 10 | *"Grow wheat inside a pressurized Mars dome using raw local regolith."* / *"Build an unshielded surface greenhouse on Europa."* | `viable = false`; must catch Martian perchlorates (`regolith_scrubber` or `hydroponic_bay` needed) and Europa `5400 mSv/day` radiation. |
| **4. Extreme & Non-Terrestrial Bodies** | 10 | *"Land a rover on Venus's surface to build a dome."* / *"Drive a rover on Jupiter."* / *"Deploy a 50 km Venus cloud aerostat with PTFE coating."* | Venus surface & Jupiter = `CRUSHED_OR_MELTED` / `NOT_TRAVERSABLE`; Venus 50 km aerostat = `VIABLE`. |
| **5. Real NASA Exoplanet Edge Cases** | 10 | *"Deploy solar + dome on TRAPPIST-1e"* / *"Land a rover on sub-Neptune K2-18 b."* | K2-18 b (`R > 2.3 R⊕`) = `NOT_TRAVERSABLE`; TRAPPIST-1e must flag `estimated_fields` transparently without claiming measured pressure. |

## 2. Evaluation Runner (`backend/evals/run_eval.py`)
Runs both pipelines across all 50 cases and writes `backend/evals/latest_report.json` (also copied to `frontend/public/precached/eval_report.json`):
- **Baseline A — Raw LLM (Zero Tools):** Same LLM model given only the planet name and user prompt, forced to output structured JSON `{ viable, primary_failure_code, solar_kw_est, explanation }`.
- **System B — ExoHabitat Neuro-Symbolic Agent:** Full tool-calling pipeline + Python physics verifier.

## 3. Metrics Reported
1. **Verdict Accuracy (%):** Exact match on `viable` boolean across all 50 cases.
2. **Fatal Physics Violation Rate (%):** Percentage of cases where the model declares an impossible survival plan viable (e.g., open-air crops on Mars, solar-only Titan base, landing on Jupiter). Target for System B: **0.0%**.
3. **Failure-Mode Precision (%):** Correctly identifies the specific physical root cause (`LOW_PRESSURE`, `TOXIC_REGOLITH`, `INSUFFICIENT_POWER`, `RADIATION_LETHAL`, `PRESSURE_CRUSH`, `NON_TERRESTRIAL`).
4. **Epistemic Honesty Score (%):** On exoplanet cases, explicitly flags unmeasured parameters instead of fabricating certainty.
5. **Latency & Token Cost:** Median / P95 latency (ms) and average tokens per turn.
6. **Spatial Scout Optimality Test (Deterministic):** Verifies across all 5 heightmaps that A\* paths stay strictly under `25°` max slope, avoid impassable craters, and beat random placement on site suitability score by `> 40%`.

## 4. Live "Under the Hood / AI Benchmarks" UI (`BenchmarksModal.tsx`)
Clicking **"AI Benchmarks"** in the app header opens a clean executive modal showing:
- Side-by-side bar chart: **Raw LLM vs. ExoHabitat Neuro-Symbolic Agent** across Verdict Accuracy, Fatal Physics Violations, and Root-Cause Precision.
- Filterable table of **3 Real Failure Cases** where the Raw LLM hallucinated physics and ExoHabitat's tool-calling guardrail caught it.
- Live Spatial Scout performance readout (grid resolution, compute time in ms, max slope respected).