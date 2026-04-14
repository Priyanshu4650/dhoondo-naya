import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form
from app_job_apply_agent.shared.response import format_response
from app_job_apply_agent.controllers.job_get import run_agent_controller

router = APIRouter()


@router.get("/health_check")
async def get_health_check():
    return {"status": "It is up and running...."}


@router.post("/run")
async def run_agent(
    cv: UploadFile = File(...),
    role: str = Form(...),
    location: str = Form(...),
    requirement: str = Form(...),
    max_pages: int = Form(3),
):
    # Save uploaded CV to a temp file
    suffix = Path(cv.filename).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(cv.file, tmp)
        cv_path = tmp.name

    result = await run_agent_controller(
        cv_path=cv_path,
        role=role,
        location=location,
        requirement=requirement,
        max_pages=max_pages,
    )
    return format_response(result)
