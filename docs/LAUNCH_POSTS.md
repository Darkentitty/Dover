# DOVR Launch & Visibility Kit

Ready-to-paste posts for sharing **https://github.com/Darkentitty/Dover** across technical communities.
All numbers below match the logged JSON outputs in `reports/`.

---

## 1. Hacker News — "Show HN" (https://news.ycombinator.com/submit)

**Title:**
`Show HN: DOVR – Verifiable maintainability rewards for coding agents (beating pass@T0 and LLM judges)`

**URL:**
`https://github.com/Darkentitty/Dover`

**First Comment (post immediately after submitting):**
> Hi HN — I built DOVR (Downstream Option-Value Rewards) to attack a gap in coding-agent RL: binary unit-test rewards (`pass@T0`) treat a clean modular patch and a brittle monolith identically (`1.0`), while LLM-as-a-Judge critics are easily fooled by verbose docstrings wrapped around tangled code.
>
> Instead of asking an LLM "does this look clean?", DOVR drops a frozen, budget-constrained Junior Agent into a sandbox on top of a passing patch `P0` and measures how cheaply and reliably it can implement follow-up requirements (`T1..Tk`) without regressing `T0`.
>
> Two live results so far on `gemini-3.5-flash-lite`:
> 1. **15-domain, 45-PR controlled horizon benchmark** (all 30 candidates pass `T0`): DOVR picked the clean architecture on **80.0% (12/15, sign test p = 0.0176)** vs Binary RLVR (50.0% tie) and LLM-as-a-Judge (**46.7%**, fooled by docstring-padded monoliths on 8/15 domains).
> 2. **Zero-leakage organic Best-of-N** (model generates 3 `T0` solutions from scratch; DOVR selects using only `T1+T2`; evaluated on completely unseen `T3`): DOVR hit **80.0% unseen T3 pass rate (0.716 Option Value)** vs Binary RLVR (66.7%, 0.602) and LLM-as-a-Judge (40.0%, 0.368).
>
> Also included: a Git commit-chain miner (`dovr mine`) that pulled 47 real `(C0 -> C1 -> C2)` sequences across `more-itertools`, `click`, `packaging`, `itsdangerous`, and `attrs`, plus an MIT-licensed CI/CD PR Gate prototype.
>
> Honest caveats: live numbers so far are from a single model family (`gemini-3.5-flash-lite`), and we haven't run full GRPO/DPO weight-update training yet (only preference-pair export + Best-of-N). Would love feedback and cross-model runs (Ollama/Qwen/Claude/GPT backends are already wired in).

---

## 2. Reddit (`r/LocalLLaMA` or `r/MachineLearning`)

**Title:**
`[R/P] DOVR: Replacing static pass@T0 and LLM-as-a-Judge with execution-verified maintainability rewards (80% vs 46.7% on 15 domains, p=0.0176)`

**Body:**
> Standard RLVR (`pass@T0`) gives every passing patch `1.0`, so models have zero incentive to write maintainable code. LLM-as-a-Judge tries to fill the gap, but gets fooled by "Pretty-Comment Trojans" (enterprise docstrings around brittle code).
>
> **Idea (DOVR):** Score a passing patch `P0` by dropping a frozen, 1-turn Junior Agent onto it and measuring the verifiable pass rate + edit cost on follow-up PRs (`T1..Tk`).
>
> **Live `gemini-3.5-flash-lite` results (all raw JSON logs in repo):**
> - **15-Domain, 45-PR Benchmark:** DOVR **80.0%** (12/15, `p = 0.0176`) vs Binary RLVR **50.0%** (tie) vs LLM-as-a-Judge **46.7%**.
> - **Zero-Leakage Organic Best-of-N (evaluated on unseen `T3`):** DOVR **80.0%** (`0.716`) vs Binary RLVR **66.7%** (`0.602`) vs LLM-as-a-Judge **40.0%** (`0.368`).
> - **Commit-Chain Miner:** Extracted 47 real `(C0 -> C1 -> C2)` triples from `more-itertools`, `click`, `packaging`, `itsdangerous`, and `attrs`.
>
> Code, preprint (`paper/DOVR_preprint.md` & `.tex`), and DPO pair exporter (MIT License):
> https://github.com/Darkentitty/Dover
>
> Backends for **Ollama (`qwen2.5-coder`)**, OpenAI, Anthropic, and Gemini are built in—if anyone runs a cross-family eval, PRs are welcome!

---

## 3. X / Twitter or LinkedIn Post

> Binary RLVR (`pass@T0`) has a blind spot: a clean modular PR and a brittle monolith both get reward `1.0` if tests pass. And LLM-as-a-Judge gets fooled by verbose docstrings.
>
> I open-sourced **DOVR (Downstream Option-Value Rewards)** — an execution-verified maintainability reward that scores passing code by how cheaply a frozen Junior Agent can implement *future* PRs on top of it.
>
> Live `gemini-3.5-flash-lite` results:
> • 15-domain, 45-PR benchmark: DOVR **80.0%** (`p = 0.0176`) vs LLM-as-a-Judge **46.7%**
> • Zero-leakage organic Best-of-N (unseen `T3` PR): DOVR **80.0%** vs LLM-as-a-Judge **40.0%** vs Binary RLVR **66.7%**
>
> Code, 47 mined GitHub commit chains, DPO exporter, and preprint (MIT):
> https://github.com/Darkentitty/Dover

---

## 4. Quick GitHub Discoverability Checklist (2 minutes)
On **https://github.com/Darkentitty/Dover**, click the gear icon next to **About** (top right) and add:
- **Description:** `Execution-verified maintainability rewards (DOVR) for AI coding agents via downstream future-change cost`
- **Topics:** `rlvr`, `llm-evaluation`, `ai-agents`, `dpo`, `coding-agents`, `software-engineering`, `benchmark`
