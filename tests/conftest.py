"""A tiny bank with one command, `teller`, and a showcase about it.

The recorder is tested by running it for real. Nothing here pretends to be a subprocess.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from showcase import runner
from showcase.recording import Recording
from showcase.runner import Installed, perform
from showcase.spec import Demo

COMMIT = "a" * 40

TELLER = """
import json, os, pathlib, sys, uuid
book = pathlib.Path("book.json")
balance = json.loads(book.read_text())["balance"]
command, *args = sys.argv[1:]
if command == "balance":
    print(f"TX-{uuid.uuid4().hex[:8]}  balance {balance} EUR")
elif command == "pay":
    if int(args[0]) > balance:
        sys.exit("refused: not enough money")
    book.write_text(json.dumps({"balance": balance - int(args[0])}))
    print(f"paid {args[0]} EUR")
elif command == "env":
    print("\\n".join(sorted(os.environ)))
elif command == "where":
    print(pathlib.Path.cwd() / "book.json", "  ")
elif command == "listen":
    print("heard", sys.stdin.read().strip())
elif command == "tag":
    print("<script>alert(1)</script> & 'quotes'")
elif command == "sleep":
    __import__("time").sleep(30)
"""

SHOWCASE = {
    "site": {"title": "Demos", "intro": "Shown working.", "source": "https://example.com/x", "author": "A"},
    "demos": ["till"],
    "products": {
        "teller": {
            "name": "teller-bank",
            "repo": "https://example.com/teller-bank",
            "commit": COMMIT,
            "volatile": ["TX-[0-9a-f]{8}"],
        }
    },
}

DEMO = {
    "product": "teller",
    "title": "Paying from the till",
    "customer": "Village bank",
    "problem": "Nobody knows what's left in the till.",
    "must_have": ["The till never goes below zero."],
    "result": "The till ends the day at {left} euros.",
    "strip": {"screen": "pay/1", "line": "not enough money"},
    "stand_in": False,
    "steps": [
        {
            "id": "look",
            "title": "Look in the till",
            "say": "It holds {start} euros.",
            "run": "teller balance",
            "facts": {"start": r"balance (\d+)"},
        },
        {
            "id": "pay",
            "title": "Pay someone",
            "say": "That leaves {left} euros.",
            "run": ["teller pay 30", "teller balance"],
            "facts": {"left": r"balance (\d+)"},
            "mark": ["paid"],
            "what_if": [
                {
                    "ask": "What if there isn't enough?",
                    "answer": "It's refused.",
                    "run": "teller pay 500",
                    "exit": 1,
                    "mark": ["refused"],
                },
                {
                    "ask": "What if we empty it afterwards?",
                    "answer": "Then {rest} euros are left.",
                    "after": True,
                    "run": ["teller pay 70", "teller balance"],
                    "facts": {"rest": r"balance (\d+)"},
                },
            ],
        },
        {"id": "again", "title": "Look again", "say": "Nothing else moved.", "run": "teller balance"},
    ],
    "pilot": {
        "needs": ["A till."],
        "plan": ["Count it."],
        "done_when": "It adds up.",
        "limits": ["One till."],
    },
}


def open_teller(source: Path) -> Installed:
    source.mkdir()
    (source / "teller.py").write_text(TELLER, encoding="utf-8")
    (source / "book.json").write_text('{"balance": 100}', encoding="utf-8")
    return Installed(COMMIT, source, (sys.executable, "teller.py"))


@pytest.fixture
def teller(tmp_path: Path) -> Installed:
    return open_teller(tmp_path / "teller-bank")


@pytest.fixture(scope="session")
def first_recording(tmp_path_factory: pytest.TempPathFactory) -> Recording:
    return perform(Demo(**DEMO), open_teller(tmp_path_factory.mktemp("bank") / "teller-bank"))


@pytest.fixture
def recorded(first_recording: Recording) -> Recording:
    """A recording of DEMO that a test may change."""
    return first_recording.model_copy(deep=True)


@pytest.fixture
def root(tmp_path: Path, teller: Installed, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A showcase folder whose one product is the teller."""
    root = tmp_path / "root"
    (root / "demos").mkdir(parents=True)
    write(root / "showcase.yaml", SHOWCASE)
    write(root / "demos" / "till.yaml", DEMO)
    monkeypatch.setattr(runner, "install", lambda *args, **options: teller)
    return root


def write(path: Path, data: dict) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
