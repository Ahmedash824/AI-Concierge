"""Background re-index jobs (admin button, catalog saves, first boot) with a pollable status per tenant."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from ingestion.indexer import index_dir, read_manifest

log = logging.getLogger(__name__)


def start_reindex(state: Any, tenant_id: str, *, full: bool = False, reason: str = "manual") -> dict[str, Any]:
    """Start (or join) a re-index of one tenant on a worker thread. Must be called from the event loop."""
    jobs: dict[str, dict[str, Any]] = state.index_jobs
    current = jobs.get(tenant_id)
    if current and current["status"] == "running":
        return current
    job: dict[str, Any] = {
        "status": "running",
        "full": full,
        "reason": reason,
        "started_at": datetime.now(UTC).isoformat(),
    }
    jobs[tenant_id] = job

    async def run() -> None:
        try:
            report = await asyncio.to_thread(state.indexes.reindex, tenant_id, full=full)
            job.update(status="done", summary=report.summary(), errors=report.errors)
            log.info("%s re-index done: %s", reason, report.summary())
        except Exception as exc:
            log.exception("re-index of %s failed", tenant_id)
            job.update(status="error", summary=str(exc))
        job["finished_at"] = datetime.now(UTC).isoformat()

    task = asyncio.get_running_loop().create_task(run())
    state.background.add(task)
    task.add_done_callback(state.background.discard)
    return job


def needs_index(state: Any, tenant_id: str) -> bool:
    """True if a tenant has no index yet, or its files, the embedder or the chunking changed since it was built."""
    if not read_manifest(index_dir(state.settings.DATA_DIR, tenant_id)):
        return True
    try:
        return state.indexes.is_stale(tenant_id)
    except Exception as exc:  # e.g. an unreadable file: never block startup, let the job report it
        log.warning("could not check the index of %s: %s", tenant_id, exc)
        return True


def index_problem(state: Any, tenant_id: str) -> bool:
    """True if the last indexing run failed, or there is no index and none is being built."""
    job = state.index_jobs.get(tenant_id)
    if job and job["status"] != "done":
        return job["status"] == "error"
    return not read_manifest(index_dir(state.settings.DATA_DIR, tenant_id))


def auto_index(state: Any, tenant_ids: list[str]) -> list[str]:
    started = [tid for tid in tenant_ids if needs_index(state, tid)]
    for tid in started:
        start_reindex(state, tid, reason="startup")
    return started
