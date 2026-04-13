from fastapi import FastAPI
from app_job_apply_agent.routes.job_get import router as JobGetRouter

app = FastAPI()

@app.get("/healtz")
async def health_check() :
    return {
        "status": "It is up and running...."
    }

app.include_router(JobGetRouter, prefix="/job_searcher", tags=['Job Searcher'])