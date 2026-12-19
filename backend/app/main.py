from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    assistant,
    atc,
    auth,
    digest,
    health,
    me,
    medicines,
    pipeline,
    review,
    sources,
    stock,
    treatments,
)
from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MediGuide API",
        version="0.1.0",
        description="Medicine reference and treatment guidance. Information, not medical advice.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(health.router, prefix="/api/v1")
    for module in (
        auth,
        medicines,
        atc,
        treatments,
        review,
        sources,
        pipeline,
        digest,
        me,
        assistant,
        stock,
    ):
        app.include_router(module.router, prefix="/api/v1")
    return app


app = create_app()
