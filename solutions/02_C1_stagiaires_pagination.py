"""Fix C1 trou 2 : pagination /api/stagiaires.

Remplacer dans collect/sessions.py la fonction upsert_stagiaires en
extrayant d'abord une fonction fetch_all_stagiaires qui boucle sur
next_cursor.
"""

from collect._common import get_api_base_url, http_get_json, log


def fetch_all_stagiaires() -> list[dict]:
    base = get_api_base_url()
    cursor: str | None = None
    items: list[dict] = []
    while True:
        url = f"{base}/api/stagiaires"
        if cursor:
            url = f"{url}?cursor={cursor}"
        payload = http_get_json(url)
        items.extend(payload["items"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    log.info("collect.stagiaires.fetched", count=len(items))
    return items
