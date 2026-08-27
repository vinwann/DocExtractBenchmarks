"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import router
from app.jobs import job_manager


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Release the worker pool during server shutdown."""
    yield
    job_manager.shutdown()


def create_app() -> FastAPI:
    """Build the HTTP application."""
    application = FastAPI(
        title="Document Extraction API", version="0.1.0", description="Extract text and bounding boxes from PDF and XLSX files.", lifespan=lifespan
    )
    application.include_router(router)
    return application


app = create_app()
