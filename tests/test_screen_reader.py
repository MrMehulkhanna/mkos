"""How a web page is turned into lines for the assistant: no browser needed, the parts are made here."""
import importlib.util
import pathlib
import sys
import types

import pytest


@pytest.fixture(scope="module")
def h():
    """screen_helper talks to the desktop; what is tested here does not."""
    class State:
        EDITABLE, SHOWING, VISIBLE = "editable", "showing", "visible"

        def __getattr__(self, name):
            return name.lower()
    gi, repo = types.ModuleType("gi"), types.ModuleType("gi.repository")
    gi.require_version = lambda *a: None
    repo.Atspi, repo.GLib = types.SimpleNamespace(StateType=State()), types.SimpleNamespace(Error=RuntimeError)
    old = {k: sys.modules.get(k) for k in ("gi", "gi.repository")}
    sys.modules.update({"gi": gi, "gi.repository": repo})
    try:
        spec = importlib.util.spec_from_file_location("screen_helper_test", pathlib.Path(__file__).parents[1] / "src/core/screen_helper.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        for k, v in old.items():
            sys.modules.pop(k) if v is None else sys.modules.__setitem__(k, v)
    return m


def make(h, role, own=None, kids=(), name="", editable=False):
    p = h.Part()
    p.x, p.role, p.name, p.kids = None, role, name, list(kids)
    p.own = own if own is not None or not kids else "\ufffc" * len(kids)
    p.st = types.SimpleNamespace(contains=lambda s: editable and s == "editable")
    return p


def lines(h, *kids):
    out = []
    h.say(make(h, "document web", kids=kids), out)
    return out


def test_a_table_row_is_one_line_with_the_names_of_its_columns(h):
    row = lambda role, *t: make(h, "table row", kids=[make(h, role, x) for x in t])
    table = make(h, "table", kids=[row("column header", "Phone", "Price"), row("table cell", "Alto", "14,999 rupees"), row("table cell", "Brisk", "18,499 rupees")])
    assert lines(h, table) == ["Phone · Price", "Phone: Alto · Price: 14,999 rupees", "Phone: Brisk · Price: 18,499 rupees"]


def test_columns_of_one_table_do_not_name_those_of_the_next(h):
    row = lambda role, *t: make(h, "table row", kids=[make(h, role, x) for x in t])
    first = make(h, "table", kids=[row("column header", "Phone", "Price"), row("table cell", "Alto", "1")])
    assert lines(h, first, make(h, "table", kids=[row("table cell", "Opened", "1893")]))[-1] == "Opened · 1893"


def test_a_card_stays_together_and_a_menu_is_left_out(h):
    card = make(h, "section", kids=[make(h, "heading", "Lake room"), make(h, "section", "3,100 rupees"), make(h, "button", "Details", name="Details")])
    menu = make(h, "section", kids=[make(h, "link", "Home", name="Home"), make(h, "link", "Contact", name="Contact")])
    assert lines(h, menu, card) == ["Lake room · 3,100 rupees · Details"]


def test_words_and_links_of_a_paragraph_stay_in_their_order(h):
    p = make(h, "paragraph", "Today \ufffc looks after it.", [make(h, "link", "the museum", name="the museum")])
    assert lines(h, p) == ["Today the museum looks after it."]


def test_a_long_paragraph_is_read_to_its_end(h):
    text = "The town asked for a bridge. " * 14 + "Dr. Iyer finished it in 1893 at a cost of Rs. 48,000."
    got = lines(h, make(h, "paragraph", text))
    assert len(got) > 1 and max(map(len, got)) <= h.LONG and got[-1].endswith("Dr. Iyer finished it in 1893 at a cost of Rs. 48,000.")


def test_an_article_is_read_past_its_first_lines(h):
    parts = [make(h, "paragraph", f"Paragraph {k} says that number {k * 111} matters here. " * 3) for k in range(1, 9)]
    got = lines(h, make(h, "article", kids=parts))
    assert len(got) == 8 and "888" in got[-1]


def test_words_beside_blocks_are_not_lost(h):
    box = make(h, "section", "Before\ufffcAfter", [make(h, "paragraph", "x" * 200)])
    assert lines(h, box) == ["Before", "x" * 200, "After"]


def test_boxes_to_fill_and_ticks_are_not_text(h):
    form = make(h, "section", kids=[make(h, "entry", "secret words", editable=True), make(h, "check box", name="Send me news"), make(h, "password text", "••••")])
    assert lines(h, form) == []


def test_text_a_browser_lists_as_children_too_is_not_mixed_up(h):
    link = make(h, "link", "the museum", name="the museum")
    p = make(h, "paragraph", "Today \ufffc looks after it.", [link])
    assert h.flat(p) == "Today  the museum  looks after it." and h.clean(h.flat(p), 99) == "Today the museum looks after it."
