from __future__ import annotations

import base64
import json
import os
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

from openai import OpenAI, OpenAIError
from openai.types.chat import ChatCompletion

from app.savant.packer import extract_pdf_text

DEFAULT_BASE_URL = "https://api.subq.ai/v1"
DEFAULT_MODEL = "subq-savant-1.4"
DEFAULT_TIMEOUT = 300.0
REASONING_EFFORTS = frozenset({"low", "high", "max"})
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class SavantError(RuntimeError):
    """Base class for SubQ Savant integration errors."""


class SavantConfigError(SavantError):
    """Raised when the SubQ Savant client is not configured."""


class SavantAPIError(SavantError):
    """Raised when a SubQ Savant API call fails."""


class SavantResponseError(SavantError):
    """Raised when a SubQ Savant response cannot be parsed or validated."""


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, raw_value = stripped.partition("=")
        key = key.strip()
        value = raw_value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _setting(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is not None:
        return value
    return _read_env_file(ENV_FILE).get(name, default)


def build_completion_payload(
    model: str,
    messages: Sequence[dict[str, Any]],
    *,
    temperature: int | float | Decimal | None = None,
    reasoning_effort: str = "high",
    response_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if reasoning_effort not in REASONING_EFFORTS:
        raise ValueError(
            f"reasoning_effort must be one of {sorted(REASONING_EFFORTS)}, got "
            f"{reasoning_effort!r}: reasoning can never be disabled"
        )
    if temperature is not None and temperature != 1:
        raise ValueError(
            f"SubQ Savant only supports temperature=1 (or omitting it), got {temperature!r}"
        )
    payload: dict[str, Any] = {
        "model": model,
        "messages": list(messages),
        "reasoning_effort": reasoning_effort,
    }
    if temperature is not None:
        payload["temperature"] = 1
    if response_format is not None:
        payload["response_format"] = response_format
    return payload


def pdf_content_part(pdf_path: Path) -> dict[str, Any]:
    encoded = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
    return {
        "type": "file",
        "file": {
            "filename": pdf_path.name,
            "file_data": f"data:application/pdf;base64,{encoded}",
        },
    }


def build_user_content(
    text: str,
    pdf_paths: Sequence[Path] = (),
    *,
    inline_pdf_parts: bool = True,
) -> list[dict[str, Any]]:
    parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for path in pdf_paths:
        if inline_pdf_parts:
            parts.append(pdf_content_part(path))
        else:
            parts.append({"type": "text", "text": f"[PDF {path.name}]\n{extract_pdf_text(path)}"})
    return parts


def parse_json_response(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise SavantResponseError(
            f"SubQ Savant returned invalid JSON ({exc}); raw response: {text[:500]!r}"
        ) from exc
    if not isinstance(parsed, dict):
        raise SavantResponseError(
            f"SubQ Savant returned JSON {type(parsed).__name__}, expected an object"
        )
    return parsed


class SubQSavantClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        openai_client: OpenAI | None = None,
    ) -> None:
        resolved_key = api_key if api_key is not None else _setting("SUBQ_API_KEY")
        if not resolved_key:
            raise SavantConfigError(
                "SUBQ_API_KEY is not set; export it or add it to the repository .env file"
            )
        self._model = model or _setting("SUBQ_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL
        self._base_url = base_url or _setting("SUBQ_BASE_URL", DEFAULT_BASE_URL) or DEFAULT_BASE_URL
        self._client = openai_client or OpenAI(
            api_key=resolved_key,
            base_url=self._base_url,
            timeout=timeout,
        )

    @property
    def model(self) -> str:
        return self._model

    @property
    def base_url(self) -> str:
        return self._base_url

    def complete(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: int | float | Decimal | None = None,
        reasoning_effort: str = "high",
        response_format: dict[str, Any] | None = None,
    ) -> str:
        payload = build_completion_payload(
            self._model,
            messages,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
            response_format=response_format,
        )
        try:
            completion: ChatCompletion = self._client.chat.completions.create(**payload)
        except OpenAIError as exc:
            raise SavantAPIError(f"SubQ Savant API error: {exc}") from exc
        if not completion.choices:
            raise SavantResponseError("SubQ Savant returned no choices")
        content = completion.choices[0].message.content
        if not content:
            raise SavantResponseError("SubQ Savant returned an empty response")
        return content

    def complete_json(
        self,
        messages: Sequence[dict[str, Any]],
        *,
        temperature: int | float | Decimal | None = None,
        reasoning_effort: str = "high",
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        text = self.complete(
            messages,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
            response_format=response_format,
        )
        return parse_json_response(text)
