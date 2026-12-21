from unittest.mock import MagicMock

import pytest

from blogagent.agents.planner import plan
from blogagent.config import BlogConfig
from blogagent.schemas import Outline, Section


def _outline() -> Outline:
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(3)]
    return Outline(title="A Valid Title", audience="devs", sections=sections)


def test_plan_returns_outline_and_resets_revisions() -> None:
    llm = MagicMock()
    llm.complete_json.return_value = _outline()
    result = plan({"topic": "  LangGraph basics "}, llm)
    assert result["outline"].title == "A Valid Title"
    assert result["revision_count"] == 0


def test_plan_puts_topic_in_prompt_and_uses_outline_schema() -> None:
    llm = MagicMock()
    llm.complete_json.return_value = _outline()
    plan({"topic": "LangGraph basics"}, llm)
    args = llm.complete_json.call_args.args
    assert "LangGraph basics" in args[1]
    assert args[2] is Outline


def test_plan_rejects_empty_topic() -> None:
    llm = MagicMock()
    with pytest.raises(ValueError):
        plan({"topic": "   "}, llm)
    llm.complete_json.assert_not_called()


def test_plan_trims_extra_sections() -> None:
    llm = MagicMock()
    sections = [Section(title=f"Section {i}", goal="Explain") for i in range(6)]
    llm.complete_json.return_value = Outline(
        title="A Valid Title", audience="devs", sections=sections
    )
    result = plan({"topic": "x"}, llm, BlogConfig(num_sections=4))
    assert len(result["outline"].sections) == 4


def test_plan_prompt_states_section_count() -> None:
    llm = MagicMock()
    llm.complete_json.return_value = _outline()
    plan({"topic": "x"}, llm, BlogConfig(num_sections=4))
    assert "exactly 4 sections" in llm.complete_json.call_args.args[0]
