"""Numbers in a demo's story come from its recording. This is the link between the two."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .recording import Recording
from .spec import Demo

PLACEHOLDER = re.compile(r"\{(\w+)\}")
TYPED_NUMBER = re.compile(
    r"\d+(?:[.,]\d+)*|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|twenty|thirty|forty|fifty"
    r"|sixty|seventy|eighty|ninety|hundred|thousand|million|half)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Fact:
    """A value the story uses, and exactly where the product printed it."""

    name: str
    value: str
    screen: str
    line: int
    start: int
    end: int


def find(demo: Demo, recording: Recording) -> tuple[dict[str, Fact], list[str]]:
    """Look up every fact in what the product printed. Returns them, and a problem for each one missing."""
    facts: dict[str, Fact] = {}
    problems = []
    for key, screen in demo.screens():
        printed = list(recording.screens[key].printed()) if key in recording.screens else []
        for name, pattern in screen.facts.items():
            hits = ((number, re.search(pattern, line)) for number, line in printed)
            number, found = next(((n, hit) for n, hit in hits if hit and hit[1]), (0, None))
            if name in facts:
                problems.append(f"{key}: the fact {name!r} is defined twice")
            elif not found:
                problems.append(f"{key}: nothing printed matches the fact {name!r} ({pattern})")
            else:
                facts[name] = Fact(name, found[1], key, number, *found.span(1))
    return facts, problems


def typed_number(text: str) -> str | None:
    """The first number someone typed by hand, as digits or as a word."""
    found = TYPED_NUMBER.search(PLACEHOLDER.sub("", text))
    return found[0] if found else None


def story(demo: Demo) -> Iterator[tuple[str, str, bool]]:
    """Every sentence about the customer or the run: where it is, the text, and whether it may use facts."""
    yield "title", demo.title, False
    yield "problem", demo.problem, False
    yield "result", demo.result, True
    for text in demo.must_have:
        yield "must_have", text, False
    for step in demo.steps:
        yield step.id, step.title, False
        yield step.id, step.say, True
        for number, what_if in enumerate(step.what_if, 1):
            yield f"{step.id}/{number}", what_if.ask, False
            yield f"{step.id}/{number}", what_if.answer, True
