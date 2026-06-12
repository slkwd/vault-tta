from typing import List, Tuple, Optional

import config
from mw.api import MWClient


def _default_results_limit() -> int:
    """
    Default globale per i risultati 'veri' (non suggestions).
    """
    try:
        return int(getattr(config, "TTA_SEARCH_MAX_RESULTS", 20))
    except Exception:
        return 20


def suggest(client: MWClient, prefix: str, limit: int = 10, namespace: int = 0) -> Tuple[bool, List[str], str]:
    """
    Returns (ok, titles, err).
    Uses CirrusSearch prefix query: srsearch="prefix*"

    Nota: per le suggestions lasciamo un default più basso (10).
    La policy TTA_SEARCH_MAX_RESULTS è per i RESULTS, non per i suggerimenti.
    """
    q = (prefix or "").strip()
    if not q:
        return True, [], ""

    status, data = client.get({
        "action": "query",
        "list": "search",
        "srsearch": f"{q}*",
        "srnamespace": str(namespace),
        "srlimit": str(limit),
        "srwhat": "text",
        "format": "json",
    })

    if status != 200:
        return False, [], f"HTTP {status}"

    try:
        items = (((data or {}).get("query") or {}).get("search")) or []
        titles = [it.get("title", "") for it in items if it.get("title")]
        return True, titles, ""
    except Exception as e:
        return False, [], str(e)


def search_titles(
    client: MWClient,
    query: str,
    limit: Optional[int] = None,
    namespace: int = 0,
    what: str = "text",
) -> Tuple[bool, List[str], str]:
    """
    Search "vera" (non prefix) tramite MediaWiki list=search.
    Returns (ok, titles, err).

    Se limit è None -> usa config.TTA_SEARCH_MAX_RESULTS.
    """
    q = (query or "").strip()
    if not q:
        return True, [], ""

    if limit is None:
        limit = _default_results_limit()

    status, data = client.get({
        "action": "query",
        "list": "search",
        "srsearch": q,
        "srnamespace": str(namespace),
        "srlimit": str(limit),
        "srwhat": str(what),
        "format": "json",
    })

    if status != 200:
        return False, [], f"HTTP {status}"

    try:
        items = (((data or {}).get("query") or {}).get("search")) or []
        titles = [it.get("title", "") for it in items if it.get("title")]
        return True, titles, ""
    except Exception as e:
        return False, [], str(e)


def page_preview(client: MWClient, title: str, max_chars: int = 800) -> Tuple[bool, str, str]:
    """
    Returns (ok, text, err).

    In ui/search.py viene usata anche come "exists check":
        okann, _, _ = page_preview(client, f"Annotation:{title}")
        has_annotation = bool(okann)

    Quindi:
    - ok=True se la pagina ESISTE (anche se extract vuoto)
    - ok=False se manca / errore
    """
    t = (title or "").strip()
    if not t:
        return False, "", "empty title"

    # extracts è il modo più leggero per avere un preview testo (plain)
    status, data = client.get({
        "action": "query",
        "prop": "extracts",
        "exintro": "1",
        "explaintext": "1",
        "exchars": str(max_chars),
        "redirects": "1",
        "titles": t,
        "format": "json",
    })

    if status != 200:
        return False, "", f"HTTP {status}"

    try:
        pages = (((data or {}).get("query") or {}).get("pages")) or {}
        # pages è un dict con chiavi pageid (string/int). Prendiamo la prima.
        first = next(iter(pages.values()), None)
        if not first:
            return False, "", "no pages"

        if "missing" in first:
            return False, "", "missing"

        extract = first.get("extract") or ""
        return True, extract, ""
    except Exception as e:
        return False, "", str(e)
