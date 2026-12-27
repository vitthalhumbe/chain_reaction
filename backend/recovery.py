import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from backend.auth import signed_in
from backend.businesses import Owner
from backend.database import runs
from schemas.recovery import Mode, Run

router = APIRouter(tags=["Recovery jobs"])


@router.post("/simulations/{simulation_id}/recovery-runs", status_code=202)
async def start(request: Request, owner: Owner, simulation_id: UUID, mode: Mode = "live") -> Run:
    if mode == "check" and request.app.state.settings.production:
        raise HTTPException(403, "Snapshot check is development only")
    return await request.app.state.jobs.submit(str(owner.workspace_id), str(simulation_id), mode)


@router.get("/recovery-runs/{run_id}")
def status(request: Request, owner: Owner, run_id: UUID) -> Run:
    return runs.read(request.app.state.database, str(owner.workspace_id), str(run_id))


@router.post("/recovery-runs/{run_id}/cancel")
async def cancel(request: Request, owner: Owner, run_id: UUID) -> Run:
    return await request.app.state.jobs.cancel(str(owner.workspace_id), str(run_id))


def frame(run_id, row):
    event = {
        "run_id": run_id, "sequence_number": row["sequence_number"], "timestamp": row["created_at"],
        "event_type": row["event_type"], "agent_name": row["agent_name"], "message": row["message"],
        "payload": json.loads(row["payload_json"]),
    }
    data = json.dumps(event, separators=(",", ":"))
    return f"id: {row['sequence_number']}\nevent: {row['event_type']}\ndata: {data}\n\n"


async def stream(request, workspace, run_id, cursor):
    jobs = request.app.state.jobs
    interval = jobs.settings.sse_heartbeat_seconds
    yield ": connected\n\n"
    while True:
        # Capture the notification before reading so a concurrent commit cannot be missed.
        changed = jobs.changed
        try:
            account = await asyncio.to_thread(signed_in, request)
            if str(account.workspace_id) != workspace:
                return
            run, batch = await asyncio.to_thread(runs.events, jobs.path, workspace, run_id, cursor)
        except HTTPException:
            return  # Session expired or history deleted after headers were sent.
        for row in batch:
            cursor = row["sequence_number"]
            yield frame(run_id, row)
        if cursor < run.last_sequence:
            continue
        if run.status not in runs.ACTIVE:
            return
        try:
            await asyncio.wait_for(changed.wait(), timeout=interval)
        except TimeoutError:
            yield ": heartbeat\n\n"


class EventStream(StreamingResponse):
    media_type = "text/event-stream"

    def __init__(self, content, counts, workspace):
        super().__init__(content, headers={"X-Accel-Buffering": "no"})
        self.counts = counts
        self.workspace = workspace

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.counts[self.workspace] -= 1
            if not self.counts[self.workspace]:
                del self.counts[self.workspace]


@router.get("/recovery-runs/{run_id}/events", status_code=200, response_class=EventStream, responses={204: {}})
async def subscribe(request: Request, owner: Owner, run_id: UUID,
                    last_event_id: int | None = Header(None, ge=0, le=2**63 - 1),
                    after: int = Query(0, ge=0, le=2**63 - 1)):
    workspace = str(owner.workspace_id)
    key = str(run_id)
    jobs = request.app.state.jobs
    cursor = last_event_id if last_event_id is not None else after
    run = await asyncio.to_thread(runs.read, jobs.path, workspace, key)
    if cursor > run.last_sequence:
        raise HTTPException(400, "Event cursor exceeds run history")
    if cursor == run.last_sequence and run.status not in runs.ACTIVE:
        return Response(status_code=204)
    counts = jobs.streams
    if counts.get(workspace, 0) >= 3 or sum(counts.values()) >= 32:
        raise HTTPException(429, "Stream limit reached", headers={"Retry-After": "5"})
    response = EventStream(stream(request, workspace, key, cursor), counts, workspace)
    counts[workspace] = counts.get(workspace, 0) + 1
    return response
