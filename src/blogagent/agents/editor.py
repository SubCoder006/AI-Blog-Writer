from blogagent.llm import LLMClient
from blogagent.render import assemble_markdown
from blogagent.schemas import EditorFeedback
from blogagent.state import BlogState

SYSTEM = (
    "You are a strict but fair technical editor. Review the blog post for factual claims "
    "not supported by the notes, unclear writing, repetition, and sections that miss their "
    "goal. For each problem, set section_title to the EXACT section heading, severity to "
    "'minor' or 'major', and give a concrete suggestion. Approve (approved=true) only if "
    "there are no major issues."
)

MAX_CHARS = 12000  # keeps the review prompt inside the free-tier token limit


def edit(state: BlogState, llm: LLMClient) -> BlogState:
    outline = state.get("outline")
    drafts = state.get("drafts")
    if outline is None or not drafts:
        raise ValueError("outline and drafts missing: run the writer first")

    document = assemble_markdown(outline, drafts)[:MAX_CHARS]
    feedback = llm.complete_json(SYSTEM, f"Review this post:\n\n{document}", EditorFeedback)
    # Enforce the rule in code; don't rely on the model obeying the prompt
    if any(i.severity == "major" for i in feedback.issues):
        feedback.approved = False
    return {"feedback": feedback}
