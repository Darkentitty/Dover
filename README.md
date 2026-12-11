# DOVR — Downstream Option-Value Rewards

**Execution-Verified Maintainability Rewards for AI Coding Agents**  
*Author: Jason Lang (2026)*

Standard reinforcement learning with verifiable rewards (RLVR) scores coding agents on a static binary check: *did the unit tests pass right now?* Two patches that both pass `pytest` receive identical reward (`1.0`), even if one is clean and extensible while the other is a brittle monolith.

**DOVR** replaces static pass/fail rewards with a dense, execution-verified **maintainability reward** by measuring how cheaply a frozen, budget-constrained Junior Agent can implement follow-up requirements (`T1..Tk`) on top of a passing patch `P0`, coupled with AST mutation survival (`M_kill`) and zero-context handoff checks (`H_handoff`):

$$R(P_0) = \mathbb{I}[\text{pass}(T_0)] \cdot \left( \alpha \cdot \mathbb{E}_{T_1} \left[ \frac{\text{pass}_{\text{jr}}(T_1 \mid P_0)}{1 + \lambda \cdot \text{cost}_{\text{jr}}(T_1)} \right] + \beta \cdot M_{\text{kill}}(P_0) - \gamma \cdot H_{\text{handoff}}(P_0) \right)$$

---

## Headline Empirical Results (`gemini-3.5-flash-lite`)

### 1. 15-Domain, 45-PR Controlled Horizon Benchmark (All 30 Candidates Passed `T0`)
| Method | Clean Architecture Win Rate | Domains Won | Notes |
| :--- | :---: | :---: | :--- |
| **Binary RLVR (`pass@T0`)** | 50.0% (tie) | 0 / 15 separated | Ties all passing patches at `1.0` |
| **LLM-as-a-Judge** | 46.7% | 7 / 15 | Fooled by Pretty-Comment Trojans on 8 / 15 domains |
| **DOVR (Ours)** | **80.0%** | **12 / 15** | **Exact one-sided sign test `p = 0.0176`** |

### 2. Zero-Leakage Organic Best-of-N Generation (Held-Out Unseen `T3`)
`gemini-3.5-flash-lite` generated 3 independent `T0` implementations from scratch per domain (5 enterprise domains). DOVR selected using **only `T1 + T2`**, and all selectors were evaluated on the **completely unseen `T3`** PR:

| Selector Method | Unseen `T3` Pass Rate | Mean Unseen `T3` Option Value |
| :--- | :---: | :---: |
| **LLM-as-a-Judge** | 40.0% | 0.3683 |
| **Binary RLVR (`pass@T0` avg)** | 66.7% | 0.6022 |
| **DOVR Best-of-N (`T1+T2` signal)** | **80.0%** | **0.7162** |

---

## Repository Contents
- `paper/DOVR_preprint.md` & `paper/DOVR_preprint.tex` — Complete technical preprint (Markdown + arXiv-ready LaTeX)
- `dovr/` — Core DOVR reward engine, frozen Junior Agent loop, parallel AST mutator, Git commit-chain miner, comparative evaluator, and CI/CD PR Gate
- `benchmarks/` — 15-domain multi-step Horizon suite, Zero-Leakage Organic Best-of-N experiment, and smoke tests
- `demos/enterprise_pr_gate_demo.py` — Live CI/CD PR Gate trace on a Stripe-style Payment Service
- `data/swe_horizon_v0.1.jsonl` — 47 real-world `(C0 -> C1 -> C2)` GitHub commit chains mined across 5 pure-Python repos (`more-itertools`, `click`, `packaging`, `itsdangerous`, `attrs`)
- `data/gemini_horizon_15domain_dpo.jsonl` — Real-LLM DPO preference pairs where both `chosen` and `rejected` passed `T0`
- `reports/` — Full logged JSON and Markdown tables for all experiments

---

## Quickstart

```bash
# 1. Run unit & integration tests (offline)
uv run pytest

# 2. Run the offline smoke benchmark + comment-stripping ablation
uv run dovr smoke-test --strip-comments --export-dpo data/dpo_pairs.jsonl

# 3. Mine real (C0 -> C1 -> C2) commit chains from any GitHub repo
uv run dovr mine https://github.com/more-itertools/more-itertools.git --max-chains 8

# 4. Run live LLM experiments (Gemini, OpenAI, Anthropic, or local Ollama)
export GEMINI_API_KEY="your-key"
uv run python benchmarks/horizon_suite.py gemini:gemini-3.5-flash-lite
uv run python benchmarks/best_of_n_exp.py gemini:gemini-3.5-flash-lite
uv run python demos/enterprise_pr_gate_demo.py gemini:gemini-3.5-flash-lite
```

## Citation

```bibtex
@misc{lang2026dovr,
  title  = {Downstream Option-Value Rewards (DOVR): Execution-Verified Maintainability Rewards for AI Coding Agents},
  author = {Jason Lang},
  year   = {2026},
  note   = {Preprint and open-source benchmark suite}
}
```
