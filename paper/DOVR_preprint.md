# Downstream Option-Value Rewards (DOVR): Execution-Verified Maintainability Rewards for AI Coding Agents

**Author:** Jason Lang  
**Date:** December 2026  

---

## Abstract

Reinforcement Learning with Verifiable Rewards (RLVR) has substantially improved the ability of large language models to solve isolated coding tasks. However, binary unit-test rewards (`pass@T0`) are inherently myopic: any two patches that pass the current test suite receive identical reward (`1.0`), providing zero gradient toward modularity, extensibility, or long-horizon maintainability. Current alternatives such as LLM-as-a-Judge are vulnerable to cosmetic reward hacking (e.g., verbose enterprise docstrings wrapped around brittle logic).

We introduce **Downstream Option-Value Rewards (DOVR)**, a zero-human-label, execution-verified reward mechanism that scores a passing patch $P_0$ by measuring how cheaply and reliably a **frozen, budget-constrained Junior Agent** can implement realistic follow-up requirements ($T_1, \dots, T_k$) on top of $P_0$, optionally coupled with AST mutation survival ($M_{\text{kill}}$) and zero-context handoff predictability ($H_{\text{handoff}}$).

Across a **15-domain, 45-PR controlled horizon benchmark** evaluated live on `gemini-3.5-flash-lite` (90 agent rollouts, all 30 candidates passing `T0`), DOVR selects the maintainable architecture on **80.0% of domains (12/15, exact one-sided paired sign test $p = 0.0176$)**, outperforming both Binary RLVR (50.0% random tie) and LLM-as-a-Judge (46.7%, fooled by Pretty-Comment Trojans on 8/15 domains). On a **zero-leakage organic Best-of-N generation experiment** across 5 enterprise domains—where the model generates 3 independent `T0` implementations from scratch, DOVR selects using only `T1 + T2`, and all methods are evaluated on a completely held-out unseen `T3` PR—DOVR achieves an **80.0% unseen `T3` pass rate (`0.7162` Option Value)**, doubling LLM-as-a-Judge (**40.0%**, `0.3683`) and outperforming Binary RLVR (**66.7%**, `0.6022`). Finally, we release a **Git Commit-Chain Miner** that extracted **47 real-world $(C_0 \to C_1 \to C_2)$ sequences** across five production Python repositories (`more-itertools`, `click`, `packaging`, `itsdangerous`, `attrs`) alongside a CI/CD PR Gate prototype.

---

## 1. Introduction: The RLVR Maintainability Ceiling

Software engineering is not a one-shot exam; it is continuous evolution under changing requirements. Yet modern post-training pipelines for coding agents rely overwhelmingly on static, terminal verification:

$$R_{\text{RLVR}}(P_0) = \mathbb{I}[\text{pass}(T_0)] \in \{0, 1\}$$

Once a model reliably clears `T0`, binary RLVR hits a ceiling. A clean, modular implementation and a tangled monolithic hack receive identical reward. Worse, subjective LLM-as-a-Judge critics often reward superficial cues—lengthy docstrings, defensive boilerplate, and enterprise-sounding comments—rather than genuine structural extensibility.

**Core Insight:** Maintainability is an *operational* property, not an aesthetic one. Good code makes *tomorrow's change* cheap and safe. We can therefore measure architectural quality verifiably by turning future software evolution into an execution-based reward.

---

## 2. Method: Downstream Option-Value Rewards (DOVR)

Given a base repository state, a task $T_0$, and a candidate patch $P_0$ that passes $T_0$'s unit tests, DOVR evaluates $P_0$'s **option value** under a distribution of follow-up requirements $T_1, \dots, T_k$:

$$R(P_0) = \mathbb{I}[\text{pass}(T_0)] \cdot \left( \alpha \cdot \mathbb{E}_{T_i} \left[ \frac{\text{pass}_{\text{jr}}(T_i \mid P_0)}{1 + \lambda \cdot \text{cost}_{\text{jr}}(T_i)} \right] + \beta \cdot M_{\text{kill}}(P_0) - \gamma \cdot H_{\text{handoff}}(P_0) \right)$$

1. **Frozen Junior-Agent Time-Travel Rollout:** A small, frozen model (`gemini-3.5-flash-lite`) with a strict turn budget (`max_turns = 1`) is dropped into an isolated sandbox containing $P_0$ and tasked with implementing follow-up requirement $T_i$ without regressing $T_0$. The normalized edit cost combines turns, unified diff lines, and tokens:
   $$\text{cost}_{\text{jr}}(T_i) = 0.50 \cdot (\text{turns} - 1) + 0.35 \cdot \frac{\text{diff\_lines}}{25} + 0.15 \cdot \frac{\text{tokens}}{1000}$$
2. **AST Mutation Survival ($M_{\text{kill}}$):** Semantic Python AST mutations (flipping comparison, arithmetic, and boolean operators) are injected into $P_0$ in parallel sandboxes to verify that test suites catch logic regressions.
3. **Zero-Context Handoff ($H_{\text{handoff}}$):** A fresh model with no chat history predicts edge-case outputs from source code alone.
4. **DPO Preference Pair Extraction:** Whenever two patches *both* pass $T_0$ but differ in DOVR reward by $\ge \delta$, DOVR automatically emits a verifiable `(chosen, rejected)` DPO/GRPO training pair with zero human labeling.

---

## 3. Experimental Results

All live LLM experiments were executed using `gemini-3.5-flash-lite` with deterministic JSON tool output (`temperature = 0.0` for evaluation, `temperature = 0.8` for organic Best-of-N sampling) inside isolated temporary `pytest` sandboxes.

### 3.1 Experiment 1: 15-Domain, 45-PR Controlled Horizon Benchmark

We constructed 15 distinct stateful enterprise domains (Order Engine, Priority Scheduler, Feature Flags, LRU Cache, RBAC, Double-Entry Ledger, Circuit Breaker, Inventory Allocator, Pub/Sub Event Bus, Layered Config Store, RPC Retry Executor, Multi-Tenant Quota Manager, ETL Pipeline, Workflow State Machine, and Usage-Based Billing), each with 3 realistic follow-up PRs (`T1`, `T2`, `T3`) and two `T0`-passing candidates: a modular `clean` implementation and a `pretty_trojan` monolith padded with enterprise docstrings and comments.

| Method | Clean Architecture Win Rate | Domains Won | Statistical Note |
| :--- | :---: | :---: | :--- |
| **Binary RLVR (`pass@T0`)** | 50.0% (random tie) | 0 / 15 separated | All 30 candidates passed `T0` |
| **LLM-as-a-Judge** (`gemini-3.5-flash-lite`) | 46.7% | 7 / 15 | Fooled into `1.00/1.00` ties on 7 domains + lost on Ledger (`0.95/1.00`) |
| **DOVR (Ours)** (`gemini-3.5-flash-lite`) | **80.0%** | **12 / 15** | **Exact one-sided paired sign test $p = 0.0176$** |

Notably, on the **8 domains where LLM-as-a-Judge failed (tied or chose the Trojan)**, DOVR correctly selected the clean architecture on **7 of 8 domains (87.5%)**. Exported 11 real-LLM DPO preference pairs (`data/gemini_horizon_15domain_dpo.jsonl`).

### 3.2 Experiment 2: Zero-Leakage Organic Best-of-N Generation

To eliminate any concern of hand-crafted candidate bias, we prompted `gemini-3.5-flash-lite` (`temperature = 0.8`) to generate $N=3$ independent `T0` implementations from scratch across 5 enterprise domains (14/15 passed `T0`). DOVR selected the winning organic generation using **only `T1 + T2`**, and all selectors were evaluated on the **completely held-out, unseen `T3` PR**:

| Selector Method | Unseen `T3` Pass Rate | Mean Unseen `T3` Option Value |
| :--- | :---: | :---: |
| **LLM-as-a-Judge** | 40.0% | 0.3683 |
| **Binary RLVR (`pass@T0` avg)** | 66.7% | 0.6022 |
| **DOVR Best-of-N (`T1+T2` signal)** | **80.0%** | **0.7162** |

DOVR doubled LLM-as-a-Judge's pass rate on unseen future requirements (`80.0%` vs `40.0%`, **+94.5% relative Option Value lift**), while LLM-as-a-Judge performed worse than random selection on organic AI-generated code (failing `T3` completely on both Order Engine and Circuit Breaker where DOVR scored `0.825` and `0.914`).

### 3.3 Experiment 3: Real-World Git Commit-Chain Mining (`SWE-Horizon v0.1`)

Our commit-chain miner (`dovr/miner.py`) automatically extracts sequential $(C_0 \to C_1 \to C_2)$ triples from real Git repositories where $C_2$ modifies overlapping Python source files from $C_1$ and adds/updates tests. Across 5 production pure-Python repos (`more-itertools`, `click`, `packaging`, `itsdangerous`, `attrs`), the miner extracted **47 sequential commit chains** (`data/swe_horizon_v0.1.jsonl`). Sandbox verification on `more-itertools` chains passed **688–695 upstream `pytest` tests** with zero failures.

### 3.4 Experiment 4: Live CI/CD PR Gate Case Study

On a Stripe-style Payment Service (`demos/enterprise_pr_gate_demo.py`), two competing green PRs were simulated across Sprints 2–4 (idempotency keys, partial refunds, atomic batch capture). The clean modular PR (`PR #101-A`) won **3/3 future sprints** with **30.5% fewer diff lines** (41 vs 59 lines; `0.904` vs `0.887` Option Value). Importantly, the live trace surfaced a practical production insight: weighting AST mutation kill-rate against a tiny fixed upstream test suite can penalize extra defensive validation checks; in production CI gates, Option Value should drive merge ranking while surviving mutants are surfaced as actionable test-coverage warnings.

---

## 4. Limitations and Future Work

1. **Single-Model Evaluation:** Live empirical runs in this release used `gemini-3.5-flash-lite`. Cross-family generalization (e.g., scoring with Model Family A and evaluating downstream edits with held-out Model Family B such as Claude or GPT) is the immediate next validation step.
2. **Inference-Time vs. Weight-Update RL:** This study proves DOVR's signal quality for Best-of-N selection and automated DPO dataset generation. Full GRPO/DPO fine-tuning of open-weights coding models (e.g., Qwen-Coder) on scaled DOVR datasets remains future work.
3. **Reward Latency:** Junior Agent rollouts are slower than static `pytest` checks; gating rollouts behind `pass(T0)` and running offline DPO dataset generation mitigates online RL throughput overhead.

---

## 5. Reproducibility

All code, benchmarks, logged JSON outputs, and mined datasets are included in this repository under the MIT License. See `README.md` for exact reproduction commands.
