"""kitemachines.files: folder listings from find and stat (GNU's and BusyBox's words), a container's
tar as a tree, saving to this computer without leaving the folder."""
import io
import os
import tarfile

from kitemachines import engine, files


def test_listing_of_both_stats():
    busybox = ("\x01a1ff 10 5 root:root //li nk -> /etc/hosts\n\x0181a4 3 5 root:root /tmp/./new\nline\n"
               "\x0141ed 4096 5 root:root /tmp/./d -> e\n").encode()
    said = {e["name"]: e for e in files.parse_listing(busybox, "/tmp")}
    assert set(said) == {"li nk", "new\nline", "d -> e"}
    assert said["li nk"]["target"] == "/etc/hosts" and said["li nk"]["path"] == "/tmp/li nk"
    assert said["d -> e"]["kind"] == "folder" and said["new\nline"]["mode"] == "-rw-r--r--"
    gnu = ("\x01a1ff 10 5 root:root '/etc/a b' -> '/x y'\n\x0181a4 3 5 u:g \"/etc/./it's\"\n"
           "\x0181a4 3 5 u:g '/etc/./new'$'\\n''line'\n\x01bad line\n").encode()
    said = {e["name"]: e for e in files.parse_listing(gnu, "/etc")}
    assert set(said) == {"a b", "it's", "new\nline"}, said
    assert said["a b"]["target"] == "/x y"


def tar_of(*members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            info.type = kind
            info.size = len(data) if kind == tarfile.REGTYPE else 0
            info.linkname = data.decode() if kind == tarfile.SYMTYPE else ""
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def test_tree_of_a_whole_container_and_of_a_volume():
    data = tar_of(("/", tarfile.DIRTYPE, b""), ("/etc", tarfile.DIRTYPE, b""), ("/etc/hosts", tarfile.REGTYPE, b"abc"))
    tree = files.tree_of(io.BytesIO(data))
    assert tree["/"]["etc"]["kind"] == "folder" and tree["/etc"]["hosts"]["size"] == 3
    data = tar_of(("volume", tarfile.DIRTYPE, b""), ("volume/a/b", tarfile.REGTYPE, b"x"))
    assert files.tree_of(io.BytesIO(data), "/volume")["/volume/a"]["b"]["path"] == "/volume/a/b"


class Stopped:
    """An engine with one stopped container: one tar, and what changed."""

    def __init__(self, data):
        self.data, self.asked, self.got = data, 0, []

    def archive_get(self, _ident, _path, take, box=None):
        self.asked += 1
        take(io.BytesIO(self.data))

    def archive_put(self, _ident, folder, tar, timeout=0):
        self.got.append((folder, tar if isinstance(tar, bytes) else tar.read()))

    def changes(self, _ident):
        return [{"Path": "/etc/hosts", "Kind": 0}, {"Path": "/etc/gone", "Kind": 2}, {"Path": "/etc/gone/in", "Kind": 2}]


def test_stopped_container_is_read_once_and_marked():
    client = Stopped(tar_of(("etc", tarfile.DIRTYPE, b""), ("etc/hosts", tarfile.REGTYPE, b"abc"), ("b", tarfile.REGTYPE, b"")))
    f = files.ContainerFiles(client, "x", False)
    assert [e["name"] for e in f.list("/")] == ["etc", "b"]
    assert [(e["name"], e["mark"]) for e in f.list("/etc")] == [("gone", "deleted"), ("hosts", "changed")]
    assert client.asked == 1
    for path in ("/nothing", "/b"):
        try:
            f.list(path)
            raise AssertionError(path)
        except engine.EngineError as e:
            assert e.status == 404
    try:
        f.delete("/etc")
        raise AssertionError("deleted in a stopped container")
    except engine.EngineError as e:
        assert "Start the container" in str(e)


def test_save_stays_in_its_folder_and_beside_what_is_there(tmp):
    evil = tar_of(("d", tarfile.DIRTYPE, b""), ("d/ok", tarfile.REGTYPE, b"1"), ("d/../../out", tarfile.REGTYPE, b"2"),
                  ("d/link", tarfile.SYMTYPE, b"/etc/passwd"))
    f = files.ContainerFiles(Stopped(evil), "x", False)
    target = os.path.join(tmp, "to")
    os.mkdir(target)
    assert os.path.basename(f.save("/d", target)) == "d"
    assert os.path.basename(f.save("/d", target)) == "d (2)"
    assert sorted(os.listdir(target)) == ["d", "d (2)"] and os.listdir(os.path.join(target, "d")) == ["ok"]
    assert not os.path.exists(os.path.join(tmp, "out"))
    assert files.free_name(target, "new.tar.gz").endswith("/new.tar.gz")


def test_put_belongs_to_root(tmp):
    path = os.path.join(tmp, "mine.txt")
    with open(path, "w", encoding="utf-8") as out:
        out.write("x")
    client = Stopped(b"")
    files.ContainerFiles(client, "x", False).put([path], "/srv")
    folder, data = client.got[0]
    member = tarfile.open(fileobj=io.BytesIO(data)).next()
    assert folder == "/srv" and member.name == "mine.txt" and member.uid == 0 and member.uname == "root"


def test_an_archive_that_was_cut_off_leaves_the_volume_alone(tmp):
    """It begins well; what is in the volume was deleted before the end was read."""
    whole = io.BytesIO()
    with tarfile.open(fileobj=whole, mode="w:gz") as tar:
        info = tarfile.TarInfo("big")
        info.size = 300000
        tar.addfile(info, io.BytesIO(os.urandom(300000)))
    path = os.path.join(tmp, "volume.tar.gz")
    with open(path, "wb") as out:
        out.write(whole.getvalue()[:150000])

    class Nobody:
        def __getattr__(self, name):
            raise AssertionError("the engine was asked: %s" % name)
    try:
        files.volume_import(Nobody(), "data", path)
        raise AssertionError("it was taken for whole")
    except engine.EngineError as e:
        assert "not an archive" in str(e)
