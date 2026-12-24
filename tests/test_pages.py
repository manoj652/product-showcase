import re
from html.parser import HTMLParser

import pytest
from conftest import DEMO, SHOWCASE

from showcase import pages
from showcase.runner import perform
from showcase.spec import Demo, Showcase


class Page(HTMLParser):
    """Collects the ids, links, loaded files and printed text of a page."""

    def __init__(self, html: str) -> None:
        super().__init__()
        self.ids, self.links, self.loads, self.printed = [], [], [], [""]
        self._in_pre = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self._in_pre = self._in_pre or tag == "pre"
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.links.append(attrs["href"])
        else:
            self.loads += [attrs[name] for name in ("src", "href", "data") if name in attrs]

    def handle_endtag(self, tag):
        self._in_pre = self._in_pre and tag != "pre"

    def handle_data(self, data):
        if self._in_pre:
            self.printed[0] += data


def assert_sound(html: str) -> Page:
    """What has to hold for every page: links lead somewhere, and nothing is fetched."""
    page = Page(html)
    assert len(page.ids) == len(set(page.ids))
    assert {link[1:] for link in page.links if link.startswith("#")} <= set(page.ids)
    assert all(load.startswith("data:") for load in page.loads)
    assert all(url.startswith("data:") for url in re.findall(r"url\(([^)]+)\)", html))
    return page


@pytest.fixture
def site(teller, recorded, tmp_path):
    def build(demo=DEMO, **options):
        plan = Demo(**demo)
        takes = {"till": recorded if plan.steps == Demo(**DEMO).steps else perform(plan, teller)}
        written = pages.build(Showcase(**SHOWCASE), {"till": plan}, takes, tmp_path / "site", **options)
        assert [path.name for path in written] == ["index.html", "till.html"]
        return [path.read_text(encoding="utf-8") for path in written], takes["till"]

    return build


def test_pages_hold_together_without_a_network(site):
    (index, demo), _ = site()
    assert "till.html" in assert_sound(index).links
    assert_sound(demo)


def test_the_page_shows_exactly_what_was_printed(site):
    (_, demo), recording = site()
    printed = assert_sound(demo).printed[0]
    for take in recording.screens.values():
        assert "\n".join(take.lines) + "\n" in printed


def test_each_number_links_to_the_line_it_came_from(site):
    (_, demo), _ = site()
    assert '<a class="fact" href="#fact-left">70</a>' in demo
    assert 'balance <mark id="fact-left">70</mark> EUR' in demo
    assert '<a class="fact" href="#fact-rest">0</a>' in demo


def test_the_front_page_shows_the_question_and_the_answer(site):
    (index, _), _ = site()
    assert "What if there isn&#39;t enough?" in index
    assert "refused: <mark>not enough money</mark>" in index
    assert "The till ends the day at <b>70</b> euros." in index


def test_product_output_is_text_and_never_markup(site):
    step = {"id": "look", "title": "Look", "say": "Look.", "run": "teller tag", "mark": ["alert(1)"]}
    strip = {"screen": "look", "line": "quotes"}
    (_, demo), _ = site({**DEMO, "result": "It's safe.", "strip": strip, "steps": [step]})
    assert "<script>alert" not in demo
    assert "<script>alert(1)</script> & 'quotes'" in assert_sound(demo).printed[0]


def test_an_excerpt_keeps_the_command_and_folds_the_rest(site):
    steps = [
        {**DEMO["steps"][0]},
        {**DEMO["steps"][1], "excerpt": {"start": "$ teller balance", "end": "balance"}},
    ]
    (_, demo), recording = site({**DEMO, "steps": steps})
    assert "2 more lines above" in demo
    assert "\n".join(recording.screens["pay"].lines) in assert_sound(demo).printed[0]


def test_the_stand_in_is_never_hidden(site):
    (_, without), _ = site()
    (_, with_one), _ = site({**DEMO, "stand_in": True})
    assert "scripted stand-in" not in without
    assert "scripted stand-in" in with_one


def test_the_footer_says_when_the_demos_were_last_run_again(site):
    (index, _), _ = site()
    assert "run again" not in index
    (index, _), _ = site(checked={"checked": "2026-12-24", "run": "https://example.com/run/1"})
    assert "run again on 24 December 2026" in index
    assert "https://example.com/run/1" in Page(index).links
