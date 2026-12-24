"""The demos in this repository, checked against their recordings. Running the products is CI's job."""

from pathlib import Path

import pytest
from test_pages import assert_sound

from showcase import pages, recording
from showcase.checks import check
from showcase.spec import load

ROOT = Path(__file__).parent.parent
SHOWCASE, DEMOS = load(ROOT)


@pytest.mark.parametrize("demo_id", DEMOS)
def test_a_demo_says_only_what_its_recording_shows(demo_id):
    demo = DEMOS[demo_id]
    assert check(demo, SHOWCASE.products[demo.product], recording.load(ROOT, demo_id)) == []


def test_every_page_is_sound_and_shows_the_whole_recording(tmp_path):
    takes = {demo_id: recording.load(ROOT, demo_id) for demo_id in DEMOS}
    index, *demo_pages = pages.build(SHOWCASE, DEMOS, takes, tmp_path)
    assert_sound(index.read_text(encoding="utf-8"))
    for path, take in zip(demo_pages, takes.values(), strict=True):
        printed = assert_sound(path.read_text(encoding="utf-8")).printed[0]
        assert all("\n".join(screen.lines) + "\n" in printed for screen in take.screens.values())


def test_every_product_is_shown():
    assert {demo.product for demo in DEMOS.values()} == SHOWCASE.products.keys()
