"""The rules a demo has to pass before anyone sees it. Fast: reads files and runs nothing."""

from __future__ import annotations

import re

from .commands import CommandError, parse
from .facts import PLACEHOLDER, find, story, typed_number
from .recording import Recording
from .spec import Demo, Excerpt, Product

MACHINE_PATH = re.compile(r"[A-Za-z]:[\\/]Users[\\/]|/home/\w|/Users/\w")


def check(demo: Demo, product: Product, recording: Recording) -> list[str]:
    """Everything wrong with a demo, in plain words. An empty list means it's fit to show."""
    problems = []

    if recording.commit != product.commit:
        problems.append(
            f"recorded from {recording.commit[:12]}, but {product.name} is pinned at {product.commit[:12]}"
        )

    planned = dict(demo.screens())
    for key in recording.screens.keys() - planned.keys():
        problems.append(f"{key}: recorded, but no longer in the demo")
    for key, screen in planned.items():
        for line in screen.run:
            try:
                parse(line, demo.product)
            except CommandError as error:
                problems.append(f"{key}: {error}")
        take = recording.screens.get(key)
        if take is None or take.run != screen.run:
            problems.append(f"{key}: the commands changed since the recording")
            continue
        if take.exit != screen.exit:
            problems.append(f"{key}: exit code {take.exit}, but the demo expects {screen.exit}")
        for text in screen.mark:
            if not any(text in line for _, line in take.printed()):
                problems.append(f"{key}: nothing printed says {text!r}")
        if screen.excerpt and window(take.lines, screen.excerpt) is None:
            problems.append(f"{key}: the excerpt's start or end isn't in the printout")
        if any(MACHINE_PATH.search(line) for line in take.lines):
            problems.append(f"{key}: the printout names a folder on the machine that recorded it")

    facts, missing = find(demo, recording)
    problems += missing
    for fact in facts.values():
        excerpt = planned[fact.screen].excerpt
        shown = window(recording.screens[fact.screen].lines, excerpt)
        if shown and fact.line not in range(*shown):
            problems.append(f"{fact.screen}: the fact {fact.name!r} is outside the excerpt")
    for where, text, may_use_facts in story(demo):
        if number := typed_number(text):
            problems.append(f"{where}: {number!r} is typed by hand. Take it from the recording with a fact")
        for name in PLACEHOLDER.findall(text):
            if not may_use_facts:
                problems.append(f"{where}: {{{name}}} only works in result, say and answer")
            elif name not in facts:
                problems.append(f"{where}: there's no fact called {name!r}")

    strip = recording.screens.get(demo.strip.screen)
    if strip is None or not any(demo.strip.line in line for _, line in strip.printed()):
        problems.append(f"strip: {demo.strip.screen} doesn't print {demo.strip.line!r}")
    return problems


def window(lines: list[str], excerpt: Excerpt | None) -> tuple[int, int] | None:
    """First line to show and the one after the last. None when the excerpt's text isn't there."""
    if excerpt is None:
        return 0, len(lines)
    first = next((n for n, line in enumerate(lines) if excerpt.start in line), None)
    if first is None:
        return None
    last = next((n for n in range(first, len(lines)) if excerpt.end in lines[n]), None)
    return None if last is None else (first, last + 1)
