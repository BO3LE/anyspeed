"""Jobs: a performance is made in the background, one at a time.

One worker on purpose: it keeps the laptop responsive, stays inside ElevenLabs' documented limit of
two concurrent requests on the Free plan, and means two identical requests can never race each
other past the cache.
"""
from __future__ import annotations

import logging
import re
import threading
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from anyspeed_contracts import ContractError, Performance

from .errors import StudioError
from .pipeline import PerformanceRequest, Studio, load_performance, run_performance

log = logging.getLogger("studio.jobs")

JOB_ID = re.compile(r"^[0-9a-f]{32}$")
KEEP = 200                      # finished jobs remembered in memory; done ones can always be re-read from disk


@dataclass
class Job:
    id: str
    status: str = "queued"      # queued | running | done | failed
    stage: str | None = None
    performance: Performance | None = None
    error: dict | None = None

    @property
    def warnings(self) -> tuple[str, ...]:
        return self.performance.warnings if self.performance is not None else ()

    def to_dict(self) -> dict:
        out = {"id": self.id, "status": self.status, "stage": self.stage,
               "performance": self.performance.to_dict() if self.performance is not None else None, "error": self.error}
        if self.warnings:                                      # contract 1.1: left out when there is nothing to say
            out["warnings"] = list(self.warnings)
        return out


class JobManager:
    def __init__(self, studio: Studio, *, inline: bool = False):
        self._studio = studio
        self._inline = inline
        self._jobs: "OrderedDict[str, Job]" = OrderedDict()
        self._lock = threading.Lock()
        self._pool = None if inline else ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-job")

    def submit(self, request: PerformanceRequest) -> Job:
        job = Job(id=uuid.uuid4().hex)
        with self._lock:
            self._jobs[job.id] = job
            while len(self._jobs) > KEEP:
                oldest = next(iter(self._jobs))
                if self._jobs[oldest].status in ("queued", "running"):
                    break
                self._jobs.pop(oldest)
        if self._pool is None:
            self._run(job, request)
        else:
            self._pool.submit(self._run, job, request)
        return job

    def _run(self, job: Job, request: PerformanceRequest) -> None:
        job.status = "running"

        def progress(stage: str) -> None:
            job.stage = stage

        try:
            job.performance = run_performance(self._studio, request, job.id, progress)
            job.status, job.stage = "done", None
        except StudioError as exc:
            job.error, job.status = exc.to_dict(), "failed"
        except ContractError as exc:
            log.exception("job %s produced a value outside the contract", job.id)
            job.error, job.status = {"code": "internal_error", "message": f"A stage returned something the contract does not allow: {exc}"}, "failed"
        except Exception:                                      # noqa: BLE001 - a job must always end in a state
            log.exception("job %s failed", job.id)
            job.error, job.status = {"code": "internal_error", "message": "Something went wrong while making the performance."}, "failed"

    def get(self, job_id: str) -> Job | None:
        if not isinstance(job_id, str) or not JOB_ID.match(job_id):
            return None
        with self._lock:
            job = self._jobs.get(job_id)
        if job is not None:
            return job
        performance = load_performance(self._studio.settings, job_id)      # made before a restart
        if performance is not None:
            return Job(id=job_id, status="done", performance=performance)
        return None

    def shutdown(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
