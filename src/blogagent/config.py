from pydantic import BaseModel, Field

WORDS_PER_PAGE = 450  # rough estimate including headings and spacing
PAGE_GOAL = (2.0, 3.0)


def word_count(text: str) -> int:
    return len(text.split())


def estimate_pages(words: int) -> float:
    return round(words / WORDS_PER_PAGE, 1)


class BlogConfig(BaseModel):
    words_per_section: int = Field(default=200, ge=80, le=400)
    num_sections: int = Field(default=5, ge=3, le=7)

    @property
    def target_words(self) -> int:
        return self.words_per_section * self.num_sections

    @property
    def estimated_pages(self) -> float:
        return estimate_pages(self.target_words)

    @property
    def word_range(self) -> tuple[int, int]:
        """Allowed words per section: target minus and plus 20%."""
        return int(self.words_per_section * 0.8), int(self.words_per_section * 1.2)

    @property
    def within_page_goal(self) -> bool:
        low, high = PAGE_GOAL
        return low <= self.estimated_pages <= high
