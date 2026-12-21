from collections.abc import Callable
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from blogagent.agents.editor import edit
from blogagent.agents.planner import plan
from blogagent.agents.researcher import research
from blogagent.agents.writer import write
from blogagent.config import BlogConfig
from blogagent.llm import LLMClient
from blogagent.research.cache import ResearchCache
from blogagent.research.search import Searcher
from blogagent.state import BlogState

MAX_REVISIONS = 2


def route_after_edit(state: BlogState) -> Literal["write", "end"]:
    """Loop back to the Writer only if the Editor objected AND we have revisions left."""
    feedback = state.get("feedback")
    if feedback is None or feedback.approved:
        return "end"
    if state.get("revision_count", 0) >= MAX_REVISIONS:
        return "end"
    return "write"


def build_graph(
    llm: LLMClient,
    searcher: Searcher,
    cache: ResearchCache,
    config: BlogConfig | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> Any:
    """Wire the agents into a compiled LangGraph. Dependencies are injected here."""
    cfg = config or BlogConfig()

    def notify(stage: str) -> None:
        if on_stage is not None:
            on_stage(stage)

    def plan_node(state: BlogState) -> BlogState:
        notify("plan")
        return plan(state, llm, cfg)

    def research_node(state: BlogState) -> BlogState:
        notify("research")
        return research(state, llm, searcher, cache)

    def write_node(state: BlogState) -> BlogState:
        notify("write")
        return write(state, llm, cfg)

    def edit_node(state: BlogState) -> BlogState:
        notify("edit")
        return edit(state, llm)

    graph = StateGraph(BlogState)
    graph.add_node("plan", plan_node)
    graph.add_node("research", research_node)
    graph.add_node("write", write_node)
    graph.add_node("edit", edit_node)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "research")
    graph.add_edge("research", "write")
    graph.add_edge("write", "edit")
    graph.add_conditional_edges("edit", route_after_edit, {"write": "write", "end": END})
    return graph.compile()


def run_pipeline(compiled: Any, topic: str) -> BlogState:
    # Hard safety net on top of the router: LangGraph stops after 15 steps no matter what.
    # The normal worst case is 8 steps (plan, research, then 3 write/edit pairs).
    result: BlogState = compiled.invoke({"topic": topic}, config={"recursion_limit": 15})
    return result
