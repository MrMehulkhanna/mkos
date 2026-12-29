"""Copying in MKOS Opener: which words a drag picks, and text that keeps its look."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "iso/airootfs/usr/local/lib/mkos"))
import pick  # noqa: E402

W = pick.Word
PAGE = [W("One", 10, 10, 30, 20, 1, 1), W("two", 35, 10, 55, 20, 1, 1), W("three", 10, 24, 40, 34, 2, 1),      # left column
        W("Right", 200, 10, 230, 20, 3, 2), W("side", 235, 10, 260, 20, 3, 2)]                                    # right column


def make_pdf(path, words, box=(0, 0, 300, 200), crop=None, turn=0):
    """A PDF by hand, so that rotated and cropped pages can be made. words: (x, y, text), y from the bottom."""
    text = "BT /F 14 Tf " + " ".join(f"1 0 0 1 {x} {y} Tm ({t}) Tj" for x, y, t in words) + " ET"
    parts = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
             f"<</Type/Page/Parent 2 0 R/MediaBox[{' '.join(map(str, box))}]{'/CropBox[' + ' '.join(map(str, crop)) + ']' if crop else ''}/Rotate {turn}/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
             f"<</Length {len(text)}>>stream\n{text}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, at = "%PDF-1.4\n", []
    for i, p in enumerate(parts, 1):
        at.append(len(out))
        out += f"{i} 0 obj{p}\nendobj\n"
    x = len(out)
    out += f"xref\n0 {len(at) + 1}\n0000000000 65535 f \n" + "".join(f"{a:010} 00000 n \n" for a in at) + f"trailer<</Size {len(at) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF"
    path.write_bytes(out.encode("latin-1"))
    return path


def test_a_drag_picks_the_words_meant():
    assert PAGE[pick.nearest(PAGE, 20, 15)].text == "One"
    assert PAGE[pick.nearest(PAGE, 100, 29)].text == "three"           # right of a short last line, not the line above or the other column
    assert PAGE[pick.nearest(PAGE, 20, 22)].text in ("One", "three")   # between two lines: never the other column
    assert PAGE[pick.nearest(PAGE, 190, 15)].text == "Right"
    assert PAGE[pick.nearest(PAGE, 0, 500)].text == "three"
    head = [W("Title", 10, 0, 60, 14, 0, 0), W("Text", 10, 20, 300, 30, 1, 1)]
    assert pick.nearest(head, 200, 8) == 0                              # beside a short heading, not the long line below it
    assert pick.nearest([], 1, 1) is None
    assert pick.on_word(PAGE, 32, 15) is None and pick.on_word(PAGE, 32, 15, 3) in (0, 1)


def test_a_selection_over_pages_in_either_direction():
    count = {1: 5, 2: 0, 3: 4}.get
    assert list(pick.between((1, 3), (3, 1), count)) == [(1, 3, 4), (3, 0, 1)]
    assert list(pick.between((3, 1), (1, 3), count)) == [(1, 3, 4), (3, 0, 1)]
    assert list(pick.between((1, 2), (1, 2), count)) == [(1, 2, 2)]


def test_picked_words_read_like_the_page():
    assert pick.said(PAGE) == "One two\nthree\n\nRight side"
    assert pick.bars(PAGE) == [[10, 10, 55, 20], [10, 24, 40, 34], [200, 10, 260, 20]]
    assert pick.said([]) == "" and pick.bars([]) == []


def test_search_finds_words_over_word_borders():
    assert pick.hits(PAGE, "TWO  thr") == [(1, 2)]
    assert pick.hits(PAGE, "r") == [(2, 2), (3, 3)]                     # one in "three", one in "Right"
    assert pick.hits(PAGE, "nothing") == [] and pick.hits(PAGE, " ") == []


@pytest.mark.skipif(not all(map(shutil.which, ("pdftotext", "pdftocairo", "pdfinfo", "ffmpeg"))), reason="needs poppler and ffmpeg")
@pytest.mark.parametrize("crop,turn", [(None, 0), (None, 90), (None, 180), (None, 270), ((40, 60, 280, 190), 0), ((40, 60, 280, 190), 90)])
def test_the_marker_lies_on_the_words(tmp_path, crop, turn):
    """The three tools must mean the same page: the box of a word holds its ink, and there is none outside the boxes."""
    f = make_pdf(tmp_path / "a.pdf", [(60, 150, "Hello world"), (150, 80, "Second & <line>")], crop=crop, turn=turn)
    info = subprocess.run(["pdfinfo", "-f", "1", "-l", "1", f], capture_output=True, text=True).stdout
    size = next(x for x in info.split("\n") if "size:" in x).split()
    w, h = float(size[3]), float(size[5])
    w, h = (h, w) if turn % 180 else (w, h)                             # the way the Opener reads it
    words = pick.from_bbox(subprocess.run(["pdftotext", "-cropbox", "-bbox-layout", f, "-"], capture_output=True, text=True).stdout)[0]
    assert sorted(x.text for x in words) == ["&", "<line>", "Hello", "Second", "world"]
    W_, H_ = int(w * 2), int(h * 2)
    png = subprocess.run(["pdftocairo", "-cropbox", "-png", "-singlefile", "-scale-to-x", str(W_), "-scale-to-y", str(H_), f, "-"], capture_output=True).stdout
    grey = subprocess.run(["ffmpeg", "-v", "error", "-f", "png_pipe", "-i", "-", "-f", "rawvideo", "-pix_fmt", "gray", "-"], input=png, capture_output=True).stdout
    assert len(grey) == W_ * H_
    ink = [(i % W_ / 2, i // W_ / 2) for i, v in enumerate(grey) if v < 128]
    assert len(ink) > 200
    assert all(pick.on_word(words, x, y, 2) is not None for x, y in ink)
    for q in words:
        assert any(q.x0 <= x <= q.x1 and q.y0 <= y <= q.y1 for x, y in ink)


def test_words_read_from_a_picture():
    head = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext\n"
    rows = ["4\t1\t1\t1\t1\t0\t0\t0\t9\t9\t-1\t", "5\t1\t1\t1\t1\t1\t10\t20\t30\t10\t96.1\tHello", "5\t1\t1\t1\t1\t2\t50\t20\t30\t10\t91\tyou", "5\t1\t1\t1\t2\t1\t10\t40\t30\t10\t12\t|~", "5\t1\t2\t1\t1\t1\t10\t80\t30\t10\t80\tBye"]
    w = pick.from_tsv(head + "\n".join(rows), .5)
    assert pick.said(w) == "Hello you\n\nBye" and w[0][1:5] == (5, 10, 20, 15)


BLOCKS = [("heading", 1, [("Title & more", frozenset())]), ("para", [("plain ", frozenset()), ("bold", frozenset("b")), (" end", frozenset())]),
          ("item", 0, "•", [("one", frozenset())]), ("item", 1, "•", [("inner", frozenset("i"))]), ("item", 0, "•", [("two", frozenset())]),
          ("item", 0, "3.", [("third", frozenset())]), ("table", [["a", "b\nc"], ["1", "<2>"]]), ("image", b"\x89PNG123")]


def test_documents_keep_their_look():
    h = pick.to_html(BLOCKS)
    assert h.startswith("<h1>Title &amp; more</h1><p>plain <b>bold</b> end</p>")
    assert "<ul><li>one<ul><li><i>inner</i></li></ul></li><li>two</li></ul><ol start=\"3\"><li>third</li></ol>" in h
    assert "<td>b<br>c</td>" in h and "&lt;2&gt;" in h and "data:image/png;base64," in h
    assert "base64" not in pick.to_html(BLOCKS, 3)                      # too heavy to go along
    assert pick.to_text(BLOCKS) == "Title & more\nplain bold end\n• one\n    • inner\n• two\n3. third\na\tb c\n1\t<2>"


def test_part_of_a_paragraph():
    assert pick.cut(BLOCKS[1], 3, 8) == ("para", [("in ", frozenset()), ("bo", frozenset("b"))])
    assert pick.cut(BLOCKS[3], -4, 2) == ("item", 1, "•", [("in", frozenset("i"))])
    assert pick.run_html([("x", frozenset({"b", "u", "link"}))]) == "<b><u>x</u></b>"


def test_cells_out_and_in():
    rows = [["a", "b c"], ["1", ""], ["", "9"]]
    assert pick.cells(pick.tsv(rows)) == rows
    assert pick.cells("a\tb\r\n1\t2\r\n") == [["a", "b"], ["1", "2"]]
    assert pick.cells('"two\nlines"\tx') == [["two\nlines", "x"]]       # the way Excel copies such a cell
    assert pick.cells('5" pipe\t3') == [['5" pipe', "3"]]
    assert '<td align="right">1</td>' in pick.table_html(rows, {(1, 0)})


def test_search_can_mind_capitals_and_shows_the_words_around():
    assert pick.hits(PAGE, "right", True) == [] and pick.hits(PAGE, "Right side", True) == [(3, 4)]
    text = "First line\nthe İstanbul road goes on and on to the old harbour of the town\nlast"
    a, z = pick.places(text, "HARBOUR")[0]
    assert text[a:z] == "harbour"                                       # places count in the text's own letters, whatever they become in small
    before, it, after = pick.around(text, a, z)
    assert it == "harbour" and after == " of the town" and before.startswith("…") and before.endswith("old ") and "\n" not in before
    assert pick.around("one two", 0, 3) == ("", "one", " two")
    assert pick.places("aaaa", "a", most=2) == [(0, 1), (1, 2)] and pick.places("x", "") == [] and pick.places("a.b", ".") == [(1, 2)]
