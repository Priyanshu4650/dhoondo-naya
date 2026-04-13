from fastapi import APIRouter
from app_job_apply_agent.shared.response import format_response
from app_job_apply_agent.controllers.job_get import get_search_controller

router = APIRouter()

@router.get("/health_check")
async def get_health_check() :
    return {
        "status": "It is up and running...."
    }

@router.get("/search")
async def get_search() :
    result = await get_search_controller()
    return format_response(result)