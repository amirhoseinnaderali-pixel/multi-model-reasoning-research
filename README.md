# Multi-Model Reasoning

## Research Question

Does collaboration between language models improve code-generation accuracy over repeated sampling from one model under the same inference-budget limits?

## Main Idea

The strong single-model baseline, C1, asks model A for three independent answers and selects using visible tests. C2 gives the same three independent attempts to models A, B, and C. Other conditions test sequential critique and refinement.

For example, A writes `add(a, b)`, B reviews it for errors, and C returns a revision. In C6, visible tests choose between A's original and C's revision. Hidden tests are used only to score that final choice.

Equal limits make comparisons fairer, but a budget cap does not force equal actual token use. Equal output-token ceilings are neither actual-token-matched nor FLOP-matched, and models have different compute and provider prices.

## Methods

| Method | Calls | Original protocol |
|---|---:|---|
| C0 | 1 | One solution from model A. |
| C1 | 3 | Independent samples from A; visible-test selection. |
| C2 | 3 | Independent solutions from A, B, and C; visible-test selection. |
| C3 | 3 | A solves, B critiques A's answer, and A revises it; return the revision. |
| C4 | 3 | A, then B, then C each refine the previous answer; return C's answer. |
| C5 | 4 | A solves, B critiques, C provides language-model verification notes, and D synthesizes the final answer. |
| C6 | 3 | A solves, B critiques, C synthesizes a revision; visible tests select between A and C. |

C0–C6 are specific to this repository. Execution-based selection in C1, C2, and C6 sees visible tests only. C5's verifier is a model call, not the execution evaluator.

## Experimental Setup

The frozen models are A=`gpt-5.5-2026-04-23`, B=`gpt-5.4-2026-03-05`, C=`gpt-5.4-mini-2026-03-17`, and D=`gpt-5.2-2025-12-11`. The dataset is the pinned 100-question `humaneval-stratified-100-v1` benchmark, derived from OpenAI HumanEval. The original setup uses temperature 0, up to 512 output tokens per call, up to 8192 input tokens per call, and seeds 42–44.

| Budget | Max calls | Max output tokens | Model-call wall cap | Estimated-cost cap |
|---|---:|---:|---:|---:|
| B1 | 4 | 2,048 | 120 s | $1 |
| B2 | 8 | 4,096 | 240 s | $2 |
| B3 | 12 | 6,144 | 360 s | $3 |
| B4 | 16 | 8,192 | 480 s | $4 |

B1 is the default. Every model call, including critique and synthesis, uses the same per-task cap. The CSV records actual input/output tokens, calls, end-to-end runtime, estimated cost, and unused limits. The wall cap applies to model-call time; hidden tests remain out of method inputs, and correctness is final-answer accuracy, not pass@k or any-candidate success.

Methods use fixed 1–4 calls; B2–B4 raise unused ceilings, not attempts.

## Results

The historical README and research report say EXP-001 was completed, but public task-level result rows and numerical accuracy tables are absent. The reported completion status is preserved; no performance finding can be independently verified or reproduced from the available files. This rewrite does not fabricate results or claim a new reproduction.

## How to Run

```bash
pip install -r requirements.txt
python main.py --demo
python main.py --limit 5
python main.py --method C0
python main.py --method C3
python main.py --all --budget B1
python plot.py
```

The demo is offline, uses deterministic mock responses, and saves no research CSV. Real runs require `OPENAI_API_KEY`, Docker, and paid OpenAI access; they are not run by the tests. Use `--budget B2`, `B3`, or `B4` to select another original cap.

## Limitations

The original budgets are ceilings, not exact token matching. Models differ in capability and cost; provider prices are historical estimates, not measured FLOPs. Visible-test selection benefits C1, C2, and C6 but not the other methods, confounding collaboration with verification. HumanEval is small and may overlap with training data; provider seeds are best-effort. Historical accuracy cannot be checked without raw task-level records.

## References

- Original study citation and retained protocol: [`CITATION.cff`](CITATION.cff), [`docs/methodology.md`](docs/methodology.md), and [`docs/research_report.md`](docs/research_report.md).
- [OpenAI HumanEval](https://github.com/openai/human-eval), source revision recorded in the benchmark manifest.
- [Large Language Monkeys](https://arxiv.org/abs/2407.21787), [Self-Refine](https://arxiv.org/abs/2303.17651), and [test-time compute scaling](https://arxiv.org/abs/2408.03314).
