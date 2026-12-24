
from fastapi import FastAPI

app = FastAPI(
    title="NovaCart Commerce API",
    description="Simulated E-commerce Business Backend for ResolveAI",
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "service": "NovaCart Commerce API",
        "version": "0.1.0",
        "status": "running",
    }
