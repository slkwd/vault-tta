# /opt/vaulttec/mw/api.py
import json
import urllib.parse
import urllib.request
import http.cookiejar
from typing import Any, Dict, Optional, Tuple


class MWClient:
    """
    Minimal MediaWiki API client with cookie jar (stdlib only).
    """
    def __init__(self, api_url: str, user_agent: str = "TTA-Terminal/0.1"):
        self.api_url = api_url.rstrip("/")
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.user_agent = user_agent

    def _request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        timeout: int = 20,
    ) -> Tuple[int, Dict[str, Any]]:
        params = params or {}
        qs = urllib.parse.urlencode(params, doseq=True)
        url = self.api_url + ("?" + qs if qs else "")

        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }

        if method.upper() == "GET":
            req = urllib.request.Request(url, headers=headers, method="GET")
        else:
            form = data or {}
            body = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")

        try:
            with self.opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                status = getattr(resp, "status", 200)
                try:
                    return status, json.loads(raw)
                except json.JSONDecodeError:
                    return status, {"_raw": raw, "_error": "Invalid JSON from server"}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, {"_raw": raw, "_error": str(e)}
        except Exception as e:
            return 0, {"_error": str(e)}

    def get(self, params: Dict[str, Any], timeout: int = 20) -> Tuple[int, Dict[str, Any]]:
        return self._request("GET", params=params, timeout=timeout)

    def post(self, params: Dict[str, Any], timeout: int = 20) -> Tuple[int, Dict[str, Any]]:
        return self._request("POST", data=params, timeout=timeout)
