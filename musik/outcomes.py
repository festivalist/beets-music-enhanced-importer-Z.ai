"""Gemeinsame Abrechnung für direkte und nachgereichte Aktionen."""
from dataclasses import dataclass, field


@dataclass
class Result:
    applied: int = 0
    unchanged: int = 0
    deferred: int = 0
    failed: int = 0
    messages: list[str] = field(default_factory=list)
    retry: list[str | dict] = field(default_factory=list)  # transient subset of deferred

    def count_import(self, added, statuses):
        """Count additions by beets ID, outstanding work by source unit."""
        from .state import OPEN_STATUSES

        self.applied += added
        for status in statuses:
            if status in OPEN_STATUSES:
                self.deferred += 1
            elif status == "error":
                self.failed += 1
            elif status in ("duplicate", "ignored") or not added:
                self.unchanged += 1
        if not added and not statuses:
            self.unchanged += 1

    def finish(self, title, action="Status prüfen") -> tuple[str, str]:
        if self.failed:
            status = "partial" if self.applied else "error"
        elif self.deferred:
            status = "partial"
        elif self.applied:
            status = "done"
        else:
            status = "unverified"
        hint = "" if status == "done" else f" · {action}"
        head = (f"{title} · {self.applied} angewandt, {self.unchanged} unverändert, "
                f"{self.deferred} zurückgestellt, {self.failed} Fehler{hint}")
        return status, "\n".join([head, *self.messages])[:1500]


def check_rc(step, rc):
    if rc:
        raise RuntimeError(f"{step} fehlgeschlagen (RC {rc})")
