"""Encrypted notebooks (kitenotes.crypt + model): nothing readable on disk,
merging without the password, pictures and PDFs sealed, password changes."""
import json
import os
import subprocess
import sys

import cairo

from kitenotes import crypt, export, model, render, search

SECRET = "the quick brown fox"


def stroke(sid, x=0, t=1):
    return {"id": sid, "type": "stroke", "tool": "pen", "colour": "#c62828", "width": 50,
            "points": [x, 0, 128, x + 1234, 5678, 200], "t": t}


def text(sid, words, t=1):
    return {"id": sid, "type": "text", "x": 1000, "y": 2000, "w": 9000, "text": words, "size": 140,
            "bold": False, "colour": "#1b1b1f", "t": t}


def png_bytes(tmp):
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 40, 20)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.1, 0.6, 0.2)
    cr.paint()
    path = os.path.join(tmp, "pic.png")
    surface.write_to_png(path)
    return open(path, "rb").read()


def pdf_file(tmp):
    path = os.path.join(tmp, "doc.pdf")
    surface = cairo.PDFSurface(path, 300, 400)
    cr = cairo.Context(surface)
    cr.show_text("hello pdf")
    surface.finish()
    return path


def folder_text(path):
    out = []
    for root, _dirs, files in os.walk(path):
        for name in files:
            with open(os.path.join(root, name), "rb") as f:
                out.append(f.read())
    return b"\n".join(out)


def test_new_encrypted_notebook_keeps_nothing_readable(tmp):
    nb = model.create(tmp, "Diary of secrets", password="hunter2!")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [stroke("s1", 4321), text("t1", SECRET)]
    nb.save_page(pid)
    nb.save_notebook()
    raw = folder_text(nb.path)
    assert b"Diary" not in raw and SECRET.encode() not in raw and b"4321" not in raw and b"c62828" not in raw
    stored = json.loads(open(nb.page_path(pid), encoding="utf-8").read())["items"]
    assert {tuple(sorted(i)) for i in stored} == {("enc", "id", "t", "type")}

    again = model.open_notebook(nb.path)
    assert again.locked and again.title == "Locked notebook"
    try:
        again.unlock("wrong")
    except crypt.WrongPassword:
        pass
    else:
        raise AssertionError("a wrong password must not open it")
    again.unlock("hunter2!")
    assert again.title == "Diary of secrets"
    items = again.page(pid)["items"]
    assert items[0]["points"][0] == 4321 and items[1]["text"] == SECRET


def test_unchanged_items_keep_their_ciphertext(tmp):
    nb = model.create(tmp, "Stable", password="pw")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [stroke("a"), stroke("b", 500)]
    nb.save_page(pid)
    before = json.loads(open(nb.page_path(pid)).read())["items"]
    nb2 = model.open_notebook(nb.path)
    nb2.unlock("pw")
    page = nb2.page(pid)
    page["items"] = page["items"] + [stroke("c", 900)]
    nb2.save_page(pid)
    after = json.loads(open(nb2.page_path(pid)).read())["items"]
    assert after[0]["enc"] == before[0]["enc"] and after[1]["enc"] == before[1]["enc"]
    assert len(after) == 3


def test_merge_needs_no_password(tmp):
    nb = model.create(tmp, "Shared", password="pw")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [stroke("a")]
    nb.save_page(pid)
    base = open(nb.page_path(pid)).read()
    nb.page(pid)["items"] = [stroke("a"), stroke("ours", 100)]
    nb.save_page(pid)
    ours = open(nb.page_path(pid)).read()
    nb.page(pid)["items"] = [stroke("a"), stroke("theirs", 200)]
    nb.save_page(pid)
    theirs = open(nb.page_path(pid)).read()
    merged = model.merge_texts(base, ours, theirs)       # no key anywhere here
    with open(nb.page_path(pid), "w") as f:
        f.write(merged)
    check = model.open_notebook(nb.path)
    check.unlock("pw")
    assert [i["id"] for i in check.page(pid)["items"]] == ["a", "ours", "theirs"]
    assert check.page(pid)["items"][2]["points"][0] == 200


def test_text_changed_on_both_keeps_both_while_locked(tmp):
    nb = model.create(tmp, "Both", password="pw")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [text("t", "hello", t=1)]
    nb.save_page(pid)
    base = open(nb.page_path(pid)).read()
    nb.page(pid)["items"] = [text("t", "hello world", t=5)]
    nb.save_page(pid)
    ours = open(nb.page_path(pid)).read()
    nb.page(pid)["items"] = [text("t", "hello there", t=9)]
    nb.save_page(pid)
    theirs = open(nb.page_path(pid)).read()
    with open(nb.page_path(pid), "w") as f:
        f.write(model.merge_texts(base, ours, theirs))
    check = model.open_notebook(nb.path)
    check.unlock("pw")
    assert sorted(i["text"] for i in check.page(pid)["items"]) == ["hello there", "hello world"]


def test_merge_driver_runs_without_a_password(tmp):
    nb = model.create(tmp, "Driver", password="pw")
    pid = nb.page_ids[0]
    files = []
    for items in ([stroke("a")], [stroke("a"), stroke("b")], [stroke("a"), stroke("c")]):
        nb.page(pid)["items"] = items
        nb.save_page(pid)
        path = os.path.join(tmp, "v%d.json" % len(files))
        with open(path, "w") as f:
            f.write(open(nb.page_path(pid)).read())
        files.append(path)
    driver = os.path.join(os.path.dirname(os.path.dirname(crypt.__file__)), "kite-notes-merge")
    result = subprocess.run([sys.executable, driver, files[0], files[1], files[2]], capture_output=True)
    assert result.returncode == 0, result.stderr
    merged = json.loads(open(files[1]).read())
    assert [i["id"] for i in merged["items"]] == ["a", "b", "c"] and all("enc" in i for i in merged["items"])


def test_encrypt_existing_notebook_seals_pictures_and_pdfs(tmp):
    from kitenotes import pdfimport
    nb = pdfimport.import_pdf(tmp, pdf_file(tmp), title="Plain first")
    pid = nb.page_ids[0]
    pic = nb.add_asset(png_bytes(tmp), "png")
    nb.page(pid)["items"] = [{"id": "img", "type": "image", "asset": pic, "x": 0, "y": 0, "w": 4000, "h": 2000, "t": 1},
                             text("t1", SECRET)]
    nb.save_page(pid)
    old_assets = set(os.listdir(os.path.join(nb.path, "assets")))
    nb.encrypt("pw")
    assets = os.listdir(os.path.join(nb.path, "assets"))
    assert assets and all(a.endswith(".enc") for a in assets) and not (set(assets) & old_assets)
    assert SECRET.encode() not in folder_text(nb.path) and b"hello pdf" not in folder_text(nb.path)
    assert b"%PDF" not in folder_text(nb.path)
    locked = model.open_notebook(nb.path)
    assert locked.title == "Locked notebook"
    locked.unlock("pw")
    assert locked.title == "Plain first"
    render.forget_caches()
    image = [i for i in locked.page(pid)["items"] if i["type"] == "image"][0]
    assert render.pixbuf(locked.asset_path(image["asset"]), lambda: locked.asset_bytes(image["asset"])).get_width() == 40
    bg = locked.page(pid)["background"]["pdf"]
    assert render.pdf_document(locked.asset_path(bg), lambda: locked.asset_bytes(bg)).get_n_pages() == 1
    out = os.path.join(tmp, "out.pdf")
    export.export_pdf(locked, locked.page_ids, out)
    assert os.path.getsize(out) > 500


def test_change_password_and_remove_it(tmp):
    nb = model.create(tmp, "Moves", password="old")
    pid = nb.page_ids[0]
    pic = nb.add_asset(png_bytes(tmp), "png")
    nb.page(pid)["items"] = [stroke("a", 77), {"id": "img", "type": "image", "asset": pic, "x": 0, "y": 0,
                                              "w": 10, "h": 10, "t": 1}]
    nb.save_page(pid)
    nb.change_password("new")
    reopened = model.open_notebook(nb.path)
    for wrong in ("old",):
        try:
            reopened.unlock(wrong)
        except crypt.WrongPassword:
            pass
        else:
            raise AssertionError("the old password must stop working")
    reopened.unlock("new")
    assert reopened.page(pid)["items"][0]["points"][0] == 77
    img = reopened.page(pid)["items"][1]["asset"]
    assert reopened.asset_bytes(img)[:4] == b"\x89PNG"
    assert len(os.listdir(os.path.join(nb.path, "assets"))) == 1       # the old sealed file went
    reopened.decrypt()
    plain = model.open_notebook(nb.path)
    assert not plain.encrypted and plain.title == "Moves"
    assert plain.page(pid)["items"][0]["points"][0] == 77
    assert plain.asset_bytes(plain.page(pid)["items"][1]["asset"])[:4] == b"\x89PNG"


def test_search_skips_locked_notebooks(tmp):
    nb = model.create(tmp, "Hidden", password="pw")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [text("t", "find the treasure")]
    nb.save_page(pid)
    open_nb = model.create(tmp, "Open")
    open_nb.page(open_nb.page_ids[0])["items"] = [text("u", "treasure map")]
    open_nb.save_page(open_nb.page_ids[0])
    assert [r["title"] for r in search.search(tmp, "treasure")] == ["Open"]
    assert search.search(tmp, "Hidden") == []
    key = model.open_notebook(nb.path).unlock("pw")
    titles = sorted(r["title"] for r in search.search(tmp, "treasure", keys={nb.id: key}))
    assert titles == ["Hidden", "Open"]


def _fail_on_second_page(nb):
    """Make the second page write fail (a full disk), once."""
    calls = {"n": 0}
    real = nb.save_page

    def save_page(pid):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError(28, "No space left on device")
        return real(pid)
    nb.save_page = save_page


def test_encrypt_interrupted_still_opens_with_the_password(tmp):
    nb = model.create(tmp, "Half way")
    first = nb.page_ids[0]
    second = nb.add_page()
    nb.page(first)["items"] = [stroke("a", 11)]
    nb.page(second)["items"] = [stroke("b", 22)]
    nb.save_page(first)
    nb.save_page(second)
    _fail_on_second_page(nb)
    try:
        nb.encrypt("pw-half-way")
    except OSError:
        pass
    again = model.open_notebook(nb.path)
    assert again.encrypted
    again.unlock("pw-half-way")
    assert again.title == "Half way"
    assert again.page(first)["items"][0]["points"][0] == 11 and again.page(second)["items"][0]["points"][0] == 22


def test_password_change_interrupted_opens_with_the_new_password(tmp):
    nb = model.create(tmp, "Changing", password="old-password")
    first = nb.page_ids[0]
    second = nb.add_page()
    pic = nb.add_asset(png_bytes(tmp), "png")
    nb.page(first)["items"] = [stroke("a", 11), {"id": "img", "type": "image", "asset": pic, "x": 0, "y": 0,
                                                "w": 10, "h": 10, "t": 1}]
    nb.page(second)["items"] = [stroke("b", 22)]
    nb.save_page(first)
    nb.save_page(second)
    _fail_on_second_page(nb)
    try:
        nb.change_password("new-password")
    except OSError:
        pass
    again = model.open_notebook(nb.path)
    try:
        again.unlock("old-password")
    except crypt.WrongPassword:
        pass
    else:
        raise AssertionError("the old password must not open it")
    again.unlock("new-password")
    assert again.title == "Changing"
    assert again.page(first)["items"][0]["points"][0] == 11 and again.page(second)["items"][0]["points"][0] == 22
    for item in again.page(first)["items"]:
        if item["type"] == "image":
            assert again.asset_bytes(item["asset"])[:4] == b"\x89PNG"
    # the next complete change finishes cleanly and drops the old key
    again.change_password("third-password")
    final = model.open_notebook(nb.path)
    assert "previous" not in final.data["encryption"]
    final.unlock("third-password")
    assert final.page(second)["items"][0]["points"][0] == 22


def test_a_key_that_no_longer_fits_is_refused(tmp):
    nb = model.create(tmp, "Moved on", password="first-pw")
    key = nb.codec.key
    other = model.open_notebook(nb.path)       # the other computer changes the password
    other.unlock("first-pw")
    other.change_password("second-pw")
    here = model.open_notebook(nb.path)
    assert not here.key_fits(key)
    try:
        here.use_key(key)
    except crypt.WrongPassword:
        pass
    else:
        raise AssertionError("a stale key must not be used")
    # removed on the other computer: saving here writes plain items, never "enc" ones without settings
    other.decrypt()
    plain = model.open_notebook(nb.path)
    plain.codec = crypt.ItemCodec(key, plain.id)
    pid = plain.page_ids[0]
    plain.page(pid)["items"] = [stroke("z", 5)]
    plain.save_page(pid)
    assert '"enc"' not in open(plain.page_path(pid)).read()


def test_same_picture_on_two_computers_is_the_same_file(tmp):
    nb = model.create(tmp, "Pictures", password="pw-pictures")
    data = png_bytes(tmp)
    a = nb.add_asset(data, "png")
    first = open(nb.asset_path(a), "rb").read()
    os.unlink(nb.asset_path(a))
    b = nb.add_asset(data, "png")
    assert a == b and open(nb.asset_path(b), "rb").read() == first


def test_swapped_ciphertext_does_not_open(tmp):
    nb = model.create(tmp, "Bound", password="pw-bound")
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [stroke("s", 1), text("t", SECRET)]
    nb.save_page(pid)
    page = json.loads(open(nb.page_path(pid)).read())
    page["items"][0]["enc"], page["items"][1]["enc"] = page["items"][1]["enc"], page["items"][0]["enc"]
    with open(nb.page_path(pid), "w") as f:
        f.write(model.dumps_page(page))
    again = model.open_notebook(nb.path)
    again.unlock("pw-bound")
    items = again.page(pid)["items"]
    assert all("enc" in i for i in items)      # kept as stored, not decoded into the wrong kind
