"""Changing cells in Excel files: only the changed cells may differ, and results have to be right."""
import datetime
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "iso/airootfs/usr/local/lib/mkos"))
import filekit as kit  # noqa: E402
import sheetbook  # noqa: E402

openpyxl = pytest.importorskip("openpyxl")


def fill(path, part, values):
    """Results into the formula cells, the way Excel saves them (openpyxl leaves them out)."""
    with zipfile.ZipFile(path) as z:
        files = [(i, z.read(i)) for i in z.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, b in files:
            if i.filename == part:
                for ref, v in values.items():
                    head, tail = b.split(f'<c r="{ref}"'.encode(), 1)
                    b = head + f'<c r="{ref}"'.encode() + tail.replace(b"<v></v>", f"<v>{v}</v>".encode(), 1).replace(b"<v />", f"<v>{v}</v>".encode(), 1).replace(b"<v/>", f"<v>{v}</v>".encode(), 1)
            z.writestr(i, b)


@pytest.fixture
def book(tmp_path):
    p = tmp_path / "shop.xlsx"
    w = openpyxl.Workbook()
    s = w.active
    s.title = "Sales"
    for r in (["Item", "Price", "Count", "Total"], ["Tea", 10, 3, "=B2*C2"], ["Milk & honey", 2.5, 4, "=B3*C3"], ["Sum", None, None, "=SUM(D2:D3)"]):
        s.append(r)
    s["B2"].number_format = "#,##0.00"
    s["E2"] = datetime.date(2026, 12, 1)
    s["E2"].number_format = "dd/mm/yyyy"
    s["F2"] = 0.25
    s["F2"].number_format = "0%"
    s["G2"] = "=XIRR(B2:B3,C2:C3)"
    n = w.create_sheet("Notes")
    n["A1"] = "=Sales!D4*2"
    w.save(p)
    fill(p, "xl/worksheets/sheet1.xml", {"D2": 30, "D3": 10, "D4": 40, "G2": 7})
    fill(p, "xl/worksheets/sheet2.xml", {"A1": 80})
    return p


def test_results_follow_a_change_and_the_rest_stays(book):
    before = {i: zipfile.ZipFile(book).read(i) for i in zipfile.ZipFile(book).namelist()}
    b = sheetbook.Book(book)
    s, notes = b.sheets
    b.change(s, [((1, 1), "20")])
    assert s.rows[1][1] == "20.00" and s.rows[1][3] == "60" and s.rows[3][3] == "70" and notes.rows[0][0] == "140"
    assert s.rows[1][6] == "7" and b.old == 1                       # not worked out here: the old result stays
    b.save()
    w = openpyxl.load_workbook(book)
    assert w["Sales"]["B2"].value == 20 and w["Sales"]["B2"].number_format == "#,##0.00" and w["Sales"]["D2"].value == "=B2*C2"
    v = openpyxl.load_workbook(book, data_only=True)
    assert v["Sales"]["D4"].value == 70 and v["Notes"]["A1"].value == 140
    after = zipfile.ZipFile(book)
    assert all(after.read(n) == x for n, x in before.items() if "worksheets" not in n and n != "xl/workbook.xml")
    assert b'fullCalcOnLoad="1"' in after.read("xl/workbook.xml")


def test_undo_brings_everything_back(book):
    b = sheetbook.Book(book)
    s = b.sheets[0]
    old = [list(r) for r in s.rows], dict(s.formulas), dict(s.raw)
    u = b.change(s, [((1, 3), "5"), ((1, 1), "")])
    assert s.rows[3][3] == "15" and (1, 3) not in s.formulas
    b.undo(u)
    assert ([list(r) for r in s.rows], s.formulas, s.raw) == old
    b.save()
    assert openpyxl.load_workbook(book)["Sales"]["D2"].value == "=B2*C2"


def test_new_cells_rows_formulas_and_text(book):
    b = sheetbook.Book(book)
    s = b.sheets[0]
    b.change(s, [((9, 2), "far <away> & \"quoted\""), ((4, 0), "=AVERAGE(B2:B3)"), ((0, 9), "J"), ((1, 4), "24/12/2026"), ((1, 5), "50%"), ((5, 0), "007"), ((5, 1), "=1/0")])
    b.save()
    w, v = openpyxl.load_workbook(book)["Sales"], openpyxl.load_workbook(book, data_only=True)["Sales"]
    assert w["C10"].value == 'far <away> & "quoted"' and w["A5"].value == "=AVERAGE(B2:B3)" and v["A5"].value == 6.25 and w["J1"].value == "J"
    assert w["E2"].value == datetime.datetime(2026, 12, 24) and w["F2"].value == .5 and w["A6"].value == "007" and v["B6"].value == "#DIV/0!"


def test_save_twice_and_change_a_saved_cell(book):
    b = sheetbook.Book(book)
    s = b.sheets[0]
    for x in ("11", "hello", "", "12"):
        b.change(s, [((1, 1), x), ((20, 3), x)])
        b.save()
    w = openpyxl.load_workbook(book)["Sales"]
    assert w["B2"].value == 12 and w["D21"].value == 12 and w["B2"].number_format == "#,##0.00"


def test_wrong_results_in_the_file_are_not_trusted(book):
    fill(book, "xl/worksheets/sheet1.xml", {})
    b = sheetbook.Book(book)
    s = b.sheets[0]
    s.raw[(1, 3)] = 31.0                                            # Excel says something else than we do
    b.change(s, [((1, 2), "4")])
    assert s.raw[(1, 3)] == 31.0 and b.old >= 2


@pytest.mark.parametrize("f,want", [
    ("=-2^2", 4.0), ("=2+3*4", 14.0), ("=(2+3)*4%", .2), ("=2^3^2", 64.0), ('="a"&1+1', "a2"), ("=1=1", True), ('="A"="a"', True),
    ("=IF(1>2,5,6)", 6.0), ("=IFERROR(1/0,9)", 9.0), ("=ROUND(2.5,0)", 3.0), ("=ROUND(-1.005,2)", -1.01), ("=MOD(-3,2)", 1.0), ("=INT(-1.5)", -2.0),
    ('=COUNTIF(B2:B3,">3")', 1.0), ('=SUMIF(A2:A3,"tea",B2:B3)', 10.0), ("=SUM(B2:C3)", 19.5), ("=COUNTA(A1:A9)", 4.0), ("=0.1+0.2-0.3", 0.0),
    ("=MAX(B2:B3)-MIN(B2:B3)", 7.5), ('=LEFT("hello",2)&RIGHT("hello",1)', "heo"), ("=Notes!A1", 80.0), ("='Sales'!B2", 10.0),
])
def test_formulas(book, f, want):
    b = sheetbook.Book(book)
    s = b.sheets[0]
    b.change(s, [((30, 0), f)])
    got = b.held(s, (30, 0))
    assert type(got) is type(want) and (got == pytest.approx(want, abs=1e-12) if isinstance(want, float) else got == want)


@pytest.mark.parametrize("f", ["=A40", "=NOW()", "=VLOOKUP(1,A1:B2,2)", "=Other!A1", "=A1:A3", "=[1]Sheet!A1", "=SUM(A:A)", "=LOG10(5)"])
def test_unknown_formulas_are_kept_for_excel(book, f):
    b = sheetbook.Book(book)
    s = b.sheets[0]
    b.change(s, [((39, 0), f)])
    assert not b.refuses(s, (39, 0), f)
    b.save()
    assert openpyxl.load_workbook(book)["Sales"]["A40"].value == f


def test_filled_down_formulas_and_table_headings():
    assert kit.shift("A1+$B$2+SUM(C$3:$D4)", 2, 1) == "B3+$B$2+SUM(D$3:$D6)"
    assert kit.shift('"A1"&A1&LOG10(A1)&\'A1 b\'!A1', 1, 0) == '"A1"&A2&LOG10(A2)&\'A1 b\'!A2'


@pytest.mark.parametrize("f", ["SUM(", "1+", "A1 A2", "(1,2)", "SUM(1))", '"a', "*2", "()", "1 2", "foo bar", "SUM(A1:A3"])
def test_broken_formulas_are_refused(f):
    assert not sheetbook.well_formed(f)


@pytest.mark.parametrize("f", ["SUM(A:A)", "SUM($1:$3)", "NOW()", "IF(A1>1,,2)", "-A1%", "Table1[Total]*2", "SUM(Table1[[#All],[a b]])", "'A b'!A1:B2", "XLOOKUP(A1,B:B,C:C)", "{1,2;3,4}", "A1&\" x\"", "Tax*A1", "(A1+2)*3", "TRUE", "_xlfn.CONCAT(A1:A2)", "#N/A", "SUM( A1 , 2 )", "INDEX(A1:B2,1,2):C5"])
def test_good_formulas_are_accepted(f):
    assert sheetbook.well_formed(f)
