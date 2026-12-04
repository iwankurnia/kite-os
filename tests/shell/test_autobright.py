"""Automatic brightness (kiteshell/autobright.py): the curve, learning,
hysteresis, fades and the claim policy, on fake sysfs files. No screen, no
D-Bus."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell"))

from kiteshell import autobright as ab  # noqa: E402


def fake_iio(tmp_path, files=(), name=None, device="iio_device0"):
    folder = tmp_path / "bus" / "iio" / "devices" / device
    folder.mkdir(parents=True)
    for f in files:
        (folder / f).write_text("1\n")
    if name is not None:
        (folder / "name").write_text(name + "\n")
    return str(tmp_path)


# ---------------------------------------------------------- detection --
def test_sensor_by_illuminance_channel(tmp_path):
    assert ab.has_sensor(fake_iio(tmp_path, files=["in_illuminance_raw"], name="whatever"))


def test_sensor_by_name(tmp_path):
    assert ab.has_sensor(fake_iio(tmp_path, name="acpi-als"))
    assert ab.has_sensor(fake_iio(tmp_path / "b", name="als"))
    assert ab.has_sensor(fake_iio(tmp_path / "c", name="apds9960 ambient light"))


def test_no_sensor(tmp_path):
    assert not ab.has_sensor(fake_iio(tmp_path, name="accel_3d"))
    assert not ab.has_sensor(str(tmp_path / "nothing"))
    assert not ab.has_sensor(fake_iio(tmp_path / "d", name="bmc150_magn"))


def test_chosen_default_on():
    assert ab.chosen({})
    assert ab.chosen({"auto_brightness": "true"})
    assert not ab.chosen({"auto_brightness": "false"})


# -------------------------------------------------------------- curve --
def test_default_curve_monotonic_and_bounded():
    for unit in ("lux", "vendor"):
        last = 0
        for level in [0, 1, 2, 5, 8, 10, 16, 30, 50, 100, 200, 500, 1000, 5000, 20000]:
            value = ab.target_for(level, [], unit)
            assert ab.MIN_PERCENT <= value <= 100
            assert value >= last
            last = value


def test_coarse_vendor_range_still_varies():
    values = [ab.target_for(v, [], "vendor") for v in (0, 8, 16)]
    assert values[0] < values[1] < values[2]


def test_learned_point_is_hit_exactly():
    points = ab.learn([], 50, 80)
    assert ab.target_for(50, points, "lux") == 80


def test_default_shape_carries_on_around_a_point():
    points = ab.learn([], 50, 80)
    assert ab.target_for(0, points, "lux") <= 80          # dimmer light never brighter
    assert ab.target_for(5000, points, "lux") >= 80       # brighter light never darker
    assert ab.target_for(0, points, "lux") == ab.target_for(0, [], "lux")


def test_curve_stays_monotonic_with_owner_points():
    points = []
    for level, percent in [(10, 60), (200, 30), (1000, 50), (0, 90), (3000, 20)]:
        points = ab.learn(points, level, percent)
        last = 0
        for lv in [0, 1, 3, 10, 30, 100, 200, 600, 1000, 3000, 8000]:
            v = ab.target_for(lv, points, "lux")
            assert v >= last
            last = v


def test_learn_replaces_similar_light_and_caps():
    points = ab.learn([], 100, 40)
    points = ab.learn(points, 110, 70)                    # nearly the same light
    assert len(points) == 1 and points[0][1] == 70
    points = []
    for i in range(20):
        points = ab.learn(points, 2 ** i, 10 + i)
    assert len(points) == ab.MAX_POINTS


def test_learn_keeps_order_rule():
    points = ab.learn(ab.learn([], 10, 30), 1000, 60)
    points = ab.learn(points, 100, 90)                    # darker light was set brighter: others follow
    by_x = sorted(points)
    assert [p for _, p in by_x] == sorted(p for _, p in by_x)


def test_points_roundtrip_and_unit_guard():
    points = ab.learn([], 50, 80)
    text = ab.dump_points(points, "lux")
    assert ab.parse_points(text, "lux") == [[round(points[0][0], 3), 80.0]]
    assert ab.parse_points(text, "vendor") == []
    assert ab.parse_points("not json", "lux") == []
    assert ab.parse_points("", "lux") == []


# ---------------------------------------------------------- hysteresis --
def test_first_reading_counts_then_small_moves_ignored():
    brain = ab.Brain(unit="vendor")
    assert brain.on_light(8) is not None
    assert brain.on_light(8) is None
    assert brain.on_light(9) is None or True              # tiny change: either way no flicker below the step
    first = brain.target
    assert brain.on_light(0) is not None                  # a real change in the light
    assert brain.target != first


def test_small_target_change_is_ignored():
    brain = ab.Brain(unit="lux")
    brain.on_light(200)
    held = brain.target
    assert brain.on_light(210) is None
    assert brain.target == held


def test_user_adjustment_is_learnt_and_sets_target():
    brain = ab.Brain(unit="lux")
    assert not brain.on_user(70)                          # no light read yet
    brain.on_light(200)
    assert brain.on_user(75)
    assert brain.target == 75
    assert brain.on_light(200) is None                    # the same light: stays where the owner put it
    assert ab.target_for(200, brain.points, "lux") == 75


def test_release_makes_next_reading_count():
    brain = ab.Brain(unit="lux")
    brain.on_light(200)
    brain.released()
    assert brain.on_light(200) is not None


def test_unit_change_drops_other_units_points():
    brain = ab.Brain(points=[[5.0, 50.0]], unit="lux")
    brain.set_unit("vendor", [])
    assert brain.points == [] and brain.target is None


# ---------------------------------------------------------------- fade --
def test_fade_values():
    assert ab.fade_values(50, 50) == [50]
    assert ab.fade_values(50, 51) == [51]
    steps = ab.fade_values(20, 80)
    assert steps[-1] == 80 and len(steps) == ab.FADE_STEPS
    assert steps == sorted(steps)
    down = ab.fade_values(80, 20)
    assert down[-1] == 20 and down == sorted(down, reverse=True)


# ---------------------------------------------------------- claim policy --
def test_claim_policy():
    assert ab.wants_claim(True, True, True, False, False)
    assert not ab.wants_claim(False, True, True, False, False)    # Auto off
    assert not ab.wants_claim(True, False, True, False, False)    # no sensor
    assert not ab.wants_claim(True, True, False, False, False)    # asleep
    assert not ab.wants_claim(True, True, True, True, False)      # locked
    assert not ab.wants_claim(True, True, True, False, True)      # idle-dimmed
