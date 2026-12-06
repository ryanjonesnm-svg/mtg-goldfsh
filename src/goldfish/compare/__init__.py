"""Comparing two decks over the same shuffles.

    paired.py  align() lays both decks over the same slots; compare_results() pairs the games
    text.py    the comparison as plain text"""

from goldfish.compare.paired import align, compare_results
from goldfish.compare.text import render_compare_text

__all__ = ["align", "compare_results", "render_compare_text"]
