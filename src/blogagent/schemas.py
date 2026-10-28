from typing import Literal

from pydantic import BaseModel, Field


class Section(BaseModel):
    title: str = Field(min_length=3)
    goal: str = Field(description="What this section must accomplish")
    search_queries: list[str] = Field(default_factory=list, max_length=2)


class Outline(BaseModel):
    title: str = Field(min_length=5)
    audience: str
    sections: list[Section] = Field(min_length=3, max_length=7)


class Source(BaseModel):
    url: str
    title: str = ""
    snippet: str = ""


class ResearchNotes(BaseModel):
    section_title: str
    key_points: list[str] = Field(min_length=1)
    sources: list[Source] = Field(default_factory=list)


class SectionDraft(BaseModel):
    section_title: str
    markdown: str = Field(min_length=50)


class Issue(BaseModel):
    section_title: str
    severity: Literal["minor", "major"]
    problem: str
    suggestion: str


class EditorFeedback(BaseModel):
    approved: bool
    issues: list[Issue] = Field(default_factory=list)
    summary: str = ""
