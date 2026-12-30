"""Thread-safe background CPU job manager for on-demand Analyze / Evaluate / Scan tasks."""

from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    """Runs CPU-bound quantitative jobs in a bounded thread pool with live status polling."""

    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sa-web-job")
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def submit(
        self,
        job_type: str,
        fn: Callable[..., Any],
        *args: Any,
        label: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        job_id = str(uuid.uuid4())
        record: dict[str, Any] = {
            "job_id": job_id,
            "job_type": job_type,
            "label": label or job_type,
            "status": "queued",
            "created_at": _utc_now_iso(),
            "started_at": None,
            "finished_at": None,
            "progress_msg": "Queued for CPU execution",
            "result": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = record

        def _runner() -> None:
            os.environ["CUDA_VISIBLE_DEVICES"] = ""
            with self._lock:
                rec = self._jobs[job_id]
                rec["status"] = "running"
                rec["started_at"] = _utc_now_iso()
                rec["progress_msg"] = f"Running {label or job_type} on CPU…"
            try:
                res = fn(*args, **kwargs)
                with self._lock:
                    rec = self._jobs[job_id]
                    rec["status"] = "completed"
                    rec["finished_at"] = _utc_now_iso()
                    rec["progress_msg"] = "Completed"
                    rec["result"] = res
            except Exception as exc:
                with self._lock:
                    rec = self._jobs[job_id]
                    rec["status"] = "failed"
                    rec["finished_at"] = _utc_now_iso()
                    rec["progress_msg"] = f"Failed: {exc}"
                    rec["error"] = str(exc)

        self._executor.submit(_runner)
        return dict(record)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return dict(rec) if rec is not None else None

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._jobs.values())
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return [dict(x) for x in items[:limit]]


job_manager = JobManager(max_workers=2)
