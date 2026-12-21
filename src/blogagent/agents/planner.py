from blogagent.config import BlogConfig
from blogagent.llm import LLMClient
from blogagent.schemas import Outline
from blogagent.state import BlogState


def build_system(config: BlogConfig) -> str:
    return (
        "You are a senior technical editor planning a blog post. "
        f"Create an outline with exactly {config.num_sections} sections. "
        "Each section needs a title, a one-sentence goal, "
        "and at most 2 short web search queries that would find facts for that section. "
        f"The whole post is about {config.target_words} words, so keep sections focused."
    )


def plan(state: BlogState, llm: LLMClient, config: BlogConfig | None = None) -> BlogState:
    """Turn the topic into a validated Outline with the requested number of sections."""
    cfg = config or BlogConfig()
    topic = state.get("topic", "").strip()
    if not topic:
        raise ValueError("topic must not be empty")
    outline = llm.complete_json(build_system(cfg), f"Blog topic: {topic}", Outline)
    # Enforce in code: models often ignore "exactly N"
    if len(outline.sections) > cfg.num_sections:
        outline = outline.model_copy(update={"sections": outline.sections[: cfg.num_sections]})
    return {"outline": outline, "revision_count": 0}
