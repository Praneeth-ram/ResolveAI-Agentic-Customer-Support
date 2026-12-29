from contextlib import asynccontextmanager
from fastapi import FastAPI
from commerce.config import get_settings
from commerce.database import close_database
from commerce.routes.health import router as health_router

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
            "Simulated E-commerce Business Backend "
            "for ResolveAI"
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
