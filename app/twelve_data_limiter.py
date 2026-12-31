
import asyncio
import time
import httpx

TWELVE_DATA_URL = "https://api.twelvedata.com"

MIN_REQUEST_INTERVAL = 15

_request_lock = asyncio.Lock()
_last_request_time = 0.0


async def twelve_data_get(url, params, timeout=30):
    global _last_request_time

    async with _request_lock:
        elapsed = time.monotonic() - _last_request_time
        wait_time = MIN_REQUEST_INTERVAL - elapsed

        if wait_time > 0:
            await asyncio.sleep(wait_time)

        _last_request_time = time.monotonic()

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                url,
                params=params
            )
            response.raise_for_status()
            return response.json()
