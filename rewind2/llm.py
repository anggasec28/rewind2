"""LLM access: Sprites connector gateway client + an offline FakeLLM.

On a real Sprite, the agent holds NO api key. It discovers its connectors
from GET https://api.sprites.dev/v1/gateway/list (the request is
authenticated by the Sprite's own platform identity, not by a header we set)
and calls the provider through the gateway URL, which attaches the stored
credential on the way out.

FakeLLM implements the same propose() interface deterministically for the
demo task, so the whole race runs offline.
"""
from __future__ import annotations

import json
import urllib.request
from typing import Callable

GATEWAY_LIST_URL = "https://api.sprites.dev/v1/gateway/list"

# A proposal is a mapping of relative file path -> full new file content.
Proposal = dict[str, str]


class ConnectorError(RuntimeError):
    pass


class GatewayClient:
    """OpenAI-compatible chat client routed through the Sprites gateway.

    `opener` is injectable for tests; by default it uses urllib with NO
    Authorization header - on a Sprite the gateway authenticates the caller
    by its Sprite identity and injects the provider credential itself.
    """

    def __init__(self, list_url: str = GATEWAY_LIST_URL,
                 opener: Callable[..., object] | None = None,
                 preferred_providers: tuple[str, ...] = ("openrouter", "ollama")):
        self.list_url = list_url
        self._opener = opener or urllib.request.urlopen
        self.preferred_providers = preferred_providers
        self._connection: dict | None = None

    def _get_json(self, url: str) -> dict:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with self._opener(req) as resp:  # type: ignore[operator]
            return json.loads(resp.read().decode("utf-8"))

    def _post_json(self, url: str, payload: dict) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json"})
        with self._opener(req) as resp:  # type: ignore[operator]
            return json.loads(resp.read().decode("utf-8"))

    def discover(self) -> dict:
        """Return the first usable connector connection from the gateway list."""
        if self._connection is not None:
            return self._connection
        try:
            listing = self._get_json(self.list_url)
        except Exception as exc:  # network / not running on a Sprite
            raise ConnectorError(
                f"Could not reach the Sprites gateway at {self.list_url}: {exc}. "
                "Gateway discovery only works from inside a Sprite (or with the "
                "gateway reachable); use FakeLLM for local runs."
            ) from exc
        connections = listing.get("connections") or listing.get("connectors") or []
        ready = [c for c in connections
                 if c.get("base_url") or c.get("gateway_url") or c.get("gateway_base_url")]
        for provider in self.preferred_providers:
            for conn in ready:
                if conn.get("provider") == provider:
                    self._connection = conn
                    return conn
        if ready:
            self._connection = ready[0]
            return ready[0]
        raise ConnectorError(
            "Gateway list returned no ready connectors. Add one in the Sprites "
            "dashboard (org -> Connectors) and set its access policy to allow "
            "this Sprite before racing."
        )

    def gateway_base(self) -> str:
        conn = self.discover()
        base = conn.get("base_url") or conn.get("gateway_url") or conn.get("gateway_base_url")
        return str(base).rstrip("/")

    def chat_completion(self, model: str, messages: list[dict]) -> str:
        url = f"{self.gateway_base()}/v1/chat/completions"
        result = self._post_json(url, {"model": model, "messages": messages})
        try:
            return result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ConnectorError(f"Unexpected chat completion shape from gateway: {result!r}") from exc

    def propose(self, strategy: str, task: str, current_files: dict[str, str],
                model: str = "openai/gpt-4o-mini") -> Proposal:
        """Ask the model for a full-file rewrite of the target module."""
        files_blob = "\n\n".join(f"--- {p} ---\n{c}" for p, c in current_files.items())
        prompt = (
            f"You are a coding agent. Strategy for this attempt: {strategy}.\n"
            f"Task: {task}\n\nCurrent files:\n{files_blob}\n\n"
            "Reply with ONLY a JSON object mapping relative file paths to their "
            "complete new contents."
        )
        content = self.chat_completion(model, [{"role": "user", "content": prompt}])
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Model did not return JSON proposal: {content[:200]!r}") from exc
        if not isinstance(parsed, dict):
            raise ConnectorError("Model proposal was not a JSON object of path -> content")
        return {str(k): str(v) for k, v in parsed.items()}


# --------------------------------------------------------------------------
# FakeLLM: deterministic offline strategies for the demo task.
#
# The demo task is: fix sample_repo/calc.py (add / multiply / clamp).
# Each strategy returns a complete calc.py. Scores are NOT decided here -
# the runner executes the real unittest suite against whatever is written.
# --------------------------------------------------------------------------

_BROKEN = '''"""Calculator module (strategy: fast-guess)."""


def add(a, b):
    return a + b + 1  # off-by-one guess


def multiply(a, b):
    return a + b  # wrong operator entirely


def clamp(value, low, high):
    return value  # bounds ignored
'''

_PARTIAL = '''"""Calculator module (strategy: careful-core)."""


def add(a, b):
    return a + b


def multiply(a, b):
    return a * b


def clamp(value, low, high):
    if value < low:
        return low
    return value  # upper bound forgotten
'''

_CORRECT = '''"""Calculator module (strategy: full-spec)."""


def add(a, b):
    return a + b


def multiply(a, b):
    return a * b


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value
'''

_STRATEGIES: dict[str, str] = {
    "fast-guess": _BROKEN,
    "careful-core": _PARTIAL,
    "full-spec": _CORRECT,
}

#: The race's three timelines, in lane order.
RACE_STRATEGIES: tuple[str, ...] = ("fast-guess", "careful-core", "full-spec")

#: Timeline display metadata: (strategy, model label shown on the dashboard).
TIMELINE_MODELS: dict[str, str] = {
    "fast-guess": "fake/llama-fast",
    "careful-core": "fake/qwen-careful",
    "full-spec": "fake/gpt-full-spec",
}


class FakeLLM:
    """Deterministic propose() for the demo task. No network, no keys."""

    def propose(self, strategy: str, task: str, current_files: dict[str, str]) -> Proposal:
        if strategy not in _STRATEGIES:
            raise ConnectorError(
                f"FakeLLM only knows the demo strategies {sorted(_STRATEGIES)}, got {strategy!r}. "
                "Use GatewayClient with a real model for other tasks."
            )
        return {"calc.py": _STRATEGIES[strategy]}
