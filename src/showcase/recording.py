"""What a product printed, kept as readable JSON so a change shows up line by line in a pull request."""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from .spec import SpecError, Strict

# Rich, the library these products print with, draws lighter table borders into a pipe on Windows. That's the
# machine and not the product, so a recording made there still has to match a run on Linux.
BORDERS = str.maketrans("┏┓┗┛┳┻┡┩╇━┃", "┌┐└┘┬┴├┤┼─│")


class Take(Strict):
    run: list[str]
    exit: int
    lines: list[str]  # the terminal as the customer sees it, commands included

    def typed(self, line: str) -> bool:
        return line.startswith("$ ") and line[2:] in self.run

    def printed(self) -> Iterator[tuple[int, str]]:
        """What the product printed, with line numbers. Leaves out the commands."""
        return ((number, line) for number, line in enumerate(self.lines) if not self.typed(line))


class Recording(Strict):
    product: str
    commit: str
    recorded: date
    screens: dict[str, Take]


def path_for(root: Path, demo_id: str) -> Path:
    return root / "recordings" / f"{demo_id}.json"


def save(root: Path, demo_id: str, recording: Recording) -> Path:
    path = path_for(root, demo_id)
    path.parent.mkdir(exist_ok=True)
    text = json.dumps(recording.model_dump(mode="json"), indent=1, ensure_ascii=False)
    path.write_bytes((text + "\n").encode("utf-8"))
    return path


def load(root: Path, demo_id: str) -> Recording:
    path = path_for(root, demo_id)
    if not path.exists():
        raise SpecError(f"{demo_id} has no recording yet. Run: showcase record {demo_id}")
    try:
        return Recording.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError:
        raise SpecError(f"{path} can't be read. Delete it and run: showcase record {demo_id}") from None


def differences(old: Recording, new: Recording, volatile: list[str]) -> dict[str, list[str]]:
    """The screens that no longer match, each with a diff. Volatile text and border weight don't count."""
    changed = {}
    for key in dict.fromkeys([*old.screens, *new.screens]):
        before, after = (_comparable(r.screens.get(key), volatile) for r in (old, new))
        if before != after:
            changed[key] = list(difflib.unified_diff(before, after, "recorded", "now", lineterm="", n=2))
    return changed


def _comparable(take: Take | None, volatile: list[str]) -> list[str]:
    if take is None:
        return []
    lines = [line.translate(BORDERS) for line in take.lines]
    for pattern in volatile:
        lines = [re.sub(pattern, "<differs every run>", line) for line in lines]
    return [*lines, f"[exit {take.exit}]"]
