"""Live ONES GraphQL transport over the already-logged-in Chrome tab (read-only).

Auth token is read from the page ``localStorage`` at call time and held only in
process memory; it is never printed, logged, or written to disk. The token source
is ``_ones_json_login_info.token`` (the bare ``ct`` key is a stale value and
returns 401 InvalidToken — verified live 2026-12-17).

Network I/O is isolated behind two injectable callables so the transport is unit
testable without a browser or network:
  * ``token_provider() -> tuple[str, str]``  returns (token, user_id)
  * ``poster(url, payload, token, user_id) -> dict`` performs the HTTP POST
"""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from typing import Callable, Optional

from .ones_replay import ENDPOINT_TEMPLATE

ONES_ORIGIN = "https://ones.bangcle.com"
TAB_MATCH = "ones.bangcle.com"
LOGIN_INFO_KEY = "_ones_json_login_info"


class BrowserTokenUnavailable(RuntimeError):
    """No logged-in ONES tab or token could be read (never downgraded to empty)."""


def _chrome_tab_js(js: str, *, timeout: int = 20) -> str:
    """Execute JS in the first ONES tab via osascript; ASCII-only JS."""
    script = (
        'tell application "Google Chrome" to execute '
        '(first tab of first window whose URL contains "%s") javascript "%s"'
        % (TAB_MATCH, js)
    )
    proc = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True, timeout=timeout,
    )
    if proc.returncode != 0:
        raise BrowserTokenUnavailable(
            f"osascript failed: {proc.stderr.strip()[:200] or 'no ONES tab'}")
    return proc.stdout.strip()


def chrome_token_provider() -> tuple[str, str]:
    """Read (token, user_id) from the live tab localStorage, memory-only."""
    user_id = _chrome_tab_js("localStorage.getItem('user_id')")
    raw = _chrome_tab_js(
        "localStorage.getItem('%s')" % LOGIN_INFO_KEY)
    if not raw:
        raise BrowserTokenUnavailable("login info absent from localStorage")
    try:
        info = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BrowserTokenUnavailable("login info is not JSON") from exc
    token = str(info.get("token") or "")
    if not token or not user_id:
        raise BrowserTokenUnavailable("token/user_id missing in localStorage")
    return token, user_id


def urllib_poster(url: str, payload: dict, token: str, user_id: str,
                  *, timeout: int = 30) -> dict:
    """POST the GraphQL envelope; surface HTTP/auth errors explicitly."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Ones-Auth-Token": token,
        "Ones-User-Id": user_id,
        "Referer": ONES_ORIGIN + "/",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        if exc.code == 401:
            raise BrowserTokenUnavailable(f"ONES 401 InvalidToken: {detail}") from exc
        raise ConnectionError(f"ONES HTTP {exc.code}: {detail}") from exc


class BrowserONESTransport:
    """Implements the ONESTransport protocol against the live logged-in tab."""

    def __init__(self, *,
                 token_provider: Optional[Callable[[], tuple[str, str]]] = None,
                 poster: Optional[Callable[..., dict]] = None,
                 endpoint_template: str = ENDPOINT_TEMPLATE,
                 http_timeout: int = 30) -> None:
        self._token_provider = token_provider or chrome_token_provider
        self._poster = poster or urllib_poster
        self._endpoint_template = endpoint_template
        self._http_timeout = http_timeout

    def post_graphql(self, query: str, team_uuid: str) -> dict:
        token, user_id = self._token_provider()  # fresh per call; never stored
        url = self._endpoint_template.format(team_uuid=team_uuid)
        return self._poster(url, {"query": query}, token, user_id,
                            timeout=self._http_timeout)
