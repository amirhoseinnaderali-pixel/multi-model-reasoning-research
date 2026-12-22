import os
import time

import config


def require_api_key():
    if not os.getenv(config.API_KEY_ENV):
        raise RuntimeError(f"{config.API_KEY_ENV} is required for real experiments")


def generate(
    model,
    prompt,
    max_tokens,
    system_prompt="",
    seed=None,
    timeout=config.CALL_TIMEOUT_SECONDS,
):
    require_api_key()
    try:
        from openai import OpenAI
    except ImportError as error:
        raise RuntimeError("Install the OpenAI SDK with: pip install -r requirements.txt") from error

    client = OpenAI(
        api_key=os.environ[config.API_KEY_ENV],
        timeout=timeout,
        max_retries=0,
    )
    started = time.monotonic()
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        temperature=config.TEMPERATURE,
        top_p=1,
        reasoning_effort="none",
        service_tier="default",
        max_completion_tokens=max_tokens,
        seed=config.RANDOM_SEED if seed is None else seed,
    )
    usage = response.usage
    if usage is None or usage.prompt_tokens is None or usage.completion_tokens is None:
        raise RuntimeError("The provider did not return token usage; refusing estimated counts")

    return {
        "text": response.choices[0].message.content or "",
        "input_tokens": int(usage.prompt_tokens),
        "output_tokens": int(usage.completion_tokens),
        "execution_time": time.monotonic() - started,
        "model_id": response.model or model,
        "mock": False,
    }


def mock_generate(
    model,
    prompt,
    max_tokens,
    system_prompt="",
    seed=None,
    timeout=None,
):
    text = "def add(a, b):\n    return a + b"
    return {
        "text": text,
        "input_tokens": max(1, len((system_prompt + prompt).split())),
        "output_tokens": len(text.split()),
        "execution_time": 0.0,
        "model_id": model,
        "mock": True,
    }
