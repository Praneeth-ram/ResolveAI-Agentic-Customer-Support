
from fastapi import FastAPI

app = FastAPI(
    title="ResolveAI Support API",
    description="Agentic Customer Support and Autonomous Ticket Resolution Platform",
    version="0.1.0",
)


@app.get("/")
def root():
    return {
        "service": "ResolveAI Support API",
        "version": "0.1.0",
        "status": "running",
    }
