
from fastapi import FastAPI

app = FastAPI(
    title="AI Code Review Agent",
    description="An AI-powered GitHub Pull Request reviewer",
    version="0.1.0"
)


@app.get("/")
def home():
    return {
        "message": "AI Code Review Agent is running!",
        "status": "healthy"
    }
