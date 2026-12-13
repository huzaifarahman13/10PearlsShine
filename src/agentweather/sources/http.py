"""Small HTTP helper with bounded retries and sanitized errors."""
from __future__ import annotations

import time
from typing import Any

import requests


class ProviderError(RuntimeError):
    """A data provider request failed."""


def get_json(
    url: str,
    params: dict[str, str | int | float],
    *,
    timeout_seconds: int = 20,
    attempts: int = 3,
) -> dict[str, Any]:
    last_error = "unknown provider error"
    for attempt in range(attempts):
        try:
            response = requests.get(
                url,
                params=params,
                timeout=timeout_seconds,
                headers={"User-Agent": "10PearlsShine-AgentWeather/0.1"},
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            last_error = f"network request failed ({type(exc).__name__})"
        else:
            code = response.status_code
            if 200 <= code < 300:
                try:
                    payload = response.json()
                except ValueError:
                    raise ProviderError("Provider returned invalid JSON.") from None
                if not isinstance(payload, dict):
                    raise ProviderError("Provider returned an unexpected JSON shape.")
                return payload
            last_error = f"provider returned HTTP {code}"
            if code != 429 and code < 500:
                raise ProviderError(last_error)
        if attempt + 1 < attempts:
            time.sleep(min(2**attempt, 8))
    raise ProviderError(last_error)
