import argparse
from datetime import datetime, timezone
import time

import config
import evaluate
import methods
import models


def demo():
    print("DEMO ONLY: deterministic mock calls; no API, Docker, or research results.")
    question = {
        "question_id": "DEMO",
        "prompt": "Write a Python function add(a, b) that returns their sum.",
        "visible_tests": "",
    }
    for method in methods.METHODS:
        state = methods.new_state(
            method, config.DEFAULT_BUDGET, config.RANDOM_SEED, models.mock_generate
        )
        answer = methods.run_method(
            method, question, state, lambda _question, candidates: candidates[0]
        )
        print(
            f"{method}: {len(state['calls'])} mock calls, "
            f"{state['input_tokens'] + state['output_tokens']} synthetic word-count units"
        )
        if method == "C6":
            print("Example final answer:", answer.splitlines()[0])
    print("Mock word counts are not provider token usage and are not saved.")


def run_experiment(method_ids, budget_id, limit):
    models.require_api_key()
    evaluate.require_docker()
    questions, hidden_tests = evaluate.load_questions(limit)
    rows = []

    for seed in config.SEEDS:
        for question in questions:
            for method in method_ids:
                started = time.monotonic()
                state = methods.new_state(method, budget_id, seed)
                selector = evaluate.select_visible
                final_answer = methods.run_method(method, question, state, selector)
                correct, _ = evaluate.evaluate_final(
                    final_answer, hidden_tests[question["question_id"]]
                )
                budget = state["budget"]
                rows.append(
                    {
                        "question_id": question["question_id"],
                        "method": method,
                        "budget": budget_id,
                        "models": ",".join(call["model_id"] for call in state["calls"]),
                        "correct": correct,
                        "input_tokens": state["input_tokens"],
                        "output_tokens": state["output_tokens"],
                        "total_tokens": state["input_tokens"] + state["output_tokens"],
                        "model_calls": len(state["calls"]),
                        "unused_output_tokens": budget["max_output_tokens"] - state["output_tokens"],
                        "unused_calls": budget["max_calls"] - len(state["calls"]),
                        "unused_wall_seconds": budget["max_wall_seconds"]
                        - state["model_runtime"],
                        "estimated_cost_usd": state["estimated_cost_usd"],
                        "unused_estimated_cost_usd": budget["max_estimated_cost_usd"]
                        - state["estimated_cost_usd"],
                        "runtime": time.monotonic() - started,
                        "seed": seed,
                    }
                )
                print(f"{method} {budget_id} seed={seed} {question['question_id']} complete")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    selection = "all" if len(method_ids) == len(methods.METHODS) else method_ids[0]
    output = config.OUTPUT_DIR / f"real_{budget_id}_{selection}_{stamp}.csv"
    evaluate.save_results(rows, output)
    print_summary(rows)
    print("Saved real results to", output)


def print_summary(rows):
    summary = evaluate.summarize(rows)
    baseline_by_budget = {
        budget: values["accuracy"]
        for (budget, method), values in summary.items()
        if method == "C1"
    }
    print("\nMethod  Budget  Accuracy  Tokens  Calls  Runtime(s)  Delta vs C1")
    for (budget, method), values in sorted(summary.items()):
        baseline = baseline_by_budget.get(budget)
        delta = "n/a" if baseline is None else f"{(values['accuracy'] - baseline) * 100:+.1f} pp"
        print(
            f"{method:>6}  {budget:>6}  {values['accuracy']:>7.1%}"
            f"  {values['average_tokens']:>6.0f}  {values['average_calls']:>5.1f}"
            f"  {values['average_runtime']:>10.2f}  {delta:>11}"
        )


def main():
    parser = argparse.ArgumentParser(description="Run the C0-C6 reasoning experiment.")
    parser.add_argument("--demo", action="store_true")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--method", choices=tuple(methods.METHODS))
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--budget", choices=tuple(config.BUDGETS), default=config.DEFAULT_BUDGET)
    args = parser.parse_args()

    if args.demo:
        if args.method or args.all or args.limit is not None:
            parser.error("--demo cannot be combined with a real experiment selection")
        demo()
        return
    if args.limit is None and not args.method and not args.all:
        parser.error("Use --method, --all, or --limit to select a real experiment")
    if args.limit is not None and not 1 <= args.limit <= config.QUESTION_COUNT:
        parser.error(f"--limit must be between 1 and {config.QUESTION_COUNT}")

    method_ids = [args.method] if args.method else list(methods.METHODS)
    run_experiment(method_ids, args.budget, args.limit)


if __name__ == "__main__":
    main()
