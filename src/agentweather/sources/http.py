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
            )
            if response.status_code == 429 or response.status_code >= 500:
                last_error = f"provider returned HTTP {response.status_code}"
                if attempt + 1 < attempts:
                    time.sleep(min(2**attempt, 8))
                    continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ProviderError("Provider returned an unexpected JSON shape.")
            return payload
        except requests.RequestException as exc:
            last_error = f"network request failed ({type(exc).__name__})"
            if attempt + 1 < attempts:
                time.sleep(min(2**attempt, 8))
        except ValueError as exc:
            raise ProviderError("Provider returned invalid JSON.") from exc
    raise ProviderError(last_error)
