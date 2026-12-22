import time

import config
import models


def new_state(method, budget_id, seed, generate_fn=None):
    return {
        "method": method,
        "budget_id": budget_id,
        "budget": dict(config.BUDGETS[budget_id]),
        "seed": seed,
        "generate_fn": generate_fn,
        "calls": [],
        "input_tokens": 0,
        "output_tokens": 0,
        "model_runtime": 0.0,
        "estimated_cost_usd": 0.0,
    }


def _system_prompt(state, role):
    prompt_files = config.C6_PROMPTS if state["method"] == "C6" else config.PROMPTS
    return prompt_files[role].read_text(encoding="utf-8")


def check_budget(state, role):
    model = config.MODELS[role]
    budget = state["budget"]
    if len(state["calls"]) >= budget["max_calls"]:
        raise RuntimeError("Model-call budget exceeded")
    remaining_output = budget["max_output_tokens"] - state["output_tokens"]
    remaining_time = budget["max_wall_seconds"] - state["model_runtime"]
    if remaining_output < 1:
        raise RuntimeError("Output-token budget exhausted")
    if remaining_time <= 0:
        raise RuntimeError("Model-call time budget exhausted")
    max_tokens = min(config.MAX_TOKENS, remaining_output)
    reserved_cost = (
        config.MAX_INPUT_TOKENS * model["input_price"]
        + max_tokens * model["output_price"]
    ) / 1000
    if state["estimated_cost_usd"] + reserved_cost > budget["max_estimated_cost_usd"]:
        raise RuntimeError("Estimated-cost budget would be exceeded")
    timeout = min(config.CALL_TIMEOUT_SECONDS, remaining_time)
    return max_tokens, timeout


def call_model(state, role, prompt, semantic_role, seed=None):
    model = config.MODELS[role]
    budget = state["budget"]
    max_tokens, timeout = check_budget(state, role)
    generator = state["generate_fn"] or models.generate
    started = time.monotonic()
    result = generator(
        model["id"],
        prompt,
        max_tokens,
        system_prompt=_system_prompt(state, semantic_role),
        seed=state["seed"] if seed is None else seed,
        timeout=timeout,
    )
    elapsed = time.monotonic() - started

    input_tokens = int(result["input_tokens"])
    output_tokens = int(result["output_tokens"])
    if input_tokens > config.MAX_INPUT_TOKENS:
        raise RuntimeError("Model call exceeded the per-call input-token limit")
    if output_tokens > max_tokens:
        raise RuntimeError("Model call exceeded its reserved output-token limit")

    actual_cost = (
        input_tokens * model["input_price"]
        + output_tokens * model["output_price"]
    ) / 1000
    state["input_tokens"] += input_tokens
    state["output_tokens"] += output_tokens
    state["model_runtime"] += elapsed
    state["estimated_cost_usd"] += actual_cost
    if state["estimated_cost_usd"] > budget["max_estimated_cost_usd"]:
        raise RuntimeError("Actual estimated cost exceeded the declared budget")
    if state["model_runtime"] > budget["max_wall_seconds"]:
        raise RuntimeError("Model calls exceeded the declared wall-clock budget")

    state["calls"].append(
        {
            "role": role,
            "semantic_role": semantic_role,
            "model_id": result["model_id"],
            "seed": state["seed"] if seed is None else seed,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "runtime": elapsed,
            "estimated_cost_usd": actual_cost,
            "mock": result.get("mock", False),
        }
    )
    return result["text"]


def _select(question, candidates, select_visible):
    if select_visible is None:
        raise ValueError("This method requires visible-test candidate selection")
    return select_visible(question, candidates)


def c0_single_model(question, state, select_visible=None):
    return call_model(state, "A", question["prompt"], "solver")


def c1_repeated_single_model(question, state, select_visible=None):
    candidates = [
        call_model(state, "A", question["prompt"], "solver", state["seed"] + index)
        for index in range(config.MAX_ATTEMPTS)
    ]
    return _select(question, candidates, select_visible)


def c2_independent_multi_model(question, state, select_visible=None):
    candidates = [
        call_model(state, role, question["prompt"], "solver")
        for role in ("A", "B", "C")
    ]
    return _select(question, candidates, select_visible)


def c3_debate_critique(question, state, select_visible=None):
    problem = question["prompt"]
    first = call_model(state, "A", problem, "solver")
    critique = call_model(
        state, "B", problem + "\n\nCANDIDATE:\n" + first, "critic"
    )
    return call_model(
        state,
        "A",
        problem + "\n\nCANDIDATE:\n" + first + "\n\nCRITIQUE:\n" + critique,
        "solver",
    )


def c4_sequential_refinement(question, state, select_visible=None):
    context = question["prompt"]
    answer = ""
    for role in ("A", "B", "C"):
        answer = call_model(state, role, context, "solver")
        context += "\n\nPREVIOUS OUTPUT:\n" + answer
    return answer


def c5_role_specialized(question, state, select_visible=None):
    problem = question["prompt"]
    solution = call_model(state, "A", problem, "solver")
    critique = call_model(
        state, "B", problem + "\n\nCANDIDATE SOLUTION:\n" + solution, "critic"
    )
    notes = call_model(
        state,
        "C",
        problem + "\n\nCANDIDATE SOLUTION:\n" + solution + "\n\nCRITIQUE:\n" + critique,
        "verifier",
    )
    return call_model(
        state,
        "D",
        problem
        + "\n\nCANDIDATE SOLUTION:\n"
        + solution
        + "\n\nCRITIQUE:\n"
        + critique
        + "\n\nVERIFICATION NOTES:\n"
        + notes,
        "synthesizer",
    )


def c6_collaborative_verification(question, state, select_visible=None):
    problem = question["prompt"]
    first = call_model(state, "A", problem, "solver")
    critique = call_model(
        state, "B", problem + "\n\nCANDIDATE FROM MODEL A:\n" + first, "critic"
    )
    revised = call_model(
        state,
        "C",
        problem
        + "\n\nINITIAL CANDIDATE FROM MODEL A:\n"
        + first
        + "\n\nCRITIQUE/REFINEMENT FROM MODEL B:\n"
        + critique,
        "synthesizer",
    )
    return _select(question, [first, revised], select_visible)


METHODS = {
    "C0": c0_single_model,
    "C1": c1_repeated_single_model,
    "C2": c2_independent_multi_model,
    "C3": c3_debate_critique,
    "C4": c4_sequential_refinement,
    "C5": c5_role_specialized,
    "C6": c6_collaborative_verification,
}


def run_method(method, question, state, select_visible=None):
    if method not in METHODS:
        raise ValueError(f"Unknown method: {method}")
    return METHODS[method](question, state, select_visible)
