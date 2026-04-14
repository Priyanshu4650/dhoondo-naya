from app_job_apply_agent.agents.orchestrator import run_job_agent


async def run_agent_controller(cv_path: str, role: str, location: str, requirement: str, max_pages: int = 3):
    return await run_job_agent(
        cv_path=cv_path,
        role=role,
        location=location,
        user_requirement=requirement,
        max_pages=max_pages,
    )
