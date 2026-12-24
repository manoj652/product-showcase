import pytest
from conftest import COMMIT, DEMO

from showcase import runner
from showcase.recording import differences
from showcase.runner import RunError, perform, tidy
from showcase.spec import Demo


def one_step(**step) -> Demo:
    base = {"id": "only", "title": "Only", "say": "Look."}
    return Demo(**{**DEMO, "steps": [{**base, **step}]})


def printed(teller, line, **step):
    return perform(one_step(run=line, **step), teller).screens["only"].lines[1:]


def test_steps_build_on_each_other_and_what_ifs_stay_apart(teller):
    screens = perform(Demo(**DEMO), teller).screens
    last = {key: take.lines[-1].split("  ")[-1] for key, take in screens.items()}
    assert last == {
        "look": "balance 100 EUR",
        "pay": "balance 70 EUR",
        "pay/1": "refused: not enough money",
        "pay/2": "balance 0 EUR",  # after the payment: 70 left, all of it paid out
        "again": "balance 70 EUR",  # and none of that reached the next step
    }
    assert screens["pay/1"].exit == 1


def test_the_screen_shows_what_was_typed(teller):
    take = perform(Demo(**DEMO), teller).screens["pay"]
    assert take.lines[:3] == ["$ teller pay 30", "paid 30 EUR", ""]
    assert [line for line in take.lines if take.typed(line)] == ["$ teller pay 30", "$ teller balance"]


def test_running_twice_gives_the_same_recording(teller):
    first, second = perform(Demo(**DEMO), teller), perform(Demo(**DEMO), teller)
    assert first.commit == COMMIT
    assert first != second  # the transaction ids differ
    assert differences(first, second, ["TX-[0-9a-f]{8}"]) == {}


def test_the_products_own_files_are_never_touched(teller):
    perform(Demo(**DEMO), teller)
    assert (teller.source / "book.json").read_text(encoding="utf-8") == '{"balance": 100}'


def test_products_get_no_keys_and_no_names_from_this_machine(teller, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setenv("GITHUB_TOKEN", "not-a-real-token")
    names = printed(teller, "teller env")
    assert "PATH" in names
    assert not [name for name in names if "KEY" in name or "TOKEN" in name]


def test_the_folder_is_not_in_the_recording(teller):
    assert printed(teller, "teller where") == ["~/demo/book.json"]


def test_a_screen_stops_when_an_early_command_fails(teller):
    with pytest.raises(RunError, match="refused: not enough money"):
        perform(one_step(run=["teller pay 500", "teller balance"]), teller)


def test_input_reaches_the_product(teller):
    assert printed(teller, "echo 'two coffees' | teller listen") == ["heard two coffees"]


def test_a_product_that_hangs_is_stopped(teller, monkeypatch):
    monkeypatch.setattr(runner, "TIMEOUT", 1)
    with pytest.raises(RunError, match="more than 1 seconds"):
        printed(teller, "teller sleep")


def test_tidy(tmp_path):
    text = f"\n\n  {tmp_path}\\out\\report.html  \nC\\D and 1 \\ 2\n\n"
    assert tidy(text, tmp_path, paths=True) == ["  ~/demo/out/report.html", "C/D and 1 \\ 2"]
