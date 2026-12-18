"""Step results shared by the bot and the ingest spool (5.16)."""
from dataclasses import dataclass, field


@dataclass
class Result:
    applied: int = 0
    unchanged: int = 0
    deferred: int = 0
    failed: int = 0
    messages: list[str] = field(default_factory=list)
    retry: list = field(default_factory=list)
    action: str = ""

    def observe(self, statuses, gained):
        """Count each unit once. A gap fill may also add tracks without a unit."""
        from .state import OPEN_STATUSES

        successes = 0
        for status in statuses:
            if status in ("auto", "asis", "review-apply"):
                successes += 1
            elif status in OPEN_STATUSES:
                self.deferred += 1
            elif status in ("duplicate", "ignored"):
                self.unchanged += 1
            else:
                self.failed += 1
        if gained is None or successes > gained:
            self.failed += max(1, successes - (gained or 0))
            self.messages.append("Nicht alle beets-Zugänge nachgewiesen")
        elif not statuses and not gained:
            self.unchanged += 1
        if gained:
            self.applied += min(successes or 1, gained)

    def counts(self):
        return {key: getattr(self, key)
                for key in ("applied", "unchanged", "deferred", "failed")}

    def fields(self, name, action="", *, steps=None):
        if self.failed:
            status = "partial" if self.applied else "error"
        elif self.deferred:
            status = "partial" if self.applied else "deferred"
        else:
            status = "done" if self.applied else "unchanged"
        action = action or self.action
        if not action:
            action = {"done": "Fertig", "unchanged": "Keine Änderung nötig",
                      "error": "Fehler prüfen und erneut versuchen",
                      "partial": "Offene Einträge im Monitor prüfen",
                      "deferred": "Im Monitor prüfen"}[status]
        head = (f"{name} · {self.applied} angewandt, {self.unchanged} unverändert, "
                f"{self.deferred} zurückgestellt, {self.failed} fehlgeschlagen · {action}")
        return dict(status=status, summary="\n".join([head, *self.messages])[:1500],
                    steps=steps or {name: self.counts()})


def require_success(step, rc):
    if rc:
        raise RuntimeError(f"{step} (RC {rc})")


def latest_id(lib):
    # The writer lock isolates one session. An indexed lookup avoids
    # materialising the entire library twice per unit.
    with lib.transaction() as tx:
        return tx.query("SELECT coalesce(max(id), 0) FROM items")[0][0]
