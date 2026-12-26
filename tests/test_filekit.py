"""The file opener's reading half, on files made here (plus nasty ones)."""
import gzip
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "iso/airootfs/usr/local/lib/mkos"))
import filekit as kit  # noqa: E402

needs_bsdtar = pytest.mark.skipif(not shutil.which("bsdtar"), reason="bsdtar isn't installed")


@pytest.fixture
def tree(tmp_path):
    d = tmp_path / "src" / "my [files] 1"
    d.mkdir(parents=True)
    (d / "हिंदी *?.txt").write_text("hi")
    (d / "back\\slash.txt").write_text("b")
    (d / "sub").mkdir()
    (d / "sub" / "two.txt").write_text("two")
    return d


@needs_bsdtar
def test_zip_and_back(tree, tmp_path):
    z = kit.make_zip([tree], tmp_path / "a.zip")
    names = {i["name"] for i in kit.list_archive(z)}
    assert {"my [files] 1/हिंदी *?.txt", "my [files] 1/sub/two.txt", "my [files] 1/back\\slash.txt"} <= names
    for i in kit.list_archive(z):
        if not i["dir"]:
            assert kit.extract_one(z, i["raw"], tmp_path).read_text() == (tree.parent / i["name"]).read_text()
    out, unsafe = kit.extract_all(z)
    assert out == tmp_path / "my [files] 1" and not unsafe and (out / "sub/two.txt").read_text() == "two"
    assert kit.extract_all(z)[0].name == "my [files] 1 (2)"                # never writes over the first one
    assert kit.make_zip([tree], tmp_path / "a.zip").name == "a (2).zip"
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]


@needs_bsdtar
def test_password(tree, tmp_path):
    z = tmp_path / "p.zip"
    subprocess.run(["bsdtar", "-cf", z, "--format", "zip", "--options", "zip:encryption=aes256", "--passphrase", "right", "-C", tree.parent, tree.name], check=True)
    for pw, wrong in ((None, False), ("bad", True)):
        with pytest.raises(kit.NeedPassword) as e:
            kit.extract_all(z, password=pw)
        assert e.value.wrong is wrong
    assert [p.name for p in tmp_path.iterdir() if p.is_dir()] == ["src"]   # nothing half done is left
    assert (kit.extract_all(z, password="right")[0] / "sub/two.txt").exists()


@needs_bsdtar
def test_nothing_escapes(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    with zipfile.ZipFile(d / "evil.zip", "w") as z:
        z.writestr("../../evil.txt", "x"), z.writestr("/abs.txt", "y"), z.writestr("ok.txt", "fine")
    out, unsafe = kit.extract_all(d / "evil.zip")
    assert unsafe == 1 and out == d / "evil" and sorted(p.name for p in out.iterdir()) == ["abs.txt", "ok.txt"]
    assert not (tmp_path / "evil.txt").exists()


@needs_bsdtar
def test_damaged(tree, tmp_path):
    z = kit.make_zip([tree], tmp_path / "a.zip")
    (tmp_path / "half.zip").write_bytes(z.read_bytes()[:150])
    (tmp_path / "empty.zip").touch()
    for n in ("half.zip", "empty.zip"):
        with pytest.raises(kit.Problem):
            kit.extract_all(tmp_path / n)


def test_one_packed_file(tmp_path):
    p = tmp_path / "note.txt.gz"
    p.write_bytes(gzip.compress(b"plain words\n"))
    assert [i["name"] for i in kit.list_archive(p)] == ["note.txt"]
    assert kit.extract_all(p)[0].read_text() == "plain words\n"
    p.write_bytes(p.read_bytes()[:-9])
    with pytest.raises(kit.Problem):
        kit.extract_all(p)
    assert sorted(x.name for x in tmp_path.iterdir()) == ["note.txt", "note.txt.gz"]


@pytest.mark.parametrize("value, fmt, out", [
    (46000, "yyyy-mm-dd", "2025-12-09"), (0.256, "0.0%", "25.6%"), (-5, "#,##0;(#,##0)", "(5)"), (1500, "[$₹-4009] #,##0", "₹ 1,500"), (0.5, "h:mm AM/PM", "12:00 PM"),
    (1.5, "[h]:mm:ss", "36:00:00"), (7, "000", "007"), (3.10, "0.##", "3.1"), (1234567, '0.0,,"M"', "1.2M"), (0, '0;-0;"-"', "-"), (1 / 3, "General", "0.3333333333"), (12.5, '"$"#,##0.00', "$12.50"),
    (1, "yyyy-mm-dd", "1900-01-01"), (61, "yyyy-mm-dd", "1900-03-01")])
def test_numbers_look_like_in_excel(value, fmt, out):
    assert kit.show_number(value, fmt) == out


def test_csv_keeps_its_shape(tmp_path):
    p = tmp_path / "a.csv"
    raw = "\ufeffname;note\r\nAsha;\"a;b\"\r\nरवि;\r\n".encode()
    p.write_bytes(raw)
    t = kit.Table(p)
    assert t.sep == ";" and t.sheet.rows[1] == ["Asha", "a;b"]
    kit.save_text(p, t.text(), t.encoding)
    assert p.read_bytes() == raw


def test_text_keeps_its_shape(tmp_path):
    p = tmp_path / "a.txt"
    p.write_bytes(b"caf\xe9\r\ntwo\r\n")
    p.chmod(0o640)
    link = tmp_path / "link.txt"
    link.symlink_to(p)
    t = kit.Text(link)
    assert (t.encoding, t.newline, t.locked) == ("latin-1", "\r\n", "")
    kit.save_text(link, t.text + "x", t.encoding, t.newline)
    assert p.read_bytes() == b"caf\xe9\r\ntwo\r\nx" and link.is_symlink() and p.stat().st_mode & 0o777 == 0o640
    assert kit.save_text(p, "₹", "latin-1") == "utf-8" and p.read_text() == "₹"
    p.write_text("x" * 50_000)
    assert kit.Text(p).locked


def test_broken_office_files_say_so(tmp_path):
    p = tmp_path / "a.xlsx"
    p.write_bytes(b"not a zip")
    with pytest.raises(kit.Problem):
        kit.read_sheets(p)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("xl/workbook.xml", "<broken")
    with pytest.raises(kit.Problem):
        kit.read_sheets(p)
