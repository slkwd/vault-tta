# /opt/vault-tta/mw/annotations.py
from typing import Dict, Tuple
import re
import html as _html

from mw.api import MWClient


ANNOTATION_NS = 204  # Annotation: namespace id (ok così com'è)


def _annotation_title(tune_title: str) -> str:
    t = (tune_title or "").strip().replace("_", " ")
    return f"Annotation:{t}"


# -----------------------------
# HTML -> plain text (stdlib)
# -----------------------------
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"(?is)<(script|style)\b.*?>.*?</\1>")
_COMMENT_RE = re.compile(r"(?is)<!--.*?-->")
_SUP_REF_RE = re.compile(r'(?is)<sup\b[^>]*class="reference"[^>]*>.*?</sup>')


def _html_to_text(html: str) -> str:
    """
    Converte l'HTML renderizzato da MediaWiki in plain text leggibile.
    Robusto su markup vecchio/nuovo, senza dipendenze esterne.
    """
    if not html:
        return ""

    s = html

    # rimuovi junk
    s = _COMMENT_RE.sub("", s)
    s = _SCRIPT_RE.sub("", s)
    s = _SUP_REF_RE.sub("", s)

    # normalizza alcuni elementi in newline prima di strip dei tag
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</p\s*>", "\n\n", s)
    s = re.sub(r"(?i)</div\s*>", "\n", s)
    s = re.sub(r"(?i)</h[1-6]\s*>", "\n\n", s)
    s = re.sub(r"(?i)</blockquote\s*>", "\n\n", s)
    s = re.sub(r"(?i)</li\s*>", "\n", s)
    s = re.sub(r"(?i)<li\b[^>]*>", "\n- ", s)
    s = re.sub(r"(?i)<hr\b[^>]*>", "\n" + ("-" * 40) + "\n", s)

    # strip tags
    s = _TAG_RE.sub("", s)

    # decode entità HTML
    s = _html.unescape(s)

    # pulizia spazi
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = "\n".join(line.rstrip() for line in s.split("\n")).strip()

    return s


# -----------------------------
# Public API (compat)
# -----------------------------
def fetch_annotation_preview(
    client: MWClient,
    tune_title: str,
    max_chars: int = 1200,
    timeout: int = 25,
) -> Tuple[bool, Dict[str, str], str]:
    """
    Compat con la vecchia API:
      returns (ok, payload, err)
      payload = { exists, title, fullurl, excerpt }

    Ora usa action=parse per rendere HTML e poi convertirlo in plain text.
    """
    ann_title = _annotation_title(tune_title)

    # 1) esistenza + fullurl
    status, data = client.get(
        {
            "action": "query",
            "prop": "info",
            "inprop": "url",
            "titles": ann_title,
            "format": "json",
        },
        timeout=timeout,
    )

    if status == 0:
        return False, {}, data.get("_error", "Network error")
    if "error" in data:
        e = data["error"]
        return False, {}, f"{e.get('code','error')}: {e.get('info','')}"

    pages = (data.get("query", {}) or {}).get("pages", {}) or {}
    page = next(iter(pages.values()), {}) if isinstance(pages, dict) else {}
    if not page or page.get("missing") is not None or page.get("pageid") is None:
        return False, {}, "Missing"

    canonical_title = page.get("title") or ann_title
    fullurl = page.get("fullurl") or ""

    # 2) parse HTML renderizzato
    status2, data2 = client.get(
        {
            "action": "parse",
            "page": canonical_title,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
            "disableeditsection": "1",
        },
        timeout=timeout,
    )

    if status2 == 0:
        return False, {}, data2.get("_error", "Network error")
    if "error" in data2:
        e = data2["error"]
        return False, {}, f"{e.get('code','error')}: {e.get('info','')}"

    parse = data2.get("parse") or {}
    html_text = parse.get("text") or ""
    plain = _html_to_text(html_text)

    if not plain:
        plain = "(annotation exists, but no readable text was produced)"

    excerpt = plain[:max_chars] + ("…" if len(plain) > max_chars else "")

    return True, {
        "exists": "1",
        "title": canonical_title,
        "fullurl": fullurl,
        "excerpt": excerpt,
    }, ""


def fetch_annotation_text(
    client: MWClient,
    title: str,
    timeout: int = 25,
) -> Tuple[bool, Dict[str, str], str]:
    """
    Restituisce annotation renderizzata via action=parse e convertita in testo.
    Returns: (ok, payload, err)
      payload = { "title", "fullurl", "text" }
    """
    t = (title or "").strip().replace("_", " ")
    if not t:
        return False, {}, "Empty title"

    page_title = t if t.startswith("Annotation:") else f"Annotation:{t}"

    # 1) check exists + fullurl
    status, data = client.get(
        {
            "action": "query",
            "prop": "info",
            "inprop": "url",
            "titles": page_title,
            "format": "json",
        },
        timeout=timeout,
    )

    if status == 0:
        return False, {}, data.get("_error", "Network error")
    if "error" in data:
        e = data["error"]
        return False, {}, f"{e.get('code','error')}: {e.get('info','')}"

    pages = (data.get("query", {}) or {}).get("pages", {}) or {}
    page = next(iter(pages.values()), {}) if isinstance(pages, dict) else {}
    if not page or page.get("missing") is not None or page.get("pageid") is None:
        return False, {}, "Missing"

    canonical_title = page.get("title") or page_title
    fullurl = page.get("fullurl") or ""

    # 2) parse -> HTML renderizzato
    status2, data2 = client.get(
        {
            "action": "parse",
            "page": canonical_title,
            "prop": "text",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
            "disableeditsection": "1",
        },
        timeout=timeout,
    )

    if status2 == 0:
        return False, {}, data2.get("_error", "Network error")
    if "error" in data2:
        e = data2["error"]
        return False, {}, f"{e.get('code','error')}: {e.get('info','')}"

    parse = data2.get("parse") or {}
    html_text = parse.get("text") or ""
    text = _html_to_text(html_text) or "(annotation exists, but no readable text was produced)"

    return True, {"title": canonical_title, "fullurl": fullurl, "text": text}, ""
