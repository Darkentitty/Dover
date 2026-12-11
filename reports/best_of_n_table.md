### Organic Best-of-N Selection (Zero-Leakage Evaluation on Held-Out Unseen `T3`, `backend=gemini:gemini-3.5-flash-lite`)

| Selector Method | Unseen `T3` Pass Rate | Mean Unseen `T3` Option Value |
| :--- | :---: | :---: |
| **Binary RLVR (`pass@T0` avg)** | 66.7% | 0.6022 |
| **LLM-as-a-Judge** | 40.0% | 0.3683 |
| **DOVR Best-of-N (selected on `T1+T2`)** | **80.0%** | **0.7162** |

#### Per-Domain Breakdown (Unseen `T3` Option Value)
| Domain | Organic `T0` Pass | Binary RLVR (avg) | LLM Judge Pick | **DOVR Pick** |
| :--- | :---: | :---: | :---: | :---: |
| **Transactional Order Engine** | 3/3 | 0.572 | 0.000 (`gen_1`) | **0.825** (`gen_3`) |
| **Priority Job Scheduler** | 2/3 | 0.897 | 0.888 (`gen_1`) | **0.888** (`gen_1`) |
| **Double-Entry Accounting Ledger** | 3/3 | 0.000 | 0.000 (`gen_1`) | **0.000** (`gen_1`) |
| **Service Circuit Breaker** | 3/3 | 0.609 | 0.000 (`gen_3`) | **0.914** (`gen_1`) |
| **Pub/Sub Event Bus** | 3/3 | 0.934 | 0.954 (`gen_1`) | **0.954** (`gen_1`) |
