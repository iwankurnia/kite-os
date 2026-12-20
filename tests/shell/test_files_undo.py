"""KiteOS Files: Undo (kitefiles.undo, audit A4-8) and names cut for the
icon grid (kitefiles.names.short_name, audit A4-21)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..",
                                "packages", "kite-shell", "usr", "lib", "kite", "apps"))
from kitefiles import engine, names, trash, undo  # noqa: E402


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return tmp_path


def test_undo_rename(home):
    old = write(str(home / "a.txt"))
    new = str(home / "b.txt")
    engine.rename_noreplace(old, new)
    back, failed = undo.Record("rename", [(old, new)]).reverse()
    assert back == [old] and not failed and os.path.exists(old) and not os.path.exists(new)


def test_undo_trash_puts_it_back(home):
    path = write(str(home / "Docs" / "report.txt"), b"hello")
    item = trash.trash(path)
    assert not os.path.exists(path)
    record = undo.Record("trash", [item])
    assert record.label() == "Undo delete"
    back, failed = record.reverse()
    assert back == [path] and not failed
    with open(path, "rb") as f:
        assert f.read() == b"hello"
    assert not os.path.exists(item.info)


def test_undo_move_and_name_taken_meanwhile(home):
    src = write(str(home / "a" / "x.txt"), b"1")
    os.makedirs(str(home / "b"))
    res = engine.Job("move", [src], str(home / "b")).run()
    assert res.pairs == [(src, str(home / "b" / "x.txt"))]
    write(src, b"new one")                      # something took the old name
    back, failed = undo.Record("move", res.pairs).reverse()
    assert not failed and back == [str(home / "a" / "x (2).txt")]
    with open(src, "rb") as f:
        assert f.read() == b"new one"


def test_undo_copy_sends_the_copy_to_the_trash(home):
    src = write(str(home / "a" / "x.txt"))
    os.makedirs(str(home / "b"))
    res = engine.Job("copy", [src], str(home / "b")).run()
    copy = res.pairs[0][1]
    back, failed = undo.Record("copy", res.pairs).reverse()
    assert not failed and back == [] and not os.path.exists(copy) and os.path.exists(src)
    assert [i.original for i in trash.home_trash().items()] == [copy]


def test_undo_reports_what_is_gone(home):
    back, failed = undo.Record("rename", [(str(home / "a"), str(home / "gone"))]).reverse()
    assert back == [] and failed and failed[0][0] == str(home / "gone")
    assert not undo.Record("copy", [])
    with pytest.raises(ValueError):
        undo.Record("explode", [])


def test_short_name_counts_wide_characters():
    assert names.columns("abc") == 3 and names.columns("内置") == 4
    latin = "Laporan_Keuangan_Triwulan_Ketiga_Tahun_2026_versi_akhir.pdf"
    cut = names.short_name(latin, 42)
    assert cut.endswith(".pdf") and "…" in cut and names.columns(cut) <= 42
    chinese = "这是一个非常长的中文文件名用于测试图标视图中的截断方式是否正确处理宽字符.txt"
    cut = names.short_name(chinese, 42)
    assert names.columns(cut) <= 42 and cut.endswith(".txt")
    assert names.short_name("short.txt", 42) == "short.txt"
