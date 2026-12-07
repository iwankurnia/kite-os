"""Light from the front camera (kiteshell/camlight.py): finding the camera,
reading v4l2-ctl's controls and the exposure arithmetic. No camera needed."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell"))

from kiteshell import camlight as cl  # noqa: E402


def fake_v4l(tmp_path, nodes):
    for node, (name, index) in nodes.items():
        folder = tmp_path / "class" / "video4linux" / node
        folder.mkdir(parents=True)
        (folder / "name").write_text(name + "\n")
        (folder / "index").write_text("%d\n" % index)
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
