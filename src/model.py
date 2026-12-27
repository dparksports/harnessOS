"""The model seam.

CannedModel is the deterministic offline model (M0). OpenAICompatModel speaks
any OpenAI-compatible /chat/completions endpoint (V3) — configured via env,
keys never journaled. Both implement the same turn(index, context) interface.
"""

import json
import time

from protocol import validate_intent

# M30: the kernel is stdlib-only. `requests` is a provider DRIVER, loaded
# on first use — a day-1 install without any third-party packages can
# still run canned agents, schedules, and the whole governance stack.

# M22-0: provider error taxonomy. Transient faults (unreachable endpoint,
# rate limits, 5xx) are retried with backoff; fatal faults (auth, bad
# request) fail immediately — retrying cannot help.
TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}


class ProviderError(Exception):
    pass


class ProviderTransientError(ProviderError):
    """The endpoint hiccoughed (network, rate limit, 5xx) — retryable."""


class ProviderFatalError(ProviderError):
    """The endpoint rejected the request itself — retrying cannot help."""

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

    def __init__(self, steps, name=None, index_offset=0):
        self.steps = steps
        if name:
            self.model_name = name
        # `index_offset`: the turn index this script STARTS at. A forked
        # run resumes at the branch point's turn number, and its
        # continuation must answer that turn with its first step.
        self.index_offset = int(index_offset or 0)

    def turn(self, index, context):
        """Return the step for turn `index`; context carries the working set."""
        i = index - self.index_offset
        if i < 0 or i >= len(self.steps):
            return {"kind": "final", "answer": "script exhausted"}
        return self.steps[i]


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
                 timeout: int = 30, routine_model_name: str = None,
                 max_retries: int = 3, retry_backoff: float = 0.2,
                 pricing: dict = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model_name = model_name
        self.routine_model_name = routine_model_name or model_name
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        # M22-0: per-turn cost accounting. Optional price sheet in USD per
        # 1k tokens; without one, cost is journaled as 0.0 (tokens still are).
        self.pricing = pricing or {}
        self.last_usage = None  # set per turn; the agent consumes it

    @classmethod
    def from_env(cls, **overrides):
        """M22-4: credentials come from the environment only — never from
        code, configs, or the journal.

        One set of names is documented (README, SPEC, run.py):
        HARNESSOS_MODEL_BASE_URL, HARNESSOS_MODEL_API_KEY,
        HARNESSOS_MODEL_NAME. This method used to read a second, shorter
        set (HARNESSOS_BASE_URL, ...) that nothing else understood; those
        are still honored when the documented name is unset, so no existing
        environment breaks."""
        import os

        def pick(documented: str, legacy: str):
            return os.environ.get(documented) or os.environ.get(legacy)

        config = {
            "base_url": pick("HARNESSOS_MODEL_BASE_URL", "HARNESSOS_BASE_URL"),
            "api_key": pick("HARNESSOS_MODEL_API_KEY", "HARNESSOS_API_KEY"),
            "model_name": pick("HARNESSOS_MODEL_NAME", "HARNESSOS_MODEL")
            or "default",
        }
        config.update(overrides)
        missing = [k for k in ("base_url", "api_key") if not config.get(k)]
        if missing:
            raise ValueError(
                "missing provider env: "
                + ", ".join(m.upper() for m in missing))
        return cls(**config)

    def model_for(self, tier: str):
        """M9-3: real-model tiering — returns a view that turns with the
        tier's model name against the same endpoint."""
        name = self.routine_model_name if tier == "routine" \
            else self.model_name
        return _EndpointView(self, name)

    def _post_with_retry(self, model_name: str, messages: list):
        """One HTTP call with bounded transient retries. Fatal faults and
        exhausted retries raise the classified provider errors."""
        import requests  # provider driver, loaded on first use
        last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": model_name, "messages": messages},
                    timeout=self.timeout,
                )
            except (requests.ConnectionError, requests.Timeout) as e:
                last_error = e
            else:
                if resp.status_code < 400:
                    return resp
                if resp.status_code in TRANSIENT_STATUS:
                    last_error = ProviderTransientError(
                        f"HTTP {resp.status_code}")
                else:
                    raise ProviderFatalError(
                        f"provider rejected request: HTTP {resp.status_code}")
            if attempt < self.max_retries:
                time.sleep(self.retry_backoff * (2 ** attempt))
        raise ProviderTransientError(
            f"provider unavailable after {self.max_retries + 1} attempts: "
            f"{last_error}")

    @staticmethod
    def _count(value) -> int:
        """A token count as an int; anything unreadable counts as absent
        (and is then estimated), never as a crash or as free usage."""
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    def _usage_of(self, usage, context: str, content: str) -> dict:
        """Provider-reported usage, else the deterministic estimate. A
        payload without usage used to read as zero tokens: a provider that
        omits the field ran for free, and no budget ever moved."""
        usage = usage if isinstance(usage, dict) else {}
        input_tokens = self._count(usage.get("prompt_tokens"))
        output_tokens = self._count(usage.get("completion_tokens"))
        estimated = False
        if input_tokens <= 0:
            input_tokens = estimate_tokens(SYSTEM_PROMPT) + \
                estimate_tokens(context)
            estimated = True
        if output_tokens <= 0:
            output_tokens = estimate_tokens(content)
            estimated = True
        return {"input_tokens": input_tokens, "output_tokens": output_tokens,
                "estimated": estimated}

    def _cost_of(self, input_tokens: int, output_tokens: int) -> float:
        return (self.pricing.get("input_per_1k", 0.0) * input_tokens
                + self.pricing.get("output_per_1k", 0.0) * output_tokens) \
            / 1000.0

    def turn_with(self, model_name: str, index: int, context: str) -> dict:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": context},
        ]
        repair_used = False
        # every call this turn makes is on the meter: a repair attempt
        # used to overwrite the first attempt's usage in `last_usage`
        self.last_usage = None
        while True:
            resp = self._post_with_retry(model_name, messages)
            try:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise ValueError("content is not a string")
            except (ValueError, KeyError, IndexError, TypeError) as e:
                # an empty choices list or a non-dict payload is the
                # provider's fault too, not a crash in the loop
                raise ProviderFatalError(
                    f"provider returned a malformed payload: {e}") from e
            call_usage = self._usage_of(data.get("usage"), context, content)
            if self.last_usage is None:
                self.last_usage = call_usage
            else:
                for key in ("input_tokens", "output_tokens"):
                    self.last_usage[key] += call_usage[key]
            self.last_usage["cost_usd"] = round(self._cost_of(
                self.last_usage["input_tokens"],
                self.last_usage["output_tokens"]), 6)
            try:
                return parse_model_response(content)
            except (ValueError, KeyError) as e:
                if not repair_used:
                    repair_used = True
                    messages = messages + [
                        {"role": "assistant", "content": content},
                        {"role": "user",
                         "content": (f"Invalid response ({e}). Respond ONLY "
                                     "with the JSON object.")},
                    ]
                    continue
                return {"kind": "final",
                        "answer": "model produced invalid output"}

    def turn(self, index, context):
        return self.turn_with(self.model_name, index, context)


class _EndpointView:
    def __init__(self, parent, model_name):
        self.parent = parent
        self.model_name = model_name

    def turn(self, index, context):
        return self.parent.turn_with(self.model_name, index, context)
