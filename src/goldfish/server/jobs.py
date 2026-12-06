"""Long work (checks, comparisons, refreshes) as jobs the page polls."""

from __future__ import annotations

import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from fastapi import HTTPException

from goldfish.deck.importers.http import ImportFailed

MAX_JOBS_KEPT = 30


@dataclass
class Job:
    id: str
    kind: str
    state: str = "queued"  # queued, running, done, error
    phase: str = ""
    done: int = 0
    total: int = 0
    result: dict | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)

    def progress(self, phase: str, done: int, total: int) -> None:
        self.phase, self.done, self.total = phase, done, total

    def public(self) -> dict:
        out = {"id": self.id, "kind": self.kind, "state": self.state, "phase": self.phase, "done": self.done, "total": self.total}
        if self.state == "done":
            out["result"] = self.result
        if self.state == "error":
            out["error"] = self.error
        return out


class Jobs:
    def __init__(self):
        self.jobs: dict[str, Job] = {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="goldfish-job")
        self.lock = threading.Lock()

    def submit(self, kind: str, fn) -> Job:
        job = Job(uuid.uuid4().hex[:12], kind)
        with self.lock:
            self.jobs[job.id] = job
            for old in sorted(self.jobs.values(), key=lambda j: j.created)[:-MAX_JOBS_KEPT]:
                self.jobs.pop(old.id, None)

        def run():
            job.state = "running"
            try:
                job.result = fn(job)
                job.state = "done"
            except (ValueError, ImportFailed) as exc:
                job.error, job.state = str(exc), "error"
            except Exception as exc:  # noqa: BLE001 - shown to the user rather than lost
                traceback.print_exc()
                job.error, job.state = f"unexpected error: {type(exc).__name__}: {exc}", "error"

        self.pool.submit(run)
        return job

    def get(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "no such job (the server may have restarted)")
        return job
