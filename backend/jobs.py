"""Single-worker, FIFO execution. SQLite owns the queue and replay history."""
import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable

from fastapi import HTTPException

from backend.database import runs
from backend.simulations import decode
from backend.database.connection import connect
from backend.database.results import load_pair
from backend.evaluation import evaluate
from schemas.strategy import RecoveryResult
from schemas.recovery import Progress, RecoveryContext

logger = logging.getLogger("chainreaction")
Emitter = Callable[..., Awaitable[None]]
Runner = Callable[[RecoveryContext, Emitter], Awaitable[RecoveryResult]]


async def check_snapshot(context, emit):
    twin = context.simulation.business_snapshot
    await emit(event_type="snapshot_checked", message="Snapshot decoded. No AI or simulation executed.",
               payload={"version": twin.business.version, "products": len(twin.products),
                        "suppliers": len(twin.suppliers), "orders": len(twin.orders)})


def load_context(path, run_id, row):
    simulation = decode(row)
    with connect(path) as db:
        pair = load_pair(db, str(simulation.id))
    return RecoveryContext(run_id=run_id, simulation=simulation,
                           baseline=pair.baseline, disrupted=pair.disrupted)


class Jobs:
    def __init__(self, settings, runner: Runner | None):
        self.settings = settings
        self.path = settings.database_path
        self.runner = runner
        self.wake = asyncio.Event()
        self.changed = asyncio.Event()
        self.active = None
        self.task = None
        self.stopping = False
        self.streams = {}

    def notify(self):
        self.changed.set()
        self.changed = asyncio.Event()

    async def start(self):
        await asyncio.to_thread(runs.interrupt, self.path)
        self.worker = asyncio.create_task(self.work(), name="recovery-worker")

    async def stop(self):
        self.stopping = True
        self.wake.set()
        if self.task:
            self.task.cancel()
        await self.worker
        await asyncio.to_thread(runs.interrupt, self.path)
        self.notify()

    async def submit(self, workspace, simulation_id, mode):
        if self.stopping or self.worker.done():
            raise HTTPException(503, "Recovery worker unavailable")
        try:
            return await asyncio.to_thread(runs.enqueue, self.settings, workspace, simulation_id,
                                           mode, mode == "check" or self.runner is not None)
        finally:
            self.wake.set()

    async def cancel(self, workspace, run_id):
        result = await asyncio.to_thread(runs.cancel, self.path, workspace, run_id)
        if self.active == run_id and self.task:
            self.task.cancel()
        self.notify()
        return result

    async def execute(self, row):
        run_id = row.pop("run_id")
        mode = row.pop("execution_mode")
        # Cancellation may commit after claim() but before the task is installed.
        if not await asyncio.to_thread(runs.is_running, self.path, run_id):
            return
        context = await asyncio.to_thread(load_context, self.path, run_id, row)

        async def emit(**fields):
            event = Progress(**fields)
            saved = await asyncio.to_thread(runs.progress, self.path, run_id, event,
                                            self.settings.job_event_limit)
            if not saved:
                raise asyncio.CancelledError
            self.notify()

        report = None
        async with asyncio.timeout(self.settings.job_timeout_seconds) as deadline:
            if mode == "check":
                await check_snapshot(context, emit)
            else:
                output = await self.runner(context.model_copy(deep=True), emit)
                report = await asyncio.to_thread(evaluate, context, output)
        if deadline.expired():
            raise TimeoutError
        return report

    async def process(self, row):
        self.active = row["run_id"]
        self.notify()
        status, code, report = "completed", None, None
        try:
            self.task = asyncio.create_task(self.execute(row), name=f"recovery-{self.active}")
            report = await self.task
        except asyncio.CancelledError:
            status, code = "failed", "INTERRUPTED"
        except TimeoutError:
            status, code = "failed", "TIMEOUT"
        except runs.EventLimit:
            status, code = "failed", "EVENT_LIMIT"
        except Exception as exc:
            logger.error("run_id=%s exception=%s", self.active, type(exc).__name__)
            status, code = "failed", "RUN_FAILED"
        finally:
            self.task = None
        # A cancellation that already committed wins over any late completion.
        while True:
            try:
                await asyncio.to_thread(runs.finish, self.path, self.active, status, code, report)
                break
            except (sqlite3.IntegrityError, ValueError, OverflowError):
                # A conflicting strategy UUID or malformed report rolled back in full.
                logger.error("Invalid recovery output for run_id=%s", self.active)
                status, code, report = "failed", "RUN_FAILED", None
            except sqlite3.OperationalError:
                logger.error("Failed to persist terminal status for run_id=%s", self.active)
                if self.stopping:
                    break
                await asyncio.sleep(1)
        self.active = None
        self.notify()

    async def work(self):
        while not self.stopping:
            self.wake.clear()
            try:
                row = await asyncio.to_thread(runs.claim, self.path)
            except sqlite3.OperationalError:
                logger.error("Recovery queue temporarily unavailable")
                await asyncio.sleep(1)
                continue
            if self.stopping:
                break
            if row:
                await self.process(row)
            else:
                # Also pick up a committed enqueue if its HTTP request disconnected.
                try:
                    await asyncio.wait_for(self.wake.wait(), timeout=5)
                except TimeoutError:
                    pass
