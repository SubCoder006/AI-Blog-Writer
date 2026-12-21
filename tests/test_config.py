import pytest
from pydantic import ValidationError

from blogagent.config import BlogConfig, estimate_pages, word_count


def test_defaults_fit_page_goal() -> None:
    cfg = BlogConfig()
    assert cfg.target_words == 1000
    assert cfg.within_page_goal


def test_word_range_is_plus_minus_twenty_percent() -> None:
    assert BlogConfig(words_per_section=200).word_range == (160, 240)


def test_outside_page_goal() -> None:
    assert not BlogConfig(words_per_section=80, num_sections=3).within_page_goal
    assert not BlogConfig(words_per_section=400, num_sections=7).within_page_goal


@pytest.mark.parametrize(
    "kwargs",
    [
        {"words_per_section": 50},
        {"words_per_section": 500},
        {"num_sections": 2},
        {"num_sections": 8},
    ],
)
def test_rejects_out_of_range(kwargs: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        BlogConfig(**kwargs)


def test_helpers() -> None:
    assert word_count("one two  three\nfour") == 4
    assert estimate_pages(900) == 2.0
