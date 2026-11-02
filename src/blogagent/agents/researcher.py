from blogagent.llm import LLMClient
from blogagent.research.cache import ResearchCache
from blogagent.research.extract import extract_text
from blogagent.research.search import Searcher
from blogagent.schemas import ResearchNotes, Section, Source
from blogagent.state import BlogState

SYSTEM = (
    "You are a research assistant. From the source excerpts, extract 3 to 6 concrete, "
    "factual key points useful for the given blog section. Use only the excerpts. "
    "Do not invent facts. Keep each point under 40 words. "
    "Set section_title exactly as given, and copy the source urls you used."
)

MAX_PAGES_PER_SECTION = 2  # caps tokens sent to the LLM


def _gather_sources(
    section: Section, searcher: Searcher, cache: ResearchCache
) -> tuple[list[Source], list[str]]:
    """Run the section's queries; return sources and their (cached) page text."""
    sources: list[Source] = []
    seen: set[str] = set()
    for query in section.search_queries:
        for src in searcher.search(query):
            if src.url not in seen:
                seen.add(src.url)
                sources.append(src)

    texts: list[str] = []
    for src in sources[:MAX_PAGES_PER_SECTION]:
        text = cache.get_page(src.url)
        if text is None:
            text = extract_text(src.url)
            if text:
                cache.put_page(src.url, text)
        # fall back to the search snippet if the page could not be extracted
        texts.append(text or src.snippet)
    return sources, [t for t in texts if t]


def research_section(
    section: Section, llm: LLMClient, searcher: Searcher, cache: ResearchCache
) -> ResearchNotes:
    sources, texts = _gather_sources(section, searcher, cache)
    if not texts:
        # No web data at all: degrade gracefully instead of crashing
        return ResearchNotes(
            section_title=section.title,
            key_points=[f"No research found. Write from general knowledge: {section.goal}"],
        )
    excerpts = "\n\n---\n\n".join(texts)
    user = f"Section: {section.title}\nGoal: {section.goal}\n\nExcerpts:\n{excerpts}"
    notes = llm.complete_json(SYSTEM, user, ResearchNotes)
    notes.section_title = section.title  # never trust the model to echo this exactly
    if not notes.sources:
        notes.sources = sources[:MAX_PAGES_PER_SECTION]
    return notes


def research(
    state: BlogState, llm: LLMClient, searcher: Searcher, cache: ResearchCache
) -> BlogState:
    """Research every section of the outline, one section at a time."""
    outline = state.get("outline")
    if outline is None:
        raise ValueError("outline missing: run the planner first")
    notes = {s.title: research_section(s, llm, searcher, cache) for s in outline.sections}
    return {"notes": notes}
