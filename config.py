from pathlib import Path


ROOT = Path(__file__).resolve().parent
API_KEY_ENV = "OPENAI_API_KEY"

MODELS = {
    "A": {
        "id": "gpt-5.5-2026-04-23",
        "input_price": 0.005,
        "output_price": 0.030,
    },
    "B": {
        "id": "gpt-5.4-2026-03-05",
        "input_price": 0.0025,
        "output_price": 0.015,
    },
    "C": {
        "id": "gpt-5.4-mini-2026-03-17",
        "input_price": 0.00075,
        "output_price": 0.0045,
    },
    "D": {
        "id": "gpt-5.2-2025-12-11",
        "input_price": 0.00175,
        "output_price": 0.014,
    },
}

DATASET_NAME = "humaneval-stratified-100-v1"
DATASET_PATH = ROOT / "benchmarks/programming/exp001_v1/tasks.jsonl"
DATASET_SHA256 = "da754cd04bf2bdb19d36dd5161bc29e98fb4c5925eba5bbf156f67a27f0b7250"
QUESTION_COUNT = 100

TEMPERATURE = 0.0
MAX_TOKENS = 512
MAX_INPUT_TOKENS = 8192
MAX_ATTEMPTS = 3
RANDOM_SEED = 42
SEEDS = (42, 43, 44)
DEFAULT_BUDGET = "B1"
CALL_TIMEOUT_SECONDS = 30
EXECUTION_TIMEOUT_SECONDS = 10
OUTPUT_DIR = ROOT / "results"
DOCKER_IMAGE = (
    "python:3.12-slim-bookworm"
    "@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e"
)

BUDGETS = {
    "B1": {
        "max_calls": 4,
        "max_output_tokens": 2048,
        "max_wall_seconds": 120,
        "max_estimated_cost_usd": 1.00,
    },
    "B2": {
        "max_calls": 8,
        "max_output_tokens": 4096,
        "max_wall_seconds": 240,
        "max_estimated_cost_usd": 2.00,
    },
    "B3": {
        "max_calls": 12,
        "max_output_tokens": 6144,
        "max_wall_seconds": 360,
        "max_estimated_cost_usd": 3.00,
    },
    "B4": {
        "max_calls": 16,
        "max_output_tokens": 8192,
        "max_wall_seconds": 480,
        "max_estimated_cost_usd": 4.00,
    },
}

PROMPTS = {
    "solver": ROOT / "prompts/solver-v1.txt",
    "critic": ROOT / "prompts/critic-v1.txt",
    "verifier": ROOT / "prompts/verifier-v1.txt",
    "synthesizer": ROOT / "prompts/synthesizer-v1.txt",
}

C6_PROMPTS = {
    "solver": ROOT / "prompts/c6-solver-v1.txt",
    "critic": ROOT / "prompts/c6-critic-v1.txt",
    "synthesizer": ROOT / "prompts/c6-synthesizer-v1.txt",
}

METHOD_NAMES = {
    "C0": "Single model",
    "C1": "Repeated single-model sampling",
    "C2": "Independent multi-model generation",
    "C3": "Debate / critique",
    "C4": "Sequential refinement",
    "C5": "Role-specialized collaboration",
    "C6": "Collaborative refinement with visible verification",
}
