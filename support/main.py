from contextlib import asynccontextmanager
from fastapi import FastAPI
from support.config import get_settings
from support.database import close_database
from support.routes.health import router as health_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    print(f"Starting {settings.app_name}")
    print(f"Environment: {settings.environment}")
    try:
        yield
    finally:
        close_database()
        print(f"Shutting down {settings.app_name}")

def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description=(
            "Agentic Customer Support and "
            "Autonomous Ticket Resolution Platform"
        ),
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.include_router(health_router)
    @app.get("/")
    def root():
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "status": "running",
        }
    return app

app = create_app()
