"""Install a product at its pinned commit, then run a demo's commands and keep what they print."""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .commands import Command, cat, parse, sed
from .recording import Recording, Take
from .spec import Demo, Product, Screen

COLUMNS = 100  # the width every product prints at
SPARE = 1 if os.name == "nt" else 0  # Rich leaves the last column empty on Windows
TIMEOUT = 120  # seconds for one command
# Products get these from the machine and nothing else, so no API key can reach one and a recording
# can't call a paid model by accident.
PASSED_ON = ("SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR")


class RunError(Exception):
    """A product couldn't be installed or run."""


@dataclass(frozen=True)
class Installed:
    commit: str
    source: Path  # the product's own files, which demos may use as input
    program: tuple[str, ...]  # what to start for the product's command


def install(command: str, product: Product, cache: Path, pins: Path, *, latest: bool = False) -> Installed:
    """Fetch and install a product, or reuse an earlier install. `latest` ignores the pinned versions."""
    commit = _newest(product) if latest else product.commit
    home = cache / f"{product.name}-{commit[:12]}{'-latest' if latest else ''}"
    source, env, finished = home / "source", home / "env", home / "installed"
    scripts = env / ("Scripts" if os.name == "nt" else "bin")
    if not finished.exists():
        shutil.rmtree(home, ignore_errors=True)
        source.mkdir(parents=True)
        _tool("git", "init", "--quiet", cwd=source)
        _tool("git", "fetch", "--quiet", "--depth=1", product.repo, commit, cwd=source)
        _tool("git", "-c", "core.autocrlf=false", "checkout", "--quiet", "FETCH_HEAD", cwd=source)
        _tool(sys.executable, "-m", "venv", str(env))
        versions = [] if latest else ["--constraint", str(pins.resolve())]
        pip = [str(scripts / "python"), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
        # Products install side by side, and pips that share a cache can lose each other's downloads. This has to
        # be a setting, because an option wouldn't reach the second pip that fetches the build tools.
        _tool(*pip, *versions, str(source), PIP_NO_CACHE_DIR="1")
        finished.write_text(commit, encoding="utf-8")
    program = shutil.which(command, path=str(scripts))
    if not program:
        raise RunError(f"{product.name} installed, but it has no {command} command")
    return Installed(commit, source, (program,))


def perform(demo: Demo, installed: Installed) -> Recording:
    """Run every screen of a demo in a scratch copy of the product's files.

    Steps share the copy, so each one sees what the last one did. A what-if gets a copy of its own, so
    refusing, breaking or tampering with something there can't leak into the rest of the demo.
    """
    takes: dict[str, Take] = {}
    with tempfile.TemporaryDirectory(prefix="showcase-", ignore_cleanup_errors=True) as scratch:
        work = Path(scratch).resolve() / "main"  # resolved, because that's the name a product would print
        shutil.copytree(installed.source, work, ignore=shutil.ignore_patterns(".git"))
        for step in demo.steps:
            asides = [(f"{step.id}/{number}", what_if) for number, what_if in enumerate(step.what_if, 1)]
            for key, what_if in asides:
                if not what_if.after:
                    takes[key] = _aside(what_if, demo.product, installed, work)
            takes[step.id] = _take(step, demo.product, installed, work)
            for key, what_if in asides:
                if what_if.after:
                    takes[key] = _aside(what_if, demo.product, installed, work)
    return Recording(
        product=demo.product,
        commit=installed.commit,
        recorded=date.today(),
        screens={key: takes[key] for key, _ in demo.screens()},
    )


def _aside(screen: Screen, product: str, installed: Installed, work: Path) -> Take:
    with tempfile.TemporaryDirectory(prefix="showcase-", ignore_cleanup_errors=True) as scratch:
        copy = Path(scratch).resolve() / "aside"
        shutil.copytree(work, copy)
        return _take(screen, product, installed, copy)


def _take(screen: Screen, product: str, installed: Installed, work: Path) -> Take:
    lines: list[str] = []
    code = 0
    for line in screen.run:
        if code:
            raise RunError(f"{lines[-1]}\n{screen.run} stopped before {line!r}, with exit code {code}")
        command = parse(line, product)
        if command.name == "cat":
            printed, code = tidy(cat(command, work), work), 0
        elif command.name == "sed":
            sed(command, work)
            printed, code = [], 0
        else:
            text, code = _start(command, installed, work)
            printed = tidy(text, work, paths=os.name == "nt")
        lines += [*([""] if lines else []), f"$ {line}", *printed]
    return Take(run=screen.run, exit=code, lines=lines)


def _start(command: Command, installed: Installed, work: Path) -> tuple[str, int]:
    env = {name: os.environ[name] for name in PASSED_ON if name in os.environ}
    env |= {"PATH": os.environ.get("PATH", ""), "HOME": str(work), "USERPROFILE": str(work)}
    env |= {"USER": "demo", "USERNAME": "demo", "LOGNAME": "demo"}  # products may print who ran them
    env |= {"PYTHONUTF8": "1", "NO_COLOR": "1", "TERM": "dumb", "COLUMNS": str(COLUMNS + SPARE)}
    process = subprocess.Popen(
        [*installed.program, *command.args],
        cwd=work,
        env=env | command.settings,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        printed, _ = process.communicate((command.stdin or "").encode("utf-8"), timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        _stop(process)
        raise RunError(f"{command.name} {' '.join(command.args)} took more than {TIMEOUT} seconds") from None
    return printed.decode("utf-8", "replace"), process.returncode


def _stop(process: subprocess.Popen) -> None:
    """End a command and everything it started. On Windows the command itself is only a launcher."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.communicate()


def tidy(text: str, work: Path, *, paths: bool = False) -> list[str]:
    """The printed lines without blank edges, trailing spaces, or the name of the machine's folders.

    `paths` turns Windows separators into forward slashes, so a recording reads the same wherever it's made.
    """
    for spelling in {str(work), work.as_posix()}:
        text = text.replace(spelling, "~/demo")
    lines = [line.rstrip() for line in text.splitlines()]
    if paths:
        lines = [re.sub(r"(?<=[\w.-])\\(?=[\w.-])", "/", line) for line in lines]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _newest(product: Product) -> str:
    return _tool("git", "ls-remote", product.repo, "HEAD").split()[0]


def _tool(*command: str, cwd: Path | None = None, **settings: str) -> str:
    done = subprocess.run(
        command,
        cwd=cwd,
        env=os.environ | settings,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode:
        raise RunError(f"{' '.join(command)}\n{(done.stderr or done.stdout).strip()}")
    return done.stdout
