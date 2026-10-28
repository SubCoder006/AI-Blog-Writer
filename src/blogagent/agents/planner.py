from blogagent.llm import LLMClient
from blogagent.schemas import Outline
from blogagent.state import BlogState

SYSTEM = (
    "You are a senior technical editor planning a blog post. "
    "Create an outline with 3 to 7 sections. Each section needs a title, a one-sentence goal, "
    "and at most 2 short web search queries that would find facts for that section."
)


def plan(state: BlogState, llm: LLMClient) -> BlogState:
    """Turn the topic into a validated Outline."""
    topic = state.get("topic", "").strip()
    if not topic:
        raise ValueError("topic must not be empty")
    outline = llm.complete_json(SYSTEM, f"Blog topic: {topic}", Outline)
    return {"outline": outline, "revision_count": 0}
