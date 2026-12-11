### DOVR Comparative Evaluation (`backend=gemini:gemini-3.5-flash-lite`, `n=3` tasks)

| Reward / Selector Method | Top-1 Clean Rate | Selected `T1` Pass Rate | Mean Jr Turns | Mean DOVR |
| :--- | :---: | :---: | :---: | :---: |
| **Binary RLVR (pass@T0)** | 25.0% | 100.0% | 1.25 | 0.824 |
| **LLM-as-a-Judge** | 100.0% | 100.0% | 1.00 | 0.915 |
| **DOVR (Ours)** | 66.7% | 100.0% | 1.00 | 0.919 |
| **DOVR (strip-comments)** | 0.0% | 100.0% | 1.33 | 0.765 |
