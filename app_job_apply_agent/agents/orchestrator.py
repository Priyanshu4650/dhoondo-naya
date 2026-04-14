from typing import TypedDict, List, Dict, Annotated
import operator

from langgraph.graph import StateGraph, END

from app_job_apply_agent.utils.agent_tools import (
    read_resume,
    fetch_jobs,
    filter_jobs,
    apply_to_jobs,
)


# ── State ─────────────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    cv_path: str
    role: str
    location: str
    user_requirement: str
    max_pages: int

    cv_text: str
    raw_jobs: List[Dict]
    easy_apply_jobs: List[Dict]
    manual_jobs: List[Dict]
    applied_jobs: List[Dict]


# ── Nodes ─────────────────────────────────────────────────────────────────────

def node_read_cv(state: AgentState) -> AgentState:
    print("[1/4] Reading CV...")
    state["cv_text"] = read_resume(state["cv_path"])
    return state


async def node_fetch_jobs(state: AgentState) -> AgentState:
    print("[2/4] Fetching jobs from LinkedIn...")
    state["raw_jobs"] = await fetch_jobs(
        role=state["role"],
        location=state["location"],
        max_pages=state.get("max_pages", 3),
    )
    print(f"      Found {len(state['raw_jobs'])} jobs.")
    return state


def node_filter_jobs(state: AgentState) -> AgentState:
    print("[3/4] Filtering jobs with Ollama...")
    result = filter_jobs(
        cv_text=state["cv_text"],
        jobs=state["raw_jobs"],
        user_requirement=state["user_requirement"],
    )
    state["easy_apply_jobs"] = result["easy_apply"]
    state["manual_jobs"] = result["manual"]
    print(f"      Easy Apply matches: {len(state['easy_apply_jobs'])} | Manual: {len(state['manual_jobs'])}")
    return state


async def node_apply_jobs(state: AgentState) -> AgentState:
    print("[4/4] Applying to Easy Apply jobs...")
    state["applied_jobs"] = await apply_to_jobs(state["easy_apply_jobs"], state["cv_text"])
    return state


# ── Graph ─────────────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("read_cv", node_read_cv)
    graph.add_node("fetch_jobs", node_fetch_jobs)
    graph.add_node("filter_jobs", node_filter_jobs)
    graph.add_node("apply_jobs", node_apply_jobs)

    graph.set_entry_point("read_cv")
    graph.add_edge("read_cv", "fetch_jobs")
    graph.add_edge("fetch_jobs", "filter_jobs")
    graph.add_edge("filter_jobs", "apply_jobs")
    graph.add_edge("apply_jobs", END)

    return graph.compile()


orchestrator = build_graph()


# ── Entry point ───────────────────────────────────────────────────────────────

async def run_job_agent(
    cv_path: str,
    role: str,
    location: str,
    user_requirement: str,
    max_pages: int = 3,
) -> Dict:
    final_state = await orchestrator.ainvoke({
        "cv_path": cv_path,
        "role": role,
        "location": location,
        "user_requirement": user_requirement,
        "max_pages": max_pages,
        "cv_text": "",
        "raw_jobs": [],
        "easy_apply_jobs": [],
        "manual_jobs": [],
        "applied_jobs": [],
    })

    return {
        "applied": final_state["applied_jobs"],
        "manual_review": final_state["manual_jobs"],
    }
