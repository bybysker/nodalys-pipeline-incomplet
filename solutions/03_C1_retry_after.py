"""Fix C1 trou 3 : honorer Retry-After dans collect/_common.py.

Remplacer le @retry tenacity par une boucle manuelle qui parse le
header Retry-After quand le serveur le renvoie (et fait du backoff
exponentiel borné sur les autres erreurs).
"""

import time
import httpx
from collect._common import log

MAX_RETRIES = 6
MAX_BACKOFF = 30.0


def http_get_json(url: str, **kwargs) -> dict:
    backoff = 1.0
    for attempt in range(1, MAX_RETRIES + 1):
        with httpx.Client(timeout=10.0) as client:
            response = client.get(url, **kwargs)
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            wait = float(retry_after) if retry_after else backoff
            log.warning("http.rate_limited", url=url, attempt=attempt, wait_s=wait)
            time.sleep(min(wait, MAX_BACKOFF))
            backoff = min(backoff * 2, MAX_BACKOFF)
            continue
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"http_get_json: {MAX_RETRIES} tentatives échouées pour {url}")
