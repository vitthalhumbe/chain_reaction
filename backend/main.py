import logging
from contextlib import asynccontextmanager
from threading import BoundedSemaphore

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from backend import auth, bom, businesses, demo, entities, inventory, recovery, execution, simulations
from backend.agents import run_recovery
from backend.jobs import Jobs, Runner
from backend.config import load_settings
from backend.database.connection import initialize
from backend.security import Limits, Security, http_error, invalid_request


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize(app.state.database)
    jobs = Jobs(app.state.settings, app.state.runner)
    app.state.jobs = jobs
    await jobs.start()
    try:
        yield
    finally:
        await jobs.stop()


def create_app(settings, *, runner: Runner | None = None):
    logger = logging.getLogger("chainreaction")
    logger.setLevel(settings.log_level)
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
    app = FastAPI(title="ChainReaction", lifespan=lifespan,
                  openapi_url=None if settings.production else "/openapi.json")
    app.state.settings = settings
    app.state.runner = runner
    app.state.simulation_slot = BoundedSemaphore(1)
    app.state.database = settings.database_path
    app.state.limits = Limits()
    app.add_middleware(Security)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, invalid_request)
    for module in (auth, businesses, demo, entities, bom, inventory, recovery, execution, simulations):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app(load_settings(), runner=run_recovery)
