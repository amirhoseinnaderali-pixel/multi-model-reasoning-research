import contextlib
import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config
import evaluate
import main
import methods
import models


QUESTION = {
    "question_id": "demo-question",
    "prompt": "Write a Python function add(a, b).",
    "entry_point": "add",
    "visible_tests": "visible test source",
}


class MethodTests(unittest.TestCase):
    def test_all_seven_protocols_and_call_counts(self):
        expected_roles = {
            "C0": ["A"],
            "C1": ["A", "A", "A"],
            "C2": ["A", "B", "C"],
            "C3": ["A", "B", "A"],
            "C4": ["A", "B", "C"],
            "C5": ["A", "B", "C", "D"],
            "C6": ["A", "B", "C"],
        }
        selector = lambda _question, candidates: candidates[0]
        for method, roles in expected_roles.items():
            state = methods.new_state(method, "B1", 42, models.mock_generate)
            answer = methods.run_method(method, QUESTION, state, selector)
            self.assertIn("def add", answer)
            self.assertEqual([call["role"] for call in state["calls"]], roles)
            self.assertEqual(
                state["input_tokens"],
                sum(call["input_tokens"] for call in state["calls"]),
            )
            self.assertEqual(
                state["output_tokens"],
                sum(call["output_tokens"] for call in state["calls"]),
            )
            self.assertLessEqual(state["output_tokens"], state["budget"]["max_output_tokens"])
            self.assertLessEqual(len(state["calls"]), state["budget"]["max_calls"])

    def test_c1_increments_seeds_for_repeated_samples(self):
        state = methods.new_state("C1", "B1", 42, models.mock_generate)
        methods.run_method("C1", QUESTION, state, lambda _q, candidates: candidates[0])
        self.assertEqual([call["seed"] for call in state["calls"]], [42, 43, 44])

    def test_budget_stops_excess_model_calls(self):
        state = methods.new_state("C1", "B1", 42, models.mock_generate)
        state["budget"]["max_calls"] = 1
        with self.assertRaisesRegex(RuntimeError, "call budget"):
            methods.run_method("C1", QUESTION, state, lambda _q, items: items[0])
        self.assertEqual(len(state["calls"]), 1)

    def test_remaining_output_budget_and_cost_are_checked_before_call(self):
        state = methods.new_state("C0", "B1", 42, models.mock_generate)
        state["budget"]["max_output_tokens"] = 12
        max_tokens, _ = methods.check_budget(state, "A")
        self.assertEqual(max_tokens, 12)

        state["budget"]["max_estimated_cost_usd"] = 0.000001
        with self.assertRaisesRegex(RuntimeError, "Estimated-cost budget"):
            methods.check_budget(state, "A")

    def test_c6_selects_only_initial_and_synthesized_solutions(self):
        state = methods.new_state("C6", "B1", 42, models.mock_generate)
        received = []

        def select(_question, candidates):
            received.extend(candidates)
            return candidates[-1]

        answer = methods.run_method("C6", QUESTION, state, select)
        self.assertEqual(len(received), 2)
        self.assertEqual(answer, received[-1])


class EvaluationTests(unittest.TestCase):
    def test_dataset_loader_keeps_hidden_tests_separate(self):
        source_row = {
            "task_id": "HumanEval/0",
            "prompt": "def add(a, b):",
            "entry_point": "add",
            "visible_tests": "assert add(1, 2) == 3",
            "hidden_tests": "SECRET HIDDEN TEST",
        }
        raw = (json.dumps(source_row) + "\n").encode()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tasks.jsonl"
            path.write_bytes(raw)
            with patch.multiple(
                config,
                DATASET_PATH=path,
                DATASET_SHA256=hashlib.sha256(raw).hexdigest(),
                QUESTION_COUNT=1,
            ):
                questions, hidden = evaluate.load_questions()
        self.assertNotIn("hidden_tests", questions[0])
        self.assertNotIn("SECRET HIDDEN TEST", questions[0]["prompt"])
        self.assertEqual(hidden["HumanEval/0"], source_row["hidden_tests"])

    def test_candidate_selection_uses_visible_results_only(self):
        with patch("evaluate._run_in_docker", side_effect=[(False, 0.1), (True, 0.2)]):
            selected = evaluate.select_visible(QUESTION, ["wrong", "right"])
        self.assertEqual(selected, "right")

    def test_generated_programs_are_sent_to_limited_docker(self):
        with patch("evaluate.subprocess.run") as run:
            run.return_value.returncode = 0
            passed, _ = evaluate._run_in_docker(
                "def add(a, b):\n    return a + b",
                "from candidate import add\nassert add(1, 2) == 3",
            )
        command = run.call_args.args[0]
        self.assertTrue(passed)
        self.assertEqual(command[:2], ["docker", "run"])
        self.assertIn("--network=none", command)
        self.assertIn("--memory=512m", command)
        self.assertIn("--read-only", command)
        self.assertIn(config.DOCKER_IMAGE, command)

    def test_csv_and_summary_use_final_answer_accuracy(self):
        row = {field: "" for field in evaluate.CSV_FIELDS}
        row.update(
            question_id="q1",
            method="C1",
            budget="B1",
            correct=True,
            total_tokens=20,
            model_calls=3,
            runtime=1.5,
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "real_test.csv"
            evaluate.save_results([row], path)
            with path.open(newline="", encoding="utf-8") as file:
                saved = list(csv.DictReader(file))
        summary = evaluate.summarize(saved)
        self.assertEqual(summary[("B1", "C1")]["accuracy"], 1.0)
        self.assertEqual(summary[("B1", "C1")]["average_tokens"], 20)
        self.assertEqual(summary[("B1", "C1")]["average_calls"], 3)


class OfflineTests(unittest.TestCase):
    def test_demo_uses_mock_and_writes_no_research_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            output = io.StringIO()
            with patch.object(config, "OUTPUT_DIR", Path(directory)):
                with patch("models.generate", side_effect=AssertionError("real API called")):
                    with contextlib.redirect_stdout(output):
                        main.demo()
            self.assertIn("DEMO ONLY", output.getvalue())
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_limit_alone_runs_the_small_all_method_experiment(self):
        with patch("sys.argv", ["main.py", "--limit", "5"]):
            with patch("main.run_experiment") as run:
                main.main()
        run.assert_called_once_with(list(methods.METHODS), "B1", 5)

    def test_empirical_plots_are_written_from_csv(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("matplotlib is not installed")
        row = {field: "" for field in evaluate.CSV_FIELDS}
        row.update(
            question_id="q1",
            method="C1",
            budget="B1",
            correct=True,
            total_tokens=20,
            model_calls=3,
            runtime=1.5,
        )
        with tempfile.TemporaryDirectory() as directory:
            evaluate.save_results([row], Path(directory) / "real_test.csv")
            from plot import plot_results

            plot_results(directory)
            for name in (
                "accuracy_comparison.png",
                "average_tokens.png",
                "accuracy_vs_tokens.png",
            ):
                self.assertTrue((Path(directory) / "figures" / name).exists())


if __name__ == "__main__":
    unittest.main()
