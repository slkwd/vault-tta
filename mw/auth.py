# /opt/vaulttec/mw/auth.py
from typing import Tuple
from .api import MWClient


def get_login_token(client: MWClient) -> Tuple[bool, str]:
    status, data = client.get({
        "action": "query",
        "meta": "tokens",
        "type": "login",
        "format": "json",
    })

    if status == 0:
        return False, data.get("_error", "Network error")

    token = data.get("query", {}).get("tokens", {}).get("logintoken")
    if not token:
        return False, f"Could not fetch login token (HTTP {status})"
    return True, token


def clientlogin(client: MWClient, username: str, password: str, return_url: str) -> Tuple[bool, str]:
    ok, token_or_err = get_login_token(client)
    if not ok:
        return False, token_or_err

    status, data = client.post({
        "action": "clientlogin",
        "username": username,
        "password": password,
        "logintoken": token_or_err,
        "loginreturnurl": return_url,
        "format": "json",
    })

    if status == 0:
        return False, data.get("_error", "Network error")

    cl = data.get("clientlogin", {})
    result = cl.get("status")  # PASS/FAIL/UI
    if result == "PASS":
        return True, "PASS"

    msg = cl.get("message") or ""
    code = cl.get("messagecode") or ""
    if code and msg:
        return False, f"{code}: {msg}"
    if code:
        return False, code
    if msg:
        return False, msg
    return False, f"Login failed (HTTP {status})"
