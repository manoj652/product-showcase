import json

import pytest
from conftest import DEMO, SHOWCASE, write
from typer.testing import CliRunner

from showcase.cli import app


@pytest.fixture
def run(root, monkeypatch):
    monkeypatch.chdir(root)
    return lambda *args: CliRunner().invoke(app, [*args])


def test_record_check_verify_build(run, root):
    recorded = run("record")
    assert recorded.exit_code == 0, recorded.output
    assert "recorded recordings/till.json (5 screens)" in recorded.output
    assert "1 demos, 5 recorded screens, nothing wrong" in run("check").output
    assert "till: 5 screens from teller-bank aaaaaaaaaaaa, all the same" in run("verify").output
    assert run("build", "-o", "out").exit_code == 0
    assert (root / "out" / "till.html").exists()


def test_recording_again_only_writes_what_changed(run, root, teller):
    run("record")
    saved = (root / "recordings" / "till.json").read_bytes()
    assert "kept recordings/till.json" in run("record").output
    assert (root / "recordings" / "till.json").read_bytes() == saved
    (teller.source / "book.json").write_text('{"balance": 200}', encoding="utf-8")
    assert "recorded recordings/till.json" in run("record").output


def test_verify_fails_when_the_product_changes(run, teller):
    run("record")
    code = teller.source / "teller.py"
    code.write_text(code.read_text(encoding="utf-8").replace("paid {", "sent {"), encoding="utf-8")
    result = run("verify", "--stamp", "stamp.json")
    assert result.exit_code == 1
    assert "-paid 30 EUR" in result.output and "+sent 30 EUR" in result.output
    assert not (teller.source.parent / "root" / "stamp.json").exists()


def test_a_stamp_reaches_the_pages(run, root, monkeypatch):
    run("record")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/x")
    monkeypatch.setenv("GITHUB_RUN_ID", "7")
    assert run("verify", "--stamp", "stamp.json").exit_code == 0
    assert (
        json.loads((root / "stamp.json").read_text(encoding="utf-8"))["run"]
        == "https://github.com/me/x/actions/runs/7"
    )
    assert run("build", "--stamp", "stamp.json").exit_code == 0
    assert "actions/runs/7" in (root / "site" / "index.html").read_text(encoding="utf-8")


def test_a_demo_with_a_problem_is_not_built(run, root):
    run("record")
    write(root / "demos" / "till.yaml", {**DEMO, "result": "It ends at 70 euros."})
    result = run("build")
    assert result.exit_code == 1
    assert "till: result: '70' is typed by hand" in result.output
    assert not (root / "site").exists()


def with_fact(pattern):
    return {**DEMO, "steps": [{**DEMO["steps"][0], "facts": {"start": pattern}}]}


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("demos/till.yaml", {**DEMO, "tittle": "x"}, "tittle"),
        ("demos/till.yaml", {**DEMO, "product": "vault"}, "no product called 'vault'"),
        ("demos/till.yaml", {**DEMO, "steps": DEMO["steps"][:1] * 2}, "used more than once: look"),
        ("demos/till.yaml", with_fact(r"(\d+"), "start isn't a valid pattern"),
        ("demos/till.yaml", with_fact("balance"), "start needs exactly one group"),
        ("demos/spare.yaml", DEMO, "not listed in showcase.yaml: spare"),
        ("showcase.yaml", {**SHOWCASE, "demos": ["gone"]}, "gone.yaml doesn't exist"),
        ("showcase.yaml", "a: [", "isn't valid YAML"),
        ("recordings/till.json", "{", "till.json can't be read. Delete it"),
    ],
)
def test_mistakes_in_the_files_are_explained(run, root, name, content, message):
    path = root / name
    path.parent.mkdir(exist_ok=True)
    if isinstance(content, dict):
        write(path, content)
    else:
        path.write_text(content, encoding="utf-8")
    result = run("check")
    assert result.exit_code == 2
    assert message in result.output.replace("\n", " ")


def test_other_mistakes_are_explained_too(run):
    assert "till has no recording yet. Run: showcase record till" in run("check").output
    assert "no demo called tll. There is: till" in run("record", "tll").output
