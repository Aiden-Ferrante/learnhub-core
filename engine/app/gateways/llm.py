"""Ollama chat completions over the native HTTP API (httpx, no framework).

JSON-schema/Pydantic-constrained generation. Local and keyless by default; a model named
``claude:<model>`` is the one exception and goes to the host's Claude CLI instead (see
``CLAUDE_PREFIX`` below). For Ollama it calls the
**native** ``/api/chat`` endpoint (NOT the OpenAI-compat ``/v1`` shim) with ``format``
set to a JSON schema, so the model is grammar-constrained to emit matching JSON.
``OLLAMA_BASE_URL`` is the native root (``http://host:11434``); a stale ``/v1`` suffix
from old .env files is stripped defensively.

The public helper (``ollama_structured_completion``) keeps its ``(result, error)``
tuple contract so every call site is unchanged. Per-request model selection (the UI
model picker) is preserved by passing the model per call — nothing is bound at
construction.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Any

import httpx
from pydantic import BaseModel

DEFAULT_TIMEOUT = 120.0

# A model named ``claude:<model>`` (``claude:sonnet``, ``claude:opus``) is served by the
# host's Claude Code CLI on the user's own login instead of Ollama (v0.23.0, the human's
# call for practice authoring). The CLI lives on the host, not in the container image, so
# inside Docker such a model returns an error through the usual (None, error) contract.
CLAUDE_PREFIX = "claude:"


def ollama_base_url() -> str:
    """Ollama's native API root (``http://host:11434``). One defensive strip: stale
    ``.env.local`` files may still carry the retired OpenAI-compat ``/v1`` suffix."""
    base = (os.environ.get("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    return base[:-3].rstrip("/") if base.endswith("/v1") else base


def ollama_model() -> str:
    return os.environ.get("OLLAMA_MODEL") or "llama3.1:8b"


def _num_ctx() -> int:
    """Context window for EVERY Ollama call. Left unset, Ollama's server default (2-4K
    tokens) silently TRUNCATES longer prompts — with a ~4K-char extraction system prompt
    that meant long sections lost their tails and nobody saw an error. The GB10's unified
    memory affords a generous window; override via ``OLLAMA_NUM_CTX``."""
    try:
        return int(os.environ.get("OLLAMA_NUM_CTX") or 32768)
    except ValueError:
        return 32768


def ollama_structured_completion(
    messages: list[dict[str, str]],
    json_schema: dict[str, Any] | type[BaseModel],
    temperature: float = 0.2,
    model: str | None = None,
    timeout: float = 300.0,
) -> tuple[dict[str, Any] | None, str | None]:
    """Chat completion constrained to a schema. Returns ``(parsed_obj, error)``.

    ``json_schema`` may be either a raw JSON-schema ``dict`` or a Pydantic ``BaseModel``
    subclass. Either way Ollama's native ``format`` field constrains generation to the
    schema. Pydantic inputs are validated on the way out (coercion + defaults) and
    ``model_dump()``-ed, so downstream key names are unchanged (the schema classes use
    wire-format field names directly — no aliasing)."""
    pyd = isinstance(json_schema, type) and issubclass(json_schema, BaseModel)
    schema = json_schema.model_json_schema() if pyd else json_schema
    # Resolve the default first, so an OLLAMA_MODEL of ``claude:<model>`` reaches Claude too.
    model = model or ollama_model()
    if model.startswith(CLAUDE_PREFIX):
        parsed, err = _claude_structured(messages, schema, model[len(CLAUDE_PREFIX):], timeout)
        if err:
            return None, err
        try:
            return (json_schema.model_validate(parsed).model_dump() if pyd else parsed), None
        except Exception as e:  # noqa: BLE001
            return None, str(e)
    try:
        resp = httpx.post(
            f"{ollama_base_url()}/api/chat",
            json={
                "model": model,
                "messages": messages,
                "format": schema,
                "stream": False,
                "options": {"temperature": temperature, "num_ctx": _num_ctx()},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        content = (resp.json().get("message") or {}).get("content") or ""
        if not content.strip():
            return None, "No structured content in response"
        parsed = json.loads(content)
        if pyd:
            parsed = json_schema.model_validate(parsed).model_dump()
        return parsed, None
    except Exception as e:  # noqa: BLE001 — preserve the (None, error) contract for callers
        return None, str(e)


def _claude_structured(
    messages: list[dict[str, str]], schema: dict[str, Any], model: str, timeout: float
) -> tuple[dict[str, Any] | None, str | None]:
    """One schema-constrained call through ``claude -p``: no tools, no MCP servers, no
    settings or session, so the model sees only these messages. System messages become the
    system prompt; the rest go on stdin in order."""
    exe = shutil.which("claude")
    if not exe:
        return _claude_via_bridge(messages, schema, model, timeout)
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
    prompt = "\n\n".join(m["content"] for m in messages if m.get("role") != "system")
    cmd = [exe, "-p", "--model", model, "--output-format", "json",
           "--json-schema", json.dumps(schema), "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence"]
    if system:
        cmd += ["--system-prompt", system]
    try:
        out = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
        data = json.loads(out.stdout or "{}")
    except Exception as e:  # noqa: BLE001
        return None, str(e)
    log = os.environ.get("LEARN_CLAUDE_USAGE_LOG")
    if log:  # one JSON line per call: what the authoring actually costs in tokens
        try:
            with open(log, "a") as f:
                f.write(json.dumps({"model": model, "usage": data.get("modelUsage"),
                                    "costUSD": data.get("total_cost_usd")}) + "\n")
        except OSError:
            pass
    if data.get("is_error") or data.get("subtype") != "success":
        return None, f"claude: {data.get('subtype') or out.stderr.strip()[:200] or 'no result'}"
    parsed = data.get("structured_output")
    if not isinstance(parsed, dict):
        return None, "No structured content in response"
    return parsed, None


def _claude_via_bridge(
    messages: list[dict[str, str]], schema: dict[str, Any], model: str, timeout: float
) -> tuple[dict[str, Any] | None, str | None]:
    """Inside the container there is no CLI: ``CLAUDE_BRIDGE_URL`` (models/claude-bridge/claude_bridge.py
    on the host) makes the same call there."""
    url = os.environ.get("CLAUDE_BRIDGE_URL")
    if not url:
        return None, "claude CLI not found and CLAUDE_BRIDGE_URL unset (claude:* needs one)"
    try:
        resp = httpx.post(
            f"{url.rstrip('/')}/structured",
            json={"messages": messages, "schema": schema, "model": model, "timeout": timeout},
            headers={"x-bridge-token": os.environ.get("CLAUDE_BRIDGE_TOKEN", "")},
            timeout=timeout + 30,
        )
        resp.raise_for_status()
        body = resp.json()
    except Exception as e:  # noqa: BLE001
        return None, f"claude bridge: {e}"
    return body.get("result"), body.get("error")
