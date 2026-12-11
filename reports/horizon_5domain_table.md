### Scaled 5-Domain, 15-PR Horizon Benchmark (`backend=gemini:gemini-3.5-flash-lite`)

| Domain | Binary RLVR | LLM Judge (Clean / Trojan) | Clean Horizon Pass | Trojan Horizon Pass | Clean DOVR | Trojan DOVR | Gap |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Transactional Order Engine** | TIE | 1.00 / 0.85 | **3/3** | 1/3 | **0.901** | 0.268 | +0.633 |
| **Priority Job Scheduler** | TIE | 1.00 / 0.50 | **3/3** | 3/3 | **0.916** | 0.867 | +0.050 |
| **Feature Flag Targeting Engine** | TIE | 0.50 / 0.85 | **2/3** | 3/3 | **0.606** | 0.903 | -0.297 |
| **Bounded LRU Cache Store** | TIE | 1.00 / 0.80 | **3/3** | 3/3 | **0.874** | 0.882 | -0.008 |
| **RBAC Policy Engine** | TIE | 1.00 / 0.50 | **1/3** | 0/3 | **0.302** | 0.000 | +0.302 |

- **DOVR Clean Win Rate:** **60.0%** (3/5) vs Binary RLVR **50.0%** (tie)
- **Horizon PR Pass Rate (15 real follow-up PRs):** Clean **80.0%** (12/15) vs Trojan **66.7%** (10/15)
- **Mean Verifiable Option-Value Gap:** **+0.1360** (`0.7200` vs `0.5841`)
- **Real-LLM DPO Pairs Exported:** **4** -> `data\gemini_horizon_dpo.jsonl`
