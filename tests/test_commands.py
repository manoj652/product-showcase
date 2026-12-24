import shutil
import subprocess

import pytest

from showcase.commands import CommandError, cat, parse, sed


def test_a_product_command_with_a_setting_in_front():
    command = parse(
        "LEDGEROPS_CHECKERS=alice,bob ledgerops approve PR-1 --approver 'A. Rao (DBA)'", "ledgerops"
    )
    assert command.name == "ledgerops"
    assert command.args == ("approve", "PR-1", "--approver", "A. Rao (DBA)")
    assert command.settings == {"LEDGEROPS_CHECKERS": "alice,bob"}
    assert command.stdin is None


def test_echo_feeds_the_product():
    command = parse("""echo '{"id": 1, "to": "a|b"}' | mab mcp --client router""", "mab")
    assert command.stdin == '{"id": 1, "to": "a|b"}\n'
    assert command.args == ("mcp", "--client", "router")


@pytest.mark.parametrize(
    ("line", "why"),
    [
        ("rm -rf /", "can run mab, cat and sed"),
        ("python -c 'print(1)'", "can run mab, cat and sed"),
        ("mab demo && rm -rf /", "without shell operators"),
        ("mab demo;rm x", "without shell operators"),
        ("mab demo > out.txt", "without shell operators"),
        ("echo hi | cat x | mab demo", "without shell operators"),
        ("mab demo $HOME", "would expand"),
        ("mab demo `whoami`", "would expand"),
        ("mab demo 'unfinished", "can't read"),
        ("A=1", "nothing to run"),
        ("cat a b", "one file"),
        ("sed -i 's/a.*/b/' f", "plain text"),
        ("sed 's/a/b/' f", "plain text"),
        ("sed -i 's/a/b/e' f", "plain text"),
    ],
)
def test_anything_else_is_refused(line, why):
    with pytest.raises(CommandError, match=why):
        parse(line, "mab")


@pytest.mark.parametrize("name", ["../secret.txt", "missing.txt", "."])
def test_files_have_to_be_in_the_demo_folder(tmp_path, name):
    (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(CommandError):
        cat(parse(f"cat {name}", "mab"), work)


def test_sed_that_changes_nothing_is_an_error(tmp_path):
    (tmp_path / "f").write_text("READY", encoding="utf-8")
    with pytest.raises(CommandError, match="nothing was changed"):
        sed(parse("sed -i 's/DONE/x/' f", "mab"), tmp_path)


@pytest.mark.skipif(not shutil.which("sed"), reason="no sed here to compare with")
def test_sed_does_what_the_real_one_does(tmp_path):
    text = "NOT READY, NOT READY\nREADY\n\nNOT READY"
    ours, real = tmp_path / "ours", tmp_path / "real"
    for path in (ours, real):
        path.write_bytes(text.encode("utf-8"))
    sed(parse("sed -i 's/NOT READY/READY/' ours", "mab"), tmp_path)
    subprocess.run(["sed", "-i", "s/NOT READY/READY/", "real"], cwd=tmp_path, check=True)
    assert ours.read_bytes() == real.read_bytes()
