### DOVR Comparative Evaluation (`backend=heuristic:ast-junior-v1`, `n=3` tasks)

| Reward / Selector Method | Top-1 Clean Rate | Selected `T1` Pass Rate | Mean Jr Turns | Mean DOVR |
| :--- | :---: | :---: | :---: | :---: |
| **Binary RLVR (pass@T0)** | 25.0% | 33.3% | 2.42 | 0.358 |
| **LLM-as-a-Judge** | 0.0% | 0.0% | 3.00 | 0.087 |
| **DOVR (Ours)** | 100.0% | 100.0% | 1.00 | 0.915 |
| **DOVR (strip-comments)** | 100.0% | 100.0% | 1.00 | 0.915 |
