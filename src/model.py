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
    def __init__(self, steps):
        self.steps = steps

    def turn(self, index, context):
        """Return the step for turn `index`; context carries the working set."""
        if index >= len(self.steps):
            return {"kind": "final", "answer": "script exhausted"}
        return self.steps[index]


class OpenAICompatModel:
    def __init__(self, base_url: str, api_key: str, model_name: str,
                 timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name
        self.timeout = timeout
        self.last_usage = None  # set per turn; the agent consumes it

    def turn(self, index, context):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": context},
        ]
        for attempt in range(2):  # one repair retry, no more
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model_name, "messages": messages},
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
