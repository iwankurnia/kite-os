"""Which graphics chip Android draws with, by detection (CLAUDE.md: many
computers). Waydroid picks the first render node that is not NVIDIA's and
draws in software only when there is none. KiteOS adds two things:

- graphics whose buffers Android's Mesa cannot use: VMware's vmwgfx (the test
  VM; scrcpy's windows hit the same, see kite-phone's sessions.py) draws in
  software (SwiftShader), as Waydroid does for NVIDIA;
- on a computer with two chips, the one that drives the built-in screen
  (boot_vga), so the second chip can sleep: battery first.
"""
import glob
import os

SYS = os.environ.get("KITE_SYS", "/sys")
SOFTWARE_DRIVERS = {"vmwgfx", "nvidia"}
SOFTWARE_PROPS = {"ro.hardware.gralloc": "default", "ro.hardware.egl": "swiftshader"}


def render_nodes(sys_root=None):
    """[(render node, kernel driver, drives the boot screen)] sorted by node."""
    root = sys_root or SYS
    out = []
    for folder in sorted(glob.glob(os.path.join(root, "class", "drm", "renderD*"))):
        name = os.path.basename(folder)
        driver_link = os.path.join(folder, "device", "driver")
        driver = os.path.basename(os.readlink(driver_link)) if os.path.islink(driver_link) else ""
        boot = False
        try:
            with open(os.path.join(folder, "device", "boot_vga")) as f:
                boot = f.read().strip() == "1"
        except OSError:
            pass
        out.append(("/dev/dri/" + name, driver, boot))
    return out


def choose(sys_root=None):
    """{"drm_device": node or None, "properties": {...}}: what to put in
    waydroid.cfg."""
    nodes = render_nodes(sys_root)
    usable = [n for n in nodes if n[1] and n[1] not in SOFTWARE_DRIVERS]
    if not usable:
        return {"drm_device": None, "properties": dict(SOFTWARE_PROPS)}
    boot = [n for n in usable if n[2]]
    node = (boot or usable)[0][0]
    return {"drm_device": node, "properties": {}}
