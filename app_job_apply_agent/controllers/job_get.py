"""
TODO:
1. Read resume by AI and get him the context.
2. Make a LinkedIn Connector to search jobs from linkedin
3. Jobs came, now filter jobs based on my resume.
4. If EASY APPLY -> then apply
5. Launch an AI Agent, that can go and apply.
"""
from app_job_apply_agent.controllers.linked_in_job_fetcher import fetch_linkedin_jobs


async def get_search_controller() :
    result = await fetch_linkedin_jobs("Gurgaon", "Software Engineer", "Entry")
    return result