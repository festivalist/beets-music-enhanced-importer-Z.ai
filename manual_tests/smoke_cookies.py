# -*- coding: utf-8 -*-
"""Smoke test for the YouTube cookie freshness check (Story 1.2 tooling).

Run:  python manual_tests/smoke_cookies.py
The Netscape cookie file unlocks 256 kbps downloads — until YouTube's
server-side session expires, at which point downloads quietly fall back
to 128 kbps while the file keeps looking fine. The check GETs
youtube.com/account with the jar: 200 = fresh, redirect to
accounts.google.com = stale. Cases: header parsing (youtube-only),
classification, injected-opener checks (fresh/stale/unknown), missing
file, unconfigured, and the cached status surface.
"""

import asyncio
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
import io
import json
import os
import sys
import tempfile
from types import SimpleNamespace
import urllib.request
from urllib.response import addinfourl
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from musik import cookies as C  # noqa: E402

NETSCAPE = (
    "# Netscape HTTP Cookie File\n"
    ".google.com\tTRUE\t/\tTRUE\t1900000000\tNID\tnope\n"
    ".youtube.com\tTRUE\t/\tTRUE\t1900000000\tSID\t1.abc\n"
    ".youtube.com\tTRUE\t/\tTRUE\t1900000000\tSAPISID\tdef/ghi\n"
    ".youtube.com\tTRUE\t/\tTRUE\t0\tVISITOR_INFO1_LIVE\txyz\n"
)


def write_cookie(tmp: str, content: str) -> str:
    p = os.path.join(tmp, "cookies.txt")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(content)
    return p


def case1_parse():
    tmp = tempfile.mkdtemp(prefix="smoke-ck-")
    p = write_cookie(tmp, NETSCAPE)
    names, header = C.parse(p)
    assert names == ["SID", "SAPISID", "VISITOR_INFO1_LIVE"], names
    assert "SID=1.abc" in header and "SAPISID=def/ghi" in header
    assert "NID" not in header, "google.com cookie must be excluded"
    print("1) parse: youtube-only names + header OK")


def case2_classify():
    assert C.classify(200, None) == "fresh"
    assert C.classify(303, "https://accounts.google.com/ServiceLogin?x") == "stale"
    assert C.classify(302, "https://www.youtube.com/account") == "unknown"
    assert C.classify(404, None) == "unknown"
    print("2) classify: 200 fresh, google-redirect stale, rest unknown OK")


def case3_check_opener():
    tmp = tempfile.mkdtemp(prefix="smoke-ck-")
    p = write_cookie(tmp, NETSCAPE)
    C._last.clear()

    def fresh_fetch(url, headers):
        assert "SID=1.abc" in headers["Cookie"]
        return 200, None
    r = C.check(p, fetcher=fresh_fetch)
    assert r["state"] == "fresh" and r["logged_in"] is True, r

    def stale_fetch(url, headers):
        return 302, "https://accounts.google.com/ServiceLogin"
    r = C.check(p, fetcher=stale_fetch)
    assert r["state"] == "stale" and r["logged_in"] is False, r
    assert C.status()["state"] == "stale", "status serves the cache"

    def dead_fetch(url, headers):
        raise OSError("network down")
    r = C.check(p, fetcher=dead_fetch)
    assert r["state"] == "unknown", r
    print("3) check: fresh/stale/unknown via injected opener OK")


def case4_missing_and_off():
    C._last.clear()
    r = C.check(os.path.join(tempfile.mkdtemp(prefix="smoke-ck-"), "nope.txt"))
    assert r["state"] == "missing", r
    r = C.check(None)
    assert r["state"] == "off", r
    assert C.status()["state"] in ("missing", "off")
    print("4) missing file / unconfigured: honest states OK")


LOGIN = "https://accounts.google.com/ServiceLogin"


def case5_transport():
    # Keep the real opener, HTTPErrorProcessor and _NoRedirect in the path.
    cases = [
        (302, LOGIN, "stale"),
        (303, "//ACCOUNTS.GOOGLE.COM/ServiceLogin", "stale"),
        (307, LOGIN, "stale"),
        (308, LOGIN, "stale"),
        (302, "https://accounts.google.com.example.org/", "unknown"),
        (302, "https://example.org/?next=accounts.google.com", "unknown"),
        (302, "https://accounts.google.com:invalid/", "unknown"),
        (302, "https://accounts.google.com@example.org/", "unknown"),
        (302, "/consent", "unknown"),
        (302, None, "unknown"),
        (200, None, "fresh"),
        (429, LOGIN, "unknown"),
        (None, None, "unknown"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        path = write_cookie(tmp, NETSCAPE)
        for code, location, expected in cases:
            calls = []
            body = io.BytesIO()

            def transport(handler, request):
                calls.append(request.full_url)
                if len(calls) > 1:
                    raise AssertionError("redirect followed")
                if code is None:
                    # Even a transport exception echoing the header must be safe.
                    raise TimeoutError(request.get_header("Cookie"))
                headers = Message()
                if location:
                    headers["Location"] = location
                response = addinfourl(body, headers, request.full_url, code)
                response.msg = "synthetic"
                return response

            log = io.StringIO()
            with patch.object(urllib.request.HTTPSHandler, "https_open", transport), \
                    patch.object(urllib.request.HTTPHandler, "http_open", transport), \
                    redirect_stdout(log), redirect_stderr(log):
                result = C.check(path)
            assert calls == [C._YT_ACCOUNT_URL], calls
            assert result["state"] == expected, (code, expected, result["state"])
            assert C.status() == result
            if code is not None:
                assert body.closed, code
            visible = log.getvalue() + json.dumps(result)
            assert all(value not in visible for value in ("1.abc", "def/ghi", "xyz"))
    print("5) real urllib redirect and error handling OK")


async def case6_watch():
    from musik import bot

    # No alert at startup. Unknown measurements neither trigger nor rearm.
    states = ["stale", "unknown", "stale", "fresh", "unknown", "stale",
              "stale", "unknown", "stale", "fresh", "stale"]
    send = AsyncMock()
    app = SimpleNamespace(bot=SimpleNamespace(send_message=send))
    counts = []

    async def tick(seconds):
        counts.append(send.await_count)
        if len(counts) == len(states):
            raise asyncio.CancelledError

    with patch.object(bot.fetch, "fetch_config", return_value={}), \
            patch.object(bot.fetch, "cookie_path", return_value="fixture"), \
            patch.object(bot, "_allowlist", return_value=[42, 42]), \
            patch.object(C, "check", side_effect=[{"state": s} for s in states]), \
            patch.object(bot.asyncio, "sleep", tick):
        try:
            await bot._cookie_watch(app)
        except asyncio.CancelledError:
            pass
    assert counts == [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2], counts
    assert all(call.kwargs["chat_id"] == 42 for call in send.await_args_list)
    print("6) one notification per confirmed fresh to stale transition OK")


if __name__ == "__main__":
    case1_parse()
    case2_classify()
    case3_check_opener()
    case4_missing_and_off()
    case5_transport()
    asyncio.run(case6_watch())
    print("smoke_cookies: alle Assertionen grün")
