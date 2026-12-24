"""What a demo file may contain. An unknown key is an error, so a typo can't quietly drop part of a demo."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*$")]
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]


class SpecError(Exception):
    """A demo file is missing, unreadable, or says something it may not."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Product(Strict):
    """A product on show, fixed at the commit its demo is recorded from."""

    name: str
    repo: Annotated[str, Field(pattern=r"^https://")]
    commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    volatile: list[str] = []  # patterns for text that differs on every run, such as run ids


class Site(Strict):
    title: str
    intro: str
    source: str
    author: str


class Showcase(Strict):
    site: Site
    demos: list[Slug]  # in front-page order
    products: dict[str, Product]  # keyed by the command each product installs


class Excerpt(Strict):
    """The part of a long printout to show first: from one line of text to another."""

    start: str
    end: str


class Screen(Strict):
    """Commands typed into a terminal, and what to point at in the printout."""

    run: list[str] = Field(min_length=1)
    exit: int = 0  # expected exit code of the last command
    mark: list[str] = []  # text to highlight; it has to be there
    facts: dict[Name, str] = {}  # name -> pattern; group 1 is the value the story uses
    excerpt: Excerpt | None = None

    @field_validator("run", mode="before")
    @classmethod
    def _one_or_many(cls, value: object) -> object:
        return [value] if isinstance(value, str) else value

    @field_validator("facts")
    @classmethod
    def _one_group_each(cls, facts: dict[str, str]) -> dict[str, str]:
        for name, pattern in facts.items():
            try:
                groups = re.compile(pattern).groups
            except re.error as error:
                raise ValueError(f"{name} isn't a valid pattern: {error}") from None
            if groups != 1:
                raise ValueError(f"{name} needs exactly one group, around the value to use")
        return facts


class WhatIf(Screen):
    """A question the customer might ask, answered by running it."""

    ask: str
    answer: str
    after: bool = False  # run it after the step's own commands, not in place of them


class Step(Screen):
    id: Slug
    title: str
    say: str
    question: str | None = None  # one to ask the customer
    what_if: list[WhatIf] = []


class Pilot(Strict):
    """What a first project with this customer would look like."""

    needs: list[str]
    plan: list[str]
    done_when: str
    limits: list[str]


class Strip(Strict):
    """The printed line shown on the front page."""

    screen: str
    line: str


class Demo(Strict):
    product: str  # a key in showcase.yaml's products
    title: str
    customer: str  # made up
    problem: str
    must_have: list[str]
    result: str  # the front-page summary
    strip: Strip
    stand_in: bool  # recorded with a scripted stand-in for the AI model; the page says so
    steps: list[Step] = Field(min_length=1)
    pilot: Pilot

    @model_validator(mode="after")
    def _step_ids_are_unique(self) -> Demo:
        ids = [step.id for step in self.steps]
        if repeated := {i for i in ids if ids.count(i) > 1}:
            raise ValueError(f"step id used more than once: {', '.join(sorted(repeated))}")
        return self

    def screens(self) -> Iterator[tuple[str, Screen]]:
        """Every screen in the demo, keyed 'step' or 'step/1' for the step's first what-if."""
        for step in self.steps:
            yield step.id, step
            for number, what_if in enumerate(step.what_if, 1):
                yield f"{step.id}/{number}", what_if


Model = TypeVar("Model", bound=Strict)


def _read(path: Path, model: type[Model]) -> Model:
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise SpecError(f"{path} doesn't exist") from None
    except yaml.YAMLError as error:
        raise SpecError(f"{path} isn't valid YAML: {error}") from None
    except ValidationError as error:
        details = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'file'}: {e['msg']}" for e in error.errors())
        raise SpecError(f"{path}: {details}") from None


def load(root: Path) -> tuple[Showcase, dict[str, Demo]]:
    """Read showcase.yaml and every demo it lists, in that order."""
    showcase = _read(root / "showcase.yaml", Showcase)
    demos = {demo_id: _read(root / "demos" / f"{demo_id}.yaml", Demo) for demo_id in showcase.demos}
    if unlisted := {path.stem for path in (root / "demos").glob("*.yaml")} - demos.keys():
        raise SpecError(f"not listed in showcase.yaml: {', '.join(sorted(unlisted))}")
    for demo_id, demo in demos.items():
        if demo.product not in showcase.products:
            raise SpecError(f"demos/{demo_id}.yaml: no product called {demo.product!r} in showcase.yaml")
    return showcase, demos
