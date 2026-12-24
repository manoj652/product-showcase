"""Turn the demos into web pages. Each page is a single file that opens from disk, with no network."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from .checks import window
from .facts import PLACEHOLDER, Fact, find
from .recording import Recording, Take
from .runner import COLUMNS
from .spec import Demo, Product, Screen, Showcase, Step, WhatIf

TEMPLATES = Path(__file__).parent / "templates"
STRIP_CONTEXT = 2  # printed lines to show on each side of the front-page line


@dataclass(frozen=True)
class Printout:
    """One screen as printed lines: the part to look at, and what was cut above and below it."""

    command: list[Markup]  # kept in view when the lines under it are cut
    above: list[Markup]
    shown: list[Markup]
    below: list[Markup]


def build(
    showcase: Showcase,
    demos: dict[str, Demo],
    takes: dict[str, Recording],
    out: Path,
    checked: dict | None = None,
) -> list[Path]:
    """Write the front page and a page per demo. Expects demos that already passed the checks."""
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    shared = {
        "site": showcase.site,
        "checked": checked and {**checked, "day": _day(date.fromisoformat(checked["checked"]))},
        "css": Markup(_with_fonts((TEMPLATES / "style.css").read_text(encoding="utf-8"))),
        "js": Markup((TEMPLATES / "page.js").read_text(encoding="utf-8")),
    }
    views = [_view(i, demo, showcase.products[demo.product], takes[i]) for i, demo in demos.items()]
    pages = {"index.html": env.get_template("index.html.j2").render(views=views, **shared)}
    for view in views:
        pages[f"{view['id']}.html"] = env.get_template("demo.html.j2").render(view=view, **shared)

    out.mkdir(parents=True, exist_ok=True)
    for name, html in pages.items():
        (out / name).write_bytes(html.encode("utf-8"))
    return [out / name for name in pages]


def _view(demo_id: str, demo: Demo, product: Product, recording: Recording) -> dict:
    """Everything the templates need to show one demo."""
    facts, _ = find(demo, recording)
    screens = dict(demo.screens())
    printouts = {key: _printout(key, recording.screens[key], screens[key], facts) for key in screens}
    return {
        "id": demo_id,
        "demo": demo,
        "product": product,
        "commit": recording.commit,
        "recorded": _day(recording.recorded),
        "result": _tell(demo.result, facts, link=False),
        "strip": _strip(recording.screens[demo.strip.screen], demo.strip.line),
        "strip_title": _title(screens[demo.strip.screen]),
        "steps": [
            {
                "step": step,
                "say": _tell(step.say, facts),
                "printout": printouts[step.id],
                "what_if": [
                    {
                        "ask": what_if.ask,
                        "answer": _tell(what_if.answer, facts),
                        "printout": printouts[f"{step.id}/{number}"],
                    }
                    for number, what_if in enumerate(step.what_if, 1)
                ],
            }
            for step in demo.steps
        ],
        "commands": [
            _command(line)
            for line in (
                f"git clone {product.repo}",
                f"cd {product.name}",
                f"git checkout {recording.commit[:12]}",
                "pip install .",
                *(line for step in demo.steps for line in step.run),
            )
        ],
    }


def _title(screen: Step | WhatIf) -> str:
    return screen.ask if isinstance(screen, WhatIf) else screen.title


def _day(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _tell(text: str, facts: dict[str, Fact], *, link: bool = True) -> Markup:
    """A sentence with its facts filled in, each one linked to the line it was printed on."""
    html = Markup()
    for number, part in enumerate(PLACEHOLDER.split(text)):
        if number % 2 == 0:
            html += escape(part)
        elif link:
            html += Markup('<a class="fact" href="#fact-{}">{}</a>').format(part, facts[part].value)
        else:
            html += Markup("<b>{}</b>").format(facts[part].value)
    return html


def _printout(key: str, take: Take, screen: Screen, facts: dict[str, Fact]) -> Printout:
    lines = []
    for number, line in enumerate(take.lines):
        if take.typed(line):
            lines.append(_command(line))
        else:
            here = [fact for fact in facts.values() if (fact.screen, fact.line) == (key, number)]
            lines.append(_line(line, screen.mark, here))
    start, end = window(take.lines, screen.excerpt)
    if start < 2:
        return Printout([], [], lines[:end], lines[end:])
    return Printout(lines[:1], lines[1:start], lines[start:end], lines[end:])


def _strip(take: Take, text: str) -> list[Markup]:
    """The front-page line with a little of what was printed around it."""
    at = next(number for number, line in take.printed() if text in line)
    first, last = max(0, at - STRIP_CONTEXT), min(len(take.lines), at + STRIP_CONTEXT + 1)
    while not take.lines[first]:
        first += 1
    while not take.lines[last - 1]:
        last -= 1
    return [
        _command(line) if take.typed(line) else _line(line, [text] if number == at else [], [])
        for number, line in enumerate(take.lines[first:last], first)
    ]


def _command(line: str) -> Markup:
    """A typed line. When it wraps, an option stays in one piece so nobody copies part of it."""
    words = [
        Markup("<span>{}</span>").format(word) if word.startswith("--") else escape(word)
        for word in line.split(" ")
    ]
    return Markup('<span class="line command">{}\n</span>').format(Markup(" ").join(words))


def _line(line: str, marks: list[str], facts: list[Fact]) -> Markup:
    """A printed line with the marker over some of it. Facts get an anchor the story can link to."""
    spans = [found.span() for text in marks for found in re.finditer(re.escape(text), line)]
    spans += [(fact.start, fact.end) for fact in facts]
    anchors = {fact.start: fact for fact in facts}
    cuts = sorted({0, len(line), *(edge for span in spans for edge in span)})
    html = Markup()
    for start, end in zip(cuts, cuts[1:], strict=False):
        if start in anchors:
            html += Markup('<mark id="fact-{}">{}</mark>').format(anchors[start].name, line[start:end])
        elif any(first <= start and end <= last for first, last in spans):
            html += Markup("<mark>{}</mark>").format(line[start:end])
        else:
            html += escape(line[start:end])
    wide = " wide" if len(line) > COLUMNS else ""
    return Markup('<span class="line{}">{}\n</span>').format(wide, html)


def _with_fonts(css: str) -> str:
    """Put the font files inside the stylesheet, so a page is complete by itself."""

    def inline(found: re.Match) -> str:
        data = base64.b64encode((TEMPLATES / found[1]).read_bytes()).decode("ascii")
        return f"url(data:font/woff2;base64,{data})"

    return re.sub(r"url\((fonts/[\w.-]+)\)", inline, css)
