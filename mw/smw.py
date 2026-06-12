# mw/smw.py
from typing import Dict, List, Tuple, Any
from mw.api import MWClient

def _clean_titleish(s: str) -> str:
    # SMW encodes titles like "Foo_Bar#0##" or "John_Lee#3002##"
    if not s:
        return ""
    base = s.split("#", 1)[0]
    return base.replace("_", " ")

def _clean_prop(p: str) -> str:
    # Keep your internal property key but make it readable
    # "Has_time_signature" -> "Has time signature"
    return (p or "").replace("_", " ")

def _clean_value(di: Dict[str, Any]) -> str:
    t = di.get("type")
    item = di.get("item", "")
    if t == 2:
        # literal text
        return str(item)
    if t == 4:
        # boolean (t/f)
        return "true" if str(item).lower() in ("t", "true", "1", "yes") else "false"
    if t == 9:
        # wiki page / entity-like
        return _clean_titleish(str(item))
    # fallback
    return _clean_titleish(str(item)) if isinstance(item, str) else str(item)

def browse_properties(client: MWClient, title: str) -> Tuple[bool, Dict[str, List[str]], str]:
    """
    Exact parser for your SMW browsebysubject JSON.

    Returns (ok, props, err) where props:
      { "Has time signature": ["6/8"], "Is also known as": ["Fannuidh Power", ...] }
    """
    t = (title or "").strip()
    if not t:
        return False, {}, "Empty title"

    status, data = client.get({
        "action": "browsebysubject",
        "subject": t,
        "format": "json",
    })

    if status == 0:
        return False, {}, data.get("_error", "Network error")

    if "error" in data:
        e = data["error"]
        return False, {}, f"{e.get('code','error')}: {e.get('info','')}"

    q = data.get("query", {})
    rows = q.get("data", [])
    if not isinstance(rows, list):
        return False, {}, "Unexpected SMW response: query.data is not a list"

    props: Dict[str, List[str]] = {}

    for row in rows:
        prop_raw = row.get("property", "")
        if not prop_raw:
            continue
        prop = _clean_prop(prop_raw)

        items = row.get("dataitem", []) or []
        vals: List[str] = []
        for di in items:
            if not isinstance(di, dict):
                continue
            v = _clean_value(di)
            if v != "":
                vals.append(v)

        if vals:
            props[prop] = vals

    return True, props, ""
