import copy

import pytest
from conftest import DEMO, SHOWCASE

from showcase.checks import check
from showcase.facts import find, typed_number
from showcase.recording import differences
from showcase.spec import Demo, Product

PRODUCT = Product(**SHOWCASE["products"]["teller"])


def test_a_good_demo_has_no_problems(recorded):
    assert check(Demo(**DEMO), PRODUCT, recorded) == []


def change(path, value):
    demo = copy.deepcopy(DEMO)
    *parents, last = path
    place = demo
    for key in parents:
        place = place[key]
    place[last] = value
    return demo


@pytest.mark.parametrize(
    ("path", "value", "problem"),
    [
        (("result",), "The till ends the day at 70 euros.", "'70' is typed by hand"),
        (("steps", 0, "say"), "It holds a hundred euros.", "'hundred' is typed by hand"),
        (("steps", 1, "what_if", 0, "answer"), "It's refused twice, then two more times.", "'two' is typed"),
        (("must_have",), ["At least 5 EUR."], "'5' is typed by hand"),
        (("steps", 0, "say"), "It holds {gold} bars.", "no fact called 'gold'"),
        (("title",), "Paying {left} euros", "{left} only works in result, say and answer"),
        (("steps", 0, "facts"), {"start": r"credit (\d+)"}, "nothing printed matches the fact 'start'"),
        (("steps", 0, "facts"), {"start": r"teller (balance)"}, "nothing printed matches the fact 'start'"),
        (("steps", 2, "facts"), {"start": r"balance (\d+)"}, "'start' is defined twice"),
        (("steps", 1, "mark"), ["paid 31"], "nothing printed says 'paid 31'"),
        (("steps", 1, "mark"), ["teller pay"], "nothing printed says 'teller pay'"),
        (("steps", 1, "what_if", 0, "exit"), 0, "exit code 1, but the demo expects 0"),
        (("steps", 0, "run"), "teller where", "the commands changed since the recording"),
        (("steps", 1, "excerpt"), {"start": "nowhere", "end": "paid"}, "the excerpt's start or end"),
        (("steps", 1, "excerpt"), {"start": "teller pay", "end": "paid"}, "'left' is outside the excerpt"),
        (("strip", "line"), "plenty of money", "strip: pay/1 doesn't print 'plenty of money'"),
        (("strip", "screen"), "pay/9", "strip: pay/9 doesn't print"),
    ],
)
def test_each_rule_catches_its_mistake(recorded, path, value, problem):
    problems = check(Demo(**change(path, value)), PRODUCT, recorded)
    assert any(problem in found for found in problems), problems


def test_a_recording_from_another_version_is_a_problem(recorded):
    newer = PRODUCT.model_copy(update={"commit": "b" * 40})
    assert "pinned at bbbbbbbbbbbb" in check(Demo(**DEMO), newer, recorded)[0]


@pytest.mark.parametrize("path", [r"C:\Users\sam\x", "C:/Users/sam", "/home/sam/x", "/Users/sam/x"])
def test_a_recording_may_not_name_someones_machine(recorded, path):
    recorded.screens["look"].lines.append(f"saved to {path}")
    assert any("names a folder" in problem for problem in check(Demo(**DEMO), PRODUCT, recorded))


def test_numbers_are_found_as_digits_and_as_words():
    assert typed_number("It clears {n} breaks by itself") is None
    assert typed_number("Someone often weighs the tenth one") is None  # whole words only
    assert typed_number("about 1,250.75 euros") == "1,250.75"
    assert typed_number("Twelve of them") == "Twelve"


def test_a_fact_points_at_the_exact_characters(recorded):
    facts, problems = find(Demo(**DEMO), recorded)
    left = facts["left"]
    assert problems == []
    assert left.value == "70"
    assert recorded.screens[left.screen].lines[left.line][left.start : left.end] == "70"


def test_a_change_the_customer_would_see_is_reported(recorded):
    now = recorded.model_copy(deep=True)
    now.screens["pay"].lines[1] = "sent 30 EUR"
    now.screens["again"].exit = 3
    del now.screens["look"]
    changed = differences(recorded, now, PRODUCT.volatile)
    assert list(changed) == ["look", "pay", "again"]
    assert "-paid 30 EUR" in changed["pay"] and "+sent 30 EUR" in changed["pay"]
    assert "+[exit 3]" in changed["again"]


def test_table_borders_may_differ_between_windows_and_linux(recorded):
    light, heavy = recorded.model_copy(deep=True), recorded.model_copy(deep=True)
    light.screens["look"].lines += ["┌──┬──┐", "│ a│ b│", "├──┼──┤", "└──┴──┘"]
    heavy.screens["look"].lines += ["┏━━┳━━┓", "┃ a┃ b┃", "┡━━╇━━┩", "└──┴──┘"]
    assert differences(light, heavy, PRODUCT.volatile) == {}
