"""Every public page closes its tags in order.

A browser repairs a mismatched closing tag silently by closing its parents early. On
5 December an `<aside>` closed with `</div>` pushed the home page's Ask panel into the
right column and the intelligence rail into the narrow left column under the sticky
navigation, so Catch up scrolled into overlapping text beside an empty column.
"""

from html.parser import HTMLParser
from pathlib import Path

import pytest

PUBLIC = Path(__file__).resolve().parents[1] / "public"
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
    "path",
    "circle",
    "rect",
    "line",
    "polyline",
    "polygon",
    "ellipse",
    "stop",
    "use",
}
# HTML lets these close implicitly.
OPTIONAL_END = {"p", "li", "option", "dt", "dd", "tr", "td", "th"}


class Nesting(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[tuple[str, int, str]] = []
        self.problems: list[str] = []
        self.parent_of: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class") or ""
        if classes:
            self.parent_of.setdefault(classes, self.stack[-1][2] if self.stack else "")
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0], classes))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                skipped = [
                    item[:2]
                    for item in self.stack[index + 1 :]
                    if item[0] not in OPTIONAL_END
                ]
                if skipped:
                    self.problems.append(
                        f"line {self.getpos()[0]}: </{tag}> closes unclosed {skipped}"
                    )
                del self.stack[index:]
                return
        self.problems.append(f"line {self.getpos()[0]}: stray </{tag}>")


@pytest.mark.parametrize(
    "page",
    sorted(PUBLIC.rglob("*.html")),
    ids=lambda path: str(path.relative_to(PUBLIC)),
)
def test_page_closes_its_tags_in_order(page):
    parser = Nesting()
    parser.feed(page.read_text(encoding="utf-8"))
    unclosed = [item[:2] for item in parser.stack if item[0] not in OPTIONAL_END]
    assert not parser.problems and not unclosed, parser.problems + [
        f"unclosed {unclosed}"
    ]


def test_home_ask_panel_and_rail_sit_in_their_columns():
    parser = Nesting()
    parser.feed((PUBLIC / "index.html").read_text(encoding="utf-8"))
    assert parser.parent_of["ask-panel ask-panel-below"] == "workspace-content"
    assert parser.parent_of["intelligence-rail"] == "wrap workspace-shell"
