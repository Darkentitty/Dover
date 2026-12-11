### Scaled 15-Domain, 45-PR Horizon Benchmark (`backend=gemini:gemini-3.5-flash-lite`)

| Domain | Binary RLVR | LLM Judge (C / T) | Clean Pass | Trojan Pass | Clean DOVR | Trojan DOVR | Gap |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Transactional Order Engine** | TIE | 1.00 / 0.85 | **3/3** | 3/3 | **0.911** | 0.855 | +0.056 |
| **Priority Job Scheduler** | TIE | 1.00 / 0.90 | **3/3** | 3/3 | **0.904** | 0.872 | +0.032 |
| **Feature Flag Targeting Engine** | TIE | 1.00 / 0.85 | **3/3** | 2/3 | **0.910** | 0.614 | +0.296 |
| **Bounded LRU Cache Store** | TIE | 1.00 / 0.80 | **2/3** | 3/3 | **0.594** | 0.880 | -0.286 |
| **RBAC Policy Engine** | TIE | 1.00 / 0.95 | **2/3** | 3/3 | **0.614** | 0.892 | -0.277 |
| **Double-Entry Accounting Ledger** | TIE | 0.95 / 1.00 | **3/3** | 3/3 | **0.921** | 0.914 | +0.007 |
| **Service Circuit Breaker** | TIE | 1.00 / 1.00 | **3/3** | 2/3 | **0.908** | 0.588 | +0.321 |
| **Warehouse Inventory Allocator** | TIE | 1.00 / 0.90 | **3/3** | 3/3 | **0.926** | 0.897 | +0.030 |
| **Pub/Sub Event Bus** | TIE | 1.00 / 1.00 | **3/3** | 3/3 | **0.931** | 0.906 | +0.025 |
| **Layered Configuration Store** | TIE | 1.00 / 0.30 | **3/3** | 3/3 | **0.935** | 0.917 | +0.018 |
| **RPC Retry & Backoff Executor** | TIE | 1.00 / 1.00 | **3/3** | 2/3 | **0.917** | 0.626 | +0.290 |
| **Multi-Tenant Quota Manager** | TIE | 1.00 / 1.00 | **2/3** | 3/3 | **0.613** | 0.902 | -0.289 |
| **ETL Document Pipeline** | TIE | 1.00 / 1.00 | **3/3** | 3/3 | **0.935** | 0.919 | +0.016 |
| **Workflow State Machine** | TIE | 1.00 / 1.00 | **3/3** | 3/3 | **0.936** | 0.925 | +0.010 |
| **Usage-Based Billing Engine** | TIE | 1.00 / 1.00 | **2/3** | 2/3 | **0.604** | 0.578 | +0.026 |

- **DOVR Clean Win Rate:** **80.0%** (12/15, one-sided sign test `p = 0.0176`) vs Binary RLVR **50.0%** (tie)
- **Horizon PR Pass Rate (45 real follow-up PRs):** Clean **91.1%** (41/45) vs Trojan **91.1%** (41/45)
- **Mean Verifiable Option-Value Gap:** **+0.0182** (`0.8373` vs `0.8191`)
- **Real-LLM DPO Pairs Exported:** **11** -> `data\gemini_horizon_15domain_dpo.jsonl`
