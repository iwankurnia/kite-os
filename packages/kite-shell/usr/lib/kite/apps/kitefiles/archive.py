"""Archives through bsdtar (libarchive-tools): list, extract, compress. No
GTK: tested by tests/shell/test_files_archive.py.

Extracting goes into a hidden temporary folder beside the target first and
is moved into place at the end, so a failed or cancelled extraction leaves
nothing half-made under a real name. "Extract here" puts a single top-level
item straight in the folder and wraps several in a folder named after the
archive, as people expect.
"""
import os
import shutil
import subprocess

from . import engine, names

BSDTAR = "bsdtar"

# What bsdtar can read (by file name; the MIME list is for the menus).
EXTENSIONS = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar.zst",
              ".7z", ".rar", ".iso", ".cpio", ".jar", ".gz", ".bz2", ".xz", ".cab", ".lzh", ".ar", ".deb")
MIME_TYPES = ("application/zip", "application/x-tar", "application/x-compressed-tar",
              "application/x-bzip-compressed-tar", "application/x-xz-compressed-tar",
              "application/x-zstd-compressed-tar", "application/x-7z-compressed",
              "application/vnd.rar", "application/x-rar", "application/x-rar-compressed",
              "application/x-cd-image", "application/x-iso9660-image", "application/java-archive",
              "application/x-cpio", "application/vnd.debian.binary-package", "application/gzip",
              "application/x-bzip2", "application/x-xz", "application/vnd.ms-cab-compressed")

FORMATS = (("zip", ".zip", "Zip (opens everywhere)"), ("tar.gz", ".tar.gz", "Tar, gzip (Linux)"))


def available():
    return shutil.which(BSDTAR) is not None


def is_archive(name, content_type=None):
    low = name.lower()
    if content_type and content_type in MIME_TYPES:
        return True
    return any(low.endswith(ext) for ext in EXTENSIONS)


def archive_stem(name):
    stem, _ext = names.split_ext(name)
    for ext in (".tgz", ".tbz2", ".txz"):
        if name.lower().endswith(ext):
            return name[:-len(ext)]
    return stem


def list_command(path):
    return [BSDTAR, "-tf", path]


def list_entries(path, timeout=60):
    """The names inside the archive (folders end with /)."""
    out = subprocess.run(list_command(path), capture_output=True, timeout=timeout)
    if out.returncode != 0:
        raise OSError(out.stderr.decode("utf-8", "replace").strip() or "This archive could not be read.")
    return [l for l in out.stdout.decode("utf-8", "surrogateescape").splitlines() if l]


def top_level(entries):
    """The distinct first parts of the entry names."""
    tops = []
    for e in entries:
        e = e.lstrip("./") if e.startswith("./") else e.lstrip("/")
        if not e:
            continue
        first = e.split("/", 1)[0]
        if first and first not in tops:
            tops.append(first)
    return tops


def extract_command(path, into):
    # --no-same-owner: files are the person's; -o-less defaults keep paths
    # inside INTO (bsdtar refuses '..' and absolute paths unless -P is given).
    return [BSDTAR, "-xf", path, "-C", into, "--no-same-owner"]


def run_cancellable(cmd, cancel=None, poll=0.2):
    """Run CMD; kill it if CANCEL is set. Returns (code, stderr)."""
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    while True:
        try:
            _out, err = proc.communicate(timeout=poll)
            return proc.returncode, err.decode("utf-8", "replace").strip()
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.communicate()
                raise engine.Cancelled()


def extract(path, folder, wrap=None, cancel=None):
    """Extract PATH into FOLDER; returns the new top-level path.
    WRAP True: always into a new folder named after the archive; False: the
    contents straight in FOLDER (clashes get free names); None: wrap only
    when there is more than one top-level item."""
    stage = engine.temp_name(folder, archive_stem(os.path.basename(path)))
    os.mkdir(stage, 0o700)
    try:
        code, err = run_cancellable(extract_command(path, stage), cancel)
        if code != 0:
            raise OSError(err or "This archive could not be extracted.")
        inside = sorted(os.listdir(stage))
        if wrap is None:
            wrap = len(inside) != 1
        if wrap or not inside:
            name = names.free_name(archive_stem(os.path.basename(path)),
                                   lambda n: os.path.lexists(os.path.join(folder, n)), is_dir=True)
            target = os.path.join(folder, name)
            os.chmod(stage, 0o755)
            engine.rename_noreplace(stage, target)
            stage = None
            return target
        first = None
        for item in inside:
            name = names.free_name(item, lambda n: os.path.lexists(os.path.join(folder, n)),
                                   is_dir=os.path.isdir(os.path.join(stage, item)))
            target = os.path.join(folder, name)
            engine.rename_noreplace(os.path.join(stage, item), target)
            first = first or target
        return first
    finally:
        if stage is not None and os.path.lexists(stage):
            engine.remove_tree(stage)


def compress_command(out_path, folder, members, fmt):
    """bsdtar writing OUT_PATH from MEMBERS (names relative to FOLDER)."""
    if fmt == "zip":
        flags = ["--format", "zip"]
    elif fmt == "tar.gz":
        flags = ["--format", "pax", "--gzip"]
    else:
        raise ValueError(fmt)
    return [BSDTAR, "-cf", out_path] + flags + ["-C", folder, "--"] + list(members)


def compress(paths, out_path, fmt="zip", cancel=None):
    """Make the archive OUT_PATH (written under a temporary name, renamed
    when complete; never overwrites). All PATHS must be in one folder."""
    folder = os.path.dirname(os.path.abspath(paths[0]))
    members = [os.path.basename(os.path.abspath(p)) for p in paths]
    if any(os.path.dirname(os.path.abspath(p)) != folder for p in paths):
        raise ValueError("All items must be in one folder.")
    out_dir = os.path.dirname(os.path.abspath(out_path))
    tmp = engine.temp_name(out_dir, os.path.basename(out_path))
    try:
        code, err = run_cancellable(compress_command(tmp, folder, members, fmt), cancel)
        if code != 0:
            raise OSError(err or "The archive could not be made.")
        try:
            engine.place_noreplace(tmp, out_path)
            return out_path
        except FileExistsError:
            name = names.free_name(os.path.basename(out_path),
                                   lambda n: os.path.lexists(os.path.join(out_dir, n)))
            target = os.path.join(out_dir, name)
            engine.place_noreplace(tmp, target)
            return target
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)


def default_archive_name(paths, fmt="zip"):
    ext = dict((f, e) for f, e, _l in FORMATS)[fmt]
    if len(paths) == 1:
        base = os.path.basename(os.path.abspath(paths[0]))
        stem = base if os.path.isdir(paths[0]) else names.split_ext(base)[0]
    else:
        stem = os.path.basename(os.path.dirname(os.path.abspath(paths[0]))) or "Archive"
    return stem + ext
