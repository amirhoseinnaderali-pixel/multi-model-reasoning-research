import csv
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import config


CSV_FIELDS = (
    "question_id",
    "method",
    "budget",
    "models",
    "correct",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "model_calls",
    "unused_output_tokens",
    "unused_calls",
    "unused_wall_seconds",
    "estimated_cost_usd",
    "unused_estimated_cost_usd",
    "runtime",
    "seed",
)


def load_questions(limit=None):
    raw = config.DATASET_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != config.DATASET_SHA256:
        raise ValueError("Frozen HumanEval task file hash does not match")
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line]
    if len(rows) != config.QUESTION_COUNT:
        raise ValueError("Frozen dataset has an unexpected number of questions")

    questions = []
    hidden_tests = {}
    seen = set()
    for row in rows:
        question_id = row["task_id"]
        if question_id in seen:
            raise ValueError(f"Duplicate task ID: {question_id}")
        seen.add(question_id)
        questions.append(
            {
                "question_id": question_id,
                "prompt": row["prompt"],
                "entry_point": row["entry_point"],
                "visible_tests": row["visible_tests"],
            }
        )
        hidden_tests[question_id] = row["hidden_tests"]

    return questions[:limit] if limit is not None else questions, hidden_tests


def require_docker():
    if shutil.which("docker") is None:
        raise RuntimeError("Docker is required to evaluate generated programs")
    subprocess.run(
        ["docker", "info"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=15,
    )


def _run_in_docker(candidate, tests, timeout=config.EXECUTION_TIMEOUT_SECONDS):
    with tempfile.TemporaryDirectory() as temporary_directory:
        folder = Path(temporary_directory)
        candidate_file = folder / "candidate.py"
        test_file = folder / "tests.py"
        candidate_file.write_text(candidate, encoding="utf-8")
        test_file.write_text(tests, encoding="utf-8")
        candidate_file.chmod(0o644)
        test_file.chmod(0o644)
        folder.chmod(0o755)
        command = [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--cpus=1",
            "--memory=512m",
            "--pids-limit=64",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "--user=65534:65534",
            "-v",
            f"{folder}:/work:ro",
            config.DOCKER_IMAGE,
            "python",
            "/work/tests.py",
        ]
        started = time.monotonic()
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout + 5,
            )
        except subprocess.TimeoutExpired:
            return False, time.monotonic() - started
        if result.returncode in {125, 126, 127}:
            raise RuntimeError(f"Docker evaluation failed: {result.stderr[-2000:]}")
        return result.returncode == 0, time.monotonic() - started


def select_visible(question, candidates):
    if not candidates:
        raise ValueError("Cannot select from an empty candidate list")
    best_candidate = None
    best_score = None
    for candidate in candidates:
        passed, runtime = _run_in_docker(candidate, question["visible_tests"])
        score = (int(passed), -runtime, candidate)
        if best_score is None or score > best_score:
            best_candidate = candidate
            best_score = score
    return best_candidate


def evaluate_final(candidate, hidden_test):
    return _run_in_docker(candidate, hidden_test)


def save_results(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            if set(row) != set(CSV_FIELDS):
                raise ValueError("Result row does not match the CSV fields")
            writer.writerow(row)


def summarize(rows):
    groups = {}
    for row in rows:
        key = (row["budget"], row["method"])
        groups.setdefault(key, []).append(row)

    summary = {}
    for (budget, method), group in groups.items():
        accuracy = sum(
            row["correct"] is True or str(row["correct"]).lower() == "true"
            for row in group
        ) / len(group)
        summary[(budget, method)] = {
            "accuracy": accuracy,
            "average_tokens": sum(int(row["total_tokens"]) for row in group) / len(group),
            "average_calls": sum(int(row["model_calls"]) for row in group) / len(group),
            "average_runtime": sum(float(row["runtime"]) for row in group) / len(group),
        }
    return summary
