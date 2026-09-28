"""The model seam.

CannedModel is the deterministic offline model (M0). OpenAICompatModel speaks
any OpenAI-compatible /chat/completions endpoint (V3) — configured via env,
keys never journaled. Both implement the same turn(index, context) interface.
"""

import json

import requests

from protocol import validate_intent

SYSTEM_PROMPT = (
    "You are an agent running inside harnessOS. You cannot execute anything "
    "yourself: you propose intents, and the OS monitor admits or denies them "
    "against the run's capabilities. Respond ONLY with a single JSON object, "
    'either {"kind": "intent", "intent": {...}} or '
    '{"kind": "final", "answer": "..."}.'
)


def estimate_tokens(text: str) -> int:
    """Deterministic estimate used when the provider does not report usage."""
    return (len(text) + 3) // 4


def parse_model_response(content: str) -> dict:
    """Strip optional code fences, parse, and validate the response envelope."""
    text = content.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1:]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    data = json.loads(text.strip())
    if not isinstance(data, dict):
        raise ValueError("response must be a JSON object")
    kind = data.get("kind")
    if kind == "intent":
        validate_intent(data.get("intent"))
        return {"kind": "intent", "intent": data["intent"]}
    if kind == "final":
        if not isinstance(data.get("answer"), str):
            raise ValueError("final requires an answer string")
        return {"kind": "final", "answer": data["answer"]}
    raise ValueError(f"unknown response kind: {kind!r}")


class CannedModel:
    model_name = "canned"

    def __init__(self, steps, name=None):
        self.steps = steps
        if name:
            self.model_name = name

    def turn(self, index, context):
        """Return the step for turn `index`; context carries the working set."""
        if index >= len(self.steps):
            return {"kind": "final", "answer": "script exhausted"}
        return self.steps[index]


class TieredCannedModel:
    """big.LITTLE for canned runs (M7-2): exposes two tiers behind the same
    turn() contract; the agent picks the tier per step via the policy."""

    model_name = "tiered-canned"

    def __init__(self, routine, complex_model):
        self.routine = routine
        self.complex = complex_model

    def model_for(self, tier: str):
        return self.complex if tier == "complex" else self.routine

    def turn(self, index, context):
        # direct use (no policy) falls through to the complex tier
        return self.complex.turn(index, context)


class OpenAICompatModel:
    def __init__(self, base_url: str, api_key: str, model_name: str,
                 timeout: int = 30, routine_model_name: str = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name
        self.routine_model_name = routine_model_name or model_name
        self.timeout = timeout
        self.last_usage = None  # set per turn; the agent consumes it

    def model_for(self, tier: str):
        """M9-3: real-model tiering — returns a view that turns with the
        tier's model name against the same endpoint."""
        name = self.routine_model_name if tier == "routine" \
            else self.model_name
        return _EndpointView(self, name)

    def turn_with(self, model_name: str, index: int, context: str) -> dict:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": context},
        ]
        for attempt in range(2):  # one repair retry, no more
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": model_name, "messages": messages},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            self.last_usage = {"input_tokens": usage.get("prompt_tokens"),
                               "output_tokens": usage.get("completion_tokens")}
            content = data["choices"][0]["message"]["content"]
            try:
                return parse_model_response(content)
            except (ValueError, KeyError) as e:
                if attempt == 0:
                    messages = messages + [
                        {"role": "assistant", "content": content},
                        {"role": "user",
                         "content": (f"Invalid response ({e}). Respond ONLY "
                                     "with the JSON object.")},
                    ]
                    continue
                return {"kind": "final", "answer": "model produced invalid output"}
        return {"kind": "final", "answer": "model produced invalid output"}

    def turn(self, index, context):
        return self.turn_with(self.model_name, index, context)


class _EndpointView:
    def __init__(self, parent, model_name):
        self.parent = parent
        self.model_name = model_name

    def turn(self, index, context):
        return self.parent.turn_with(self.model_name, index, context)
