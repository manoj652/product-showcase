"""The few commands a demo may run. Each works as written in a Linux shell, so a customer can repeat it.

ledgerops approve PR-00002 --approver alice      the product's own command
LEDGEROPS_CHECKERS=alice ledgerops approve ...   the same, with a setting in front
echo '{"id": 1}' | mab mcp --client router       the same, with input piped in
cat reports/summary.md                           show a file the product wrote
sed -i 's/READY/DONE/' reports/summary.md        play someone who edits a file behind your back
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

_SHELL = re.compile(r"[();<>|&]+")
_SETTING = re.compile(r"([A-Z][A-Z0-9_]*)=(.*)")
# Letters, digits, spaces and a little punctuation: nothing sed would read as a pattern.
_SWAP = re.compile(r"s/([\w ,:=-]+)/([\w ,:=-]*)/")


class CommandError(Exception):
    """A command isn't allowed, or didn't do what the demo says it does."""


@dataclass(frozen=True)
class Command:
    name: str
    args: tuple[str, ...]
    settings: dict[str, str] = field(default_factory=dict)
    stdin: str | None = None


def parse(line: str, product: str) -> Command:
    """Split a command line, refusing anything outside the list above. Nothing is ever passed to a shell."""
    if re.search(r"[$`]", line):
        raise CommandError(f"a shell would expand the $ or ` in {line!r}")
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)  # splits a;b as a shell would
    lexer.whitespace_split, lexer.commenters = True, ""
    try:
        words = list(lexer)
    except ValueError as error:
        raise CommandError(f"can't read {line!r}: {error}") from None

    stdin = None
    if len(words) > 3 and words[0] == "echo" and words[2] == "|":
        stdin, words = words[1] + "\n", words[3:]
    settings = {}
    while words and (found := _SETTING.fullmatch(words[0])):
        settings[found[1]] = found[2]
        words = words[1:]
    if not words:
        raise CommandError(f"nothing to run in {line!r}")

    name, args = words[0], tuple(words[1:])
    if name not in (product, "cat", "sed"):
        raise CommandError(f"a {product} demo can run {product}, cat and sed -i, not {name!r}")
    if any(_SHELL.fullmatch(arg) for arg in args):
        raise CommandError(f"one command per line, without shell operators: {line!r}")
    if name == "cat" and len(args) != 1:
        raise CommandError(f"cat shows one file: {line!r}")
    if name == "sed" and not (len(args) == 3 and args[0] == "-i" and _SWAP.fullmatch(args[1])):
        raise CommandError(f"sed can only swap plain text, as in sed -i 's/this/that/' FILE: {line!r}")
    return Command(name, args, settings, stdin)


def cat(command: Command, work: Path) -> str:
    return _inside(work, command.args[0]).read_text(encoding="utf-8")


def sed(command: Command, work: Path) -> None:
    """Swap the first match on each line, as sed does. Changing nothing is an error: the demo would be a bluff."""
    old, new = _SWAP.fullmatch(command.args[1]).groups()
    path = _inside(work, command.args[2])
    before = path.read_bytes().decode("utf-8")
    after = "\n".join(line.replace(old, new, 1) for line in before.split("\n"))
    if after == before:
        raise CommandError(f"{command.args[2]} doesn't contain {old!r}, so nothing was changed")
    path.write_bytes(after.encode("utf-8"))


def _inside(work: Path, name: str) -> Path:
    path = (work / name).resolve()
    if not path.is_relative_to(work.resolve()):
        raise CommandError(f"{name} is outside the demo's folder")
    if not path.is_file():
        raise CommandError(f"the product didn't write {name}")
    return path
