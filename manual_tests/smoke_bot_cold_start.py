"""15.6: real PTB bootstrap retries, isolated tip store and fake transport."""

import asyncio
from contextlib import closing
from pathlib import Path
import sys
import tempfile
from unittest.mock import AsyncMock, patch

from telegram.error import TimedOut
from telegram.ext import Updater
from telegram.request import HTTPXRequest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from musik import bot, bot_http, tip_jobs, tips, upgrades


def smoke(root):
    day = "2026-01-01"
    enabled = root / "tips-enabled"
    enabled.write_text(day)
    store = root / "tips.db"
    store.touch()
    app = bot.Application.builder().token("123:test").post_init(bot._post_init).build()
    attempts, completed, sent = [], [], []

    def execute(job, app, loop):
        if job["kind"] == "tips":
            with closing(tip_jobs.connect()) as db, db:
                db.execute("INSERT INTO tip_days VALUES(?, 'summary', NULL)", (day,))
        completed.append(job["kind"])

    async def request(self, url, method, **kwargs):
        assert url.endswith("/getMe")
        attempts.append(url)
        if len(attempts) <= 2:
            raise TimedOut()
        if len(attempts) > 3:
            raise SystemExit("unexpected getMe")
        await app.bot_data["queue"].join()
        for _ in range(200):
            if len(completed) == 2:
                break
            await asyncio.sleep(.01)
        assert not sent and tip_jobs._pending() == (day, "summary", None)
        return 200, b'{"ok":true,"result":{"id":123,"is_bot":true,"first_name":"Test","username":"test_bot"}}'

    async def send(self, **kwargs):
        sent.append(kwargs["text"])
        return type("Message", (), {"message_id": 42})()

    async def polling(self, **kwargs):
        # Allow a second watch cycle after acknowledgement.
        for _ in range(200):
            if not tip_jobs._pending():
                break
            await asyncio.sleep(.01)
        asyncio.get_running_loop().call_later(.1, app.stop_running)

    def poll(start):
        if not queued:
            queued.append(start)
            return {"kind": "tips"}

    queued = []
    with (
        patch.object(tips, "REMOTE", store),
        patch.object(tip_jobs, "ENABLED", enabled),
        patch.object(tip_jobs, "_poll", poll),
        patch.object(tip_jobs, "asyncio", wraps=asyncio) as clock,
        patch.object(bot.jobs_mod, "recover_interrupted",
                     return_value=([], [{"kind": "ingest"}])) as recover,
        patch.object(upgrades, "reconcile_stale", return_value=[]) as reconcile,
        patch.object(bot_http, "start") as http,
        patch.object(bot, "musik_config", return_value={}),
        patch.object(bot, "_allowlist", return_value=[1]),
        patch.object(bot, "_cookie_watch", AsyncMock()),
        patch.object(bot, "_run_job", execute),
        patch.object(HTTPXRequest, "do_request", request),
        patch.object(type(app.bot), "send_message", send),
        patch.object(Updater, "start_polling", polling),
    ):
        clock.sleep.side_effect = lambda _: asyncio.sleep(.01)
        bot._serve(app)
        recover.assert_called_once()
        reconcile.assert_called_once()
        http.assert_called_once()
        assert len(attempts) == 3 and completed == ["ingest", "tips"]
        assert sent == ["summary"] and tip_jobs._pending() is None


with tempfile.TemporaryDirectory() as tmp:
    smoke(Path(tmp))
print("OK: offline work and deferred Telegram summary")
