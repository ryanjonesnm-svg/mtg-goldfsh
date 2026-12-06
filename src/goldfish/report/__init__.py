"""Simulation reports. The report is one dict (also the JSON output); text and
HTML both render that dict.

    build.py       build_report(): the report as a dict
    kill_clock.py  the kill clock part: how soon every opponent is out, and how
    turns.py       turn percentiles shared by the parts
    static.py      deck statistics with no simulation
    text.py        the report as plain text
    html.py        the report as one self-contained HTML file"""

from goldfish.report.build import SCRYFALL_CREDIT, build_report
from goldfish.report.html import render_html
from goldfish.report.static import static_stats
from goldfish.report.text import render_text

__all__ = ["SCRYFALL_CREDIT", "build_report", "render_html", "render_text", "static_stats"]
