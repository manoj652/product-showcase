"""The `showcase` command."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from . import pages, recording, runner
from .checks import check as check_demo
from .commands import CommandError
from .spec import Demo, Showcase, SpecError, load

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Customer demos recorded from real runs.")

Root = Annotated[Path, typer.Option("--root", help="The folder that holds showcase.yaml.")]
Demos = Annotated[list[str] | None, typer.Argument(help="Which demos. All of them if you name none.")]


@app.command()
def record(demos: Demos = None, root: Root = Path(".")) -> None:
    """Run the products for real and save what they print."""
    with _plain_errors():
        showcase, chosen = _choose(root, demos)
        for demo_id, take in _perform(root, showcase, chosen).items():
            path = recording.path_for(root, demo_id)
            if path.exists() and _same(recording.load(root, demo_id), take, showcase):
                typer.echo(f"kept {path.as_posix()}, because nothing a customer would see has changed")
                continue
            recording.save(root, demo_id, take)
            typer.echo(f"recorded {path.as_posix()} ({len(take.screens)} screens)")
        _stop_on(_problems(root, showcase, chosen))


@app.command()
def verify(
    demos: Demos = None,
    root: Root = Path("."),
    latest: Annotated[
        bool,
        typer.Option("--latest", help="Use each product's newest commit, to see what an upgrade changes."),
    ] = False,
    stamp: Annotated[
        Path | None, typer.Option(help="On success, write the date here for `build --stamp`.")
    ] = None,
) -> None:
    """Run the products again and compare with the recordings. Fails if a customer would see a difference."""
    with _plain_errors():
        showcase, chosen = _choose(root, demos)
        changed = 0
        for demo_id, now in _perform(root, showcase, chosen, latest=latest).items():
            saved = recording.load(root, demo_id)
            product = showcase.products[chosen[demo_id].product]
            diffs = recording.differences(saved, now, product.volatile)
            verdict = f"{len(diffs)} changed" if diffs else "all the same"
            typer.echo(
                f"{demo_id}: {len(now.screens)} screens from {product.name} {now.commit[:12]}, {verdict}"
            )
            for key, diff in diffs.items():
                changed += 1
                typer.echo("\n".join(["", f"  {key}", *(f"  {line}" for line in diff), ""]))
        if changed:
            raise typer.Exit(1)
        if stamp:
            stamp.write_text(json.dumps({"checked": str(date.today()), "run": _ci_run()}), encoding="utf-8")


@app.command()
def check(root: Root = Path(".")) -> None:
    """Check every demo against its recording, without running anything."""
    with _plain_errors():
        showcase, demos = load(root)
        _stop_on(_problems(root, showcase, demos))
        screens = sum(len(list(demo.screens())) for demo in demos.values())
        typer.echo(f"{len(demos)} demos, {screens} recorded screens, nothing wrong")


@app.command()
def build(
    out: Annotated[Path, typer.Option("--out", "-o", help="Where to write the pages.")] = Path("site"),
    root: Root = Path("."),
    stamp: Annotated[Path | None, typer.Option(help="The file `verify --stamp` wrote.")] = None,
) -> None:
    """Check the demos, then write the website. The pages need no server and no network."""
    with _plain_errors():
        showcase, demos = load(root)
        _stop_on(_problems(root, showcase, demos))
        takes = {demo_id: recording.load(root, demo_id) for demo_id in demos}
        checked = json.loads(stamp.read_text(encoding="utf-8")) if stamp else None
        written = pages.build(showcase, demos, takes, out, checked)
        typer.echo(f"wrote {len(written)} pages. Open {(out / 'index.html').as_posix()}")


def _choose(root: Path, wanted: list[str] | None) -> tuple[Showcase, dict[str, Demo]]:
    showcase, demos = load(root)
    if unknown := set(wanted or []) - demos.keys():
        raise SpecError(f"no demo called {', '.join(sorted(unknown))}. There is: {', '.join(demos)}")
    return showcase, {demo_id: demo for demo_id, demo in demos.items() if not wanted or demo_id in wanted}


def _perform(root: Path, showcase: Showcase, demos: dict[str, Demo], *, latest: bool = False) -> dict:
    """Install the products side by side, then run the demos side by side."""
    cache = Path(os.environ.get("SHOWCASE_CACHE", root / ".cache")).resolve()
    commands = dict.fromkeys(demo.product for demo in demos.values())
    with ThreadPoolExecutor() as pool:
        installs = pool.map(
            lambda c: runner.install(c, showcase.products[c], cache, root / "constraints.txt", latest=latest),
            commands,
        )
        installed = dict(zip(commands, installs, strict=True))
        takes = pool.map(lambda demo: runner.perform(demo, installed[demo.product]), demos.values())
        return dict(zip(demos, takes, strict=True))


def _same(old: recording.Recording, new: recording.Recording, showcase: Showcase) -> bool:
    volatile = showcase.products[new.product].volatile
    return old.commit == new.commit and not recording.differences(old, new, volatile)


def _problems(root: Path, showcase: Showcase, demos: dict[str, Demo]) -> list[str]:
    return [
        f"{demo_id}: {problem}"
        for demo_id, demo in demos.items()
        for problem in check_demo(demo, showcase.products[demo.product], recording.load(root, demo_id))
    ]


def _stop_on(problems: list[str]) -> None:
    if problems:
        typer.echo("\n".join(problems), err=True)
        raise typer.Exit(1)


def _ci_run() -> str | None:
    """A link to the GitHub Actions run doing the checking, if there is one."""
    names = ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")
    if not all(name in os.environ for name in names):
        return None
    server, repository, run = (os.environ[name] for name in names)
    return f"{server}/{repository}/actions/runs/{run}"


@contextmanager
def _plain_errors() -> Iterator[None]:
    try:
        yield
    except (SpecError, CommandError, runner.RunError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(2) from None
