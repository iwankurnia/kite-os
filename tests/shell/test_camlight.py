"""Light from the front camera (kiteshell/camlight.py): finding the camera,
reading v4l2-ctl's controls and the exposure arithmetic. No camera needed."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell"))

from kiteshell import camlight as cl  # noqa: E402


def fake_v4l(tmp_path, nodes, usb=None):
    """NODES: {videoN: (name, index)}; USB: {videoN: {"panel": .., "removable": ..}},
    laid out like UVC: video4linux/videoN/device = the interface, its parent
    the USB device (removable there, physical_location on both)."""
    for node, (name, index) in nodes.items():
        folder = tmp_path / "class" / "video4linux" / node
        folder.mkdir(parents=True)
        (folder / "name").write_text(name + "\n")
        (folder / "index").write_text("%d\n" % index)
        attrs = (usb or {}).get(node)
        if attrs:
            device = tmp_path / "usb" / node
            iface = device / "iface"
            (iface / "physical_location").mkdir(parents=True)
            (iface / "physical_location" / "panel").write_text(attrs.get("panel", "unknown") + "\n")
            (device / "removable").write_text(attrs.get("removable", "fixed") + "\n")
            (folder / "device").symlink_to(iface)
    return str(tmp_path)


def test_no_camera(tmp_path):
    assert cl.find_camera(str(tmp_path)) is None


def test_first_colour_camera_skips_metadata_and_infrared(tmp_path):
    root = fake_v4l(tmp_path, {"video0": ("Integrated IR Camera", 0), "video1": ("Integrated IR Camera", 1),
                               "video2": ("Integrated Camera: Integrated C", 0),
                               "video3": ("Integrated Camera: Integrated C", 1)})
    assert cl.find_camera(root) == "/dev/video2"


def test_numeric_order(tmp_path):
    root = fake_v4l(tmp_path, {"video10": ("USB Camera", 0), "video2": ("HD Webcam", 0)})
    assert cl.find_camera(root) == "/dev/video2"


def test_infrared_words_only_as_words():
    assert cl.IR_WORDS.search("Integrated IR Camera")
    assert cl.IR_WORDS.search("Infrared camera")
    assert not cl.IR_WORDS.search("Chicony HD Webcam: Mirror")


CTRLS = """
User Controls

                     brightness 0x00980900 (int)    : min=-64 max=64 step=1 default=0 value=0
                           gain 0x00980913 (int)    : min=0 max=100 step=1 default=0 value=0

Camera Controls

                  auto_exposure 0x009a0901 (menu)   : min=0 max=3 default=3 value=3 (Aperture Priority Mode)
         exposure_time_absolute 0x009a0902 (int)    : min=3 max=2047 step=1 default=250 value=166 flags=inactive
"""


def test_parse_ctrls():
    ctrls = cl.parse_ctrls(CTRLS)
    assert ctrls["auto_exposure"]["value"] == 3
    assert ctrls["exposure_time_absolute"] == {"min": 3, "max": 2047, "step": 1, "default": 250, "value": 166}
    assert ctrls["brightness"]["min"] == -64


def test_luma_mean_reads_every_other_byte():
    assert cl.luma_mean(bytes([100, 0, 200, 255])) == 150.0


def test_light_value_doubles_with_light():
    a = cl.light_value(110, 166)
    assert abs(cl.light_value(110, 83) - a - 1.0) < 0.02      # half the exposure, same picture
    assert abs(cl.light_value(220, 166) - a - 1.0) < 0.02     # twice as bright a picture


def test_next_exposure_aims_and_stays_in_range():
    assert cl.next_exposure(100, 55, 3, 2047) == 200
    assert cl.next_exposure(100, 1, 3, 2047) == 800          # at most 8 times
    assert cl.next_exposure(2000, 10, 3, 2047) == 2047
    assert cl.next_exposure(5, 250, 3, 2047) == 3


def test_measure_puts_exposure_back_before_auto(monkeypatch):
    # A UVC driver ignores an exposure written while auto exposure is on
    # (flags=inactive), so the saved exposure must go back first (seen on
    # the Fujitsu's two cameras, 2026-12-07).
    calls = []

    class Done:
        returncode, stdout = 0, CTRLS

    monkeypatch.setattr(cl, "run", lambda args, binary=False: Done())
    monkeypatch.setattr(cl, "grab", lambda dev, skip: bytes([110, 128]) * 8)
    monkeypatch.setattr(cl, "set_ctrl", lambda dev, name, value: calls.append((name, value)))
    cl.measure("/dev/video0")
    assert calls[-2:] == [("exposure_time_absolute", 166), ("auto_exposure", 3)]


FUJITSU = {"video0": ("FJ 5M Camera: FJ 5M Camera", 0), "video1": ("FJ 5M Camera: FJ 5M Camera", 1),
           "video2": ("FJ Camera: FJ Camera", 0), "video3": ("FJ Camera: FJ Camera", 1)}
FUJITSU_PIXELS = {"/dev/video0": 1920 * 1440, "/dev/video2": 1280 * 720}


def test_tablet_rear_camera_loses_on_resolution(tmp_path):
    # Fujitsu FARQ27011: both built in, panel unknown, names say nothing.
    root = fake_v4l(tmp_path, FUJITSU, {"video0": {}, "video2": {}})
    assert cl.find_camera(root, pixels=FUJITSU_PIXELS.get) == "/dev/video2"


def test_front_and_rear_names(tmp_path):
    root = fake_v4l(tmp_path, {"video0": ("Microsoft Camera Rear", 0), "video2": ("Microsoft Camera Front", 0)})
    assert cl.find_camera(root, pixels=lambda dev: 1 / 0) == "/dev/video2"   # no v4l2-ctl needed


def test_panel_location_says_which_way(tmp_path):
    root = fake_v4l(tmp_path, {"video0": ("Camera A", 0), "video2": ("Camera B", 0)},
                    {"video0": {"panel": "back"}, "video2": {"panel": "front"}})
    assert cl.find_camera(root, pixels=lambda dev: 1 / 0) == "/dev/video2"


def test_built_in_before_plugged_in(tmp_path):
    root = fake_v4l(tmp_path, {"video0": ("USB Webcam", 0), "video2": ("Integrated Camera", 0)},
                    {"video0": {"removable": "removable"}, "video2": {"removable": "fixed"}})
    assert cl.find_camera(root, pixels=lambda dev: 1 / 0) == "/dev/video2"


def test_unknown_size_counts_last_and_ties_keep_node_order(tmp_path):
    root = fake_v4l(tmp_path, {"video0": ("Camera A", 0), "video2": ("Camera B", 0)})
    assert cl.find_camera(root, pixels=lambda dev: 0 if dev == "/dev/video0" else 640 * 480) == "/dev/video2"
    assert cl.find_camera(root, pixels=lambda dev: 640 * 480) == "/dev/video0"


def test_any_camera_never_runs_v4l2_ctl(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, "run", lambda *a, **k: 1 / 0)
    assert cl.any_camera(fake_v4l(tmp_path, FUJITSU))
    assert not cl.any_camera(str(tmp_path / "none"))


def test_max_pixels_reads_the_largest_size(monkeypatch):
    class Out:
        stdout = "\tSize: Discrete 640x480\n\tSize: Discrete 1920x1440\n\tSize: Discrete 1280x720\n"
    monkeypatch.setattr(cl, "run", lambda *a, **k: Out())
    assert cl.max_pixels("/dev/video0") == 1920 * 1440


def test_named_cameras_and_a_chosen_one(tmp_path):
    root = fake_v4l(tmp_path, dict(FUJITSU, video4=("FJ Camera: FJ Camera", 0)))
    assert cl.named_cameras(root) == [("FJ 5M Camera", "/dev/video0"), ("FJ Camera", "/dev/video2"),
                                      ("FJ Camera 2", "/dev/video4")]
    assert cl.find_camera(root, name="FJ 5M Camera") == "/dev/video0"
    assert cl.find_camera(root, name="FJ Camera 2") == "/dev/video4"
    # gone: the one that faces the user
    assert cl.find_camera(root, pixels=FUJITSU_PIXELS.get, name="Gone") == "/dev/video2"
    assert cl.camera_name("", "video7") == "video7"
