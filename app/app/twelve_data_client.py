
import asyncio
import time

import httpx


TWELVE_DATA_MIN_REQUEST_INTERVAL = 15

_twelve_lock = asyncio.Lock()
_last_twelve_request = 0.0


async def request_twelve_data(url, params, timeout=30):
    global _last_twelve_request

    async with _twelve_lock:
        elapsed = time.monotonic() - _last_twelve_request
        wait_time = TWELVE_DATA_MIN_REQUEST_INTERVAL - elapsed

        if wait_time > 0:
            await asyncio.sleep(wait_time)

        _last_twelve_request = time.monotonic()

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()

                data = response.json()

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if status_code == 429:
                raise ValueError(
                    "Twelve Data rate limit exceeded (HTTP 429)"
                ) from None

            raise ValueError(
                f"Twelve Data HTTP error ({status_code})"
            ) from None

        except httpx.RequestError:
            raise ValueError(
                "Twelve Data connection error"
            ) from None

        except ValueError:
            raise ValueError(
                "Twelve Data returned invalid JSON"
            ) from None

        if not isinstance(data, dict):
            raise ValueError(
                "Twelve Data returned an invalid response"
            )

        return data
