"""The probe: recorded lsblk / sfdisk / blkid / ntfsresize / dumpe2fs output
for kinds of computer, and what the installer app is told about them."""
import unittest

from helpers import FakeTools, fixture, probe_of
from kiteinstall import probe
from kiteinstall.common import GiB, MIN_SIZE, MiB


def disk(data, path):
    return next(d for d in data["disks"] if d["path"] == path)


def part(d, path):
    return next(p for p in d["partitions"] if p["path"] == path)


class EmptyDisk(unittest.TestCase):
    def setUp(self):
        self.tools = FakeTools(fixture("empty-nvme"))
        self.data = probe.gather(self.tools)

    def test_top_level(self):
        self.assertEqual(self.data["firmware"], "uefi")
        self.assertFalse(self.data["secure_boot"])
        self.assertEqual(self.data["ram"], 3866212 * 1024)
        self.assertEqual(self.data["min_size"], 20 * GiB)

    def test_only_real_disks(self):
        # zram swap and the DVD drive are not offered
        self.assertEqual([d["path"] for d in self.data["disks"]], ["/dev/nvme0n1", "/dev/sdb"])

    def test_empty_disk(self):
        d = disk(self.data, "/dev/nvme0n1")
        self.assertIsNone(d["table"])
        self.assertEqual((d["partitions"], d["free"], d["alongside"], d["targets"]), ([], [], [], []))
        self.assertFalse(d["live_medium"])
        self.assertIsNone(d["blocker"])
        self.assertTrue(d["ssd"])
        self.assertEqual(d["model"], "SAMSUNG MZVLB256HAHQ-000L7")
        self.assertEqual(d["transport"], "nvme")

    def test_the_live_stick_is_marked_and_not_looked_into(self):
        d = disk(self.data, "/dev/sdb")
        self.assertTrue(d["live_medium"])
        self.assertTrue(d["removable"])
        self.assertEqual(d["blocker"], "live")
        self.assertIn("USB stick", d["reason"])
        self.assertTrue(all(t["blocker"] == "live" for t in d["targets"]))
        self.assertEqual(d["alongside"], [])
        looked = [c for c in self.tools.calls if c[0] in ("inspect", "ntfsresize", "dumpe2fs")]
        self.assertFalse([c for c in looked if c[-1].startswith("/dev/sdb")])

    def test_no_private_keys_leak(self):
        for d in self.data["disks"]:
            self.assertFalse([k for k in d if k.startswith("_")])
            for p in d["partitions"]:
                self.assertFalse([k for k in p if k.startswith("_")])


class Windows11(unittest.TestCase):
    def setUp(self):
        self.data = probe_of("windows11")
        self.d = disk(self.data, "/dev/nvme0n1")

    def test_table_and_partitions(self):
        self.assertTrue(self.data["secure_boot"])
        self.assertEqual(self.d["table"], "gpt")
        self.assertEqual([p["number"] for p in self.d["partitions"]], [1, 2, 3, 4])
        esp = part(self.d, "/dev/nvme0n1p1")
        self.assertTrue(esp["esp"])
        self.assertEqual(esp["start"], 1 * MiB)
        self.assertEqual(esp["size"], 100 * MiB)
        self.assertEqual(esp["uuid"], "4A1B-2C3D")
        self.assertEqual(self.d["esp"], "/dev/nvme0n1p1")
        c = part(self.d, "/dev/nvme0n1p3")
        self.assertEqual((c["fstype"], c["os"], c["used"]), ("ntfs", "Windows", 85899345920))
        self.assertEqual(c["start"], 239616 * 512)
        self.assertEqual(c["size"], 997877760 * 512)
        self.assertIsNone(part(self.d, "/dev/nvme0n1p4")["os"])

    def test_alongside_windows(self):
        self.assertEqual([a["partition"] for a in self.d["alongside"]], ["/dev/nvme0n1p3"])
        a = self.d["alongside"][0]
        self.assertIsNone(a["blocker"])
        self.assertIsNone(a["reason"])
        self.assertEqual(a["os"], "Windows")
        self.assertEqual(a["kite_min"], MIN_SIZE)
        c = part(self.d, "/dev/nvme0n1p3")
        keep = 85899345920 + 10 * GiB
        self.assertEqual(a["kite_max"], c["start"] + c["size"] - (-(-(c["start"] + keep) // MiB) * MiB))
        self.assertEqual(a["kite_max"] % MiB, 0)

    def test_targets(self):
        t = {x.get("path"): x for x in self.d["targets"]}
        # EFI and Microsoft reserved partitions are never offered
        self.assertEqual(sorted(t), ["/dev/nvme0n1p3", "/dev/nvme0n1p4"])
        self.assertIsNone(t["/dev/nvme0n1p3"]["blocker"])
        self.assertEqual(t["/dev/nvme0n1p4"]["blocker"], "too-small")
        self.assertEqual(self.d["free"], [])

    def test_bitlocker(self):
        d = disk(probe_of("windows11-bitlocker"), "/dev/nvme0n1")
        a = d["alongside"][0]
        self.assertEqual((a["partition"], a["blocker"], a["os"]), ("/dev/nvme0n1p3", "bitlocker", "Windows"))
        self.assertIn("BitLocker", a["reason"])
        self.assertEqual(part(d, "/dev/nvme0n1p3")["fstype"], "BitLocker")

    def test_hibernated(self):
        d = disk(probe_of("windows11-hibernated"), "/dev/nvme0n1")
        a = d["alongside"][0]
        self.assertEqual(a["blocker"], "hibernated")
        # not mountable, yet known as Windows from its EFI partition
        self.assertEqual(a["os"], "Windows")
        self.assertIn("Fast Startup", a["reason"])


class BiosDos(unittest.TestCase):
    def setUp(self):
        self.data = probe_of("bios-dos-linux")
        self.d = disk(self.data, "/dev/sda")

    def test_dos_disk(self):
        self.assertEqual(self.data["firmware"], "bios")
        self.assertFalse(self.data["secure_boot"])
        self.assertEqual(self.d["table"], "dos")
        self.assertFalse(self.d["ssd"])
        self.assertIsNone(self.d["esp"])
        root = part(self.d, "/dev/sda1")
        self.assertEqual(root["os"], "Debian GNU/Linux 12 (bookworm)")

    def test_alongside_linux(self):
        a = self.d["alongside"][0]
        self.assertEqual(a["partition"], "/dev/sda1")
        self.assertIsNone(a["blocker"])
        floor = 13500000 * 4096  # resize2fs's minimum is above what is used
        keep = floor + max(4 * GiB, floor // 10)
        root = part(self.d, "/dev/sda1")
        self.assertEqual(a["kite_max"], (root["start"] + root["size"]) // MiB * MiB
                         - (-(-(root["start"] + keep) // MiB) * MiB))

    def test_extended_and_swap(self):
        t = {x.get("path"): x for x in self.d["targets"]}
        self.assertNotIn("/dev/sda2", t)  # the extended partition itself
        self.assertEqual(t["/dev/sda5"]["blocker"], "too-small")

    def test_four_primaries(self):
        d = disk(probe_of("bios-dos-linux-full"), "/dev/sda")
        a = next(x for x in d["alongside"] if x["partition"] == "/dev/sda1")
        self.assertEqual(a["blocker"], "no-slot")
        self.assertIn("four", a["reason"])

    def test_hibernated_linux(self):
        d = disk(probe_of("bios-dos-linux-hibernated"), "/dev/sda")
        self.assertEqual(d["alongside"][0]["blocker"], "hibernated")


class Chromebook(unittest.TestCase):
    def setUp(self):
        self.data = probe_of("chromebook")

    def test_emmc_boot_areas_skipped(self):
        self.assertEqual([d["path"] for d in self.data["disks"]], ["/dev/mmcblk0", "/dev/mmcblk1"])
        self.assertFalse(any(d["live_medium"] for d in self.data["disks"]))

    def test_journal_not_replayed_is_dirty(self):
        d = disk(self.data, "/dev/mmcblk0")
        self.assertEqual(d["alongside"][0]["blocker"], "dirty")
        self.assertEqual(part(d, "/dev/mmcblk0p2")["os"], "KiteOS 2.7.0")

    def test_free_space_on_the_card(self):
        d = disk(self.data, "/dev/mmcblk1")
        free = [t for t in d["targets"] if t["kind"] == "free"]
        self.assertEqual(len(free), 1)
        self.assertIsNone(free[0]["blocker"])
        self.assertEqual(free[0]["start"], 616448 * 512 + 20971520 * 512)
        self.assertEqual(free[0]["start"] % MiB, 0)
        self.assertGreater(free[0]["size"], 40 * GiB)
        exfat = next(t for t in d["targets"] if t.get("path") == "/dev/mmcblk1p2")
        self.assertEqual(exfat["blocker"], "too-small")


class Parsers(unittest.TestCase):
    def test_ntfs_dirty(self):
        out = ("ntfsresize v2022.10.3 (libntfs-3g)\nDevice name        : /dev/sda2\n"
               "Volume is scheduled for check.\nRun chkdsk /f and please try again, or see option -f.\n")
        self.assertEqual(probe.parse_ntfsresize(1, out)["blocker"], "dirty")

    def test_ntfs_hibernated_new_wording(self):
        out = ("The NTFS partition is hibernated. Windows must be resumed and turned off\n"
               "properly, so mounting could be done safely.\n")
        self.assertEqual(probe.parse_ntfsresize(1, out)["blocker"], "hibernated")

    def test_ntfs_unknown_error(self):
        self.assertEqual(probe.parse_ntfsresize(1, "ERROR: something odd\n")["blocker"], "unsupported")

    def test_ntfs_ok(self):
        info = probe.parse_ntfsresize(0, "Space in use       : 556 MB (51.8%)\n"
                                         "You might resize at 555393024 bytes or 556 MB (freeing 518 MB).\n")
        self.assertEqual(info, {"min": 555393024, "used": 556000000, "blocker": None})

    def test_blkid(self):
        got = probe.parse_blkid("DEVNAME=/dev/a1\nTYPE=ext4\n\nDEVNAME=/dev/a2\nTYPE=BitLocker\n")
        self.assertEqual(got["/dev/a2"]["TYPE"], "BitLocker")
        self.assertEqual(got["/dev/a1"]["TYPE"], "ext4")

    def test_dumpe2fs_clean(self):
        info = probe.parse_dumpe2fs("Filesystem features:      has_journal extent\nFilesystem state:         clean\n"
                                    "Block count: 100\nFree blocks: 40\nBlock size: 4096\n")
        self.assertEqual(info, {"used": 60 * 4096, "block_size": 4096, "dirty": False})

    def test_os_release(self):
        self.assertEqual(probe.parse_os_release('NAME="Fedora Linux"\nPRETTY_NAME="Fedora Linux 41"\n'), "Fedora Linux 41")

    def test_look_inside(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "efi/microsoft/boot"))
            open(os.path.join(root, "efi/microsoft/boot/BOOTMGFW.EFI"), "w").close()
            os.makedirs(os.path.join(root, "usr/lib"))
            with open(os.path.join(root, "usr/lib/os-release"), "w") as f:
                f.write('PRETTY_NAME="Ubuntu 24.04.1 LTS"\n')
            os.makedirs(os.path.join(root, "etc"))
            os.symlink("../usr/lib/os-release", os.path.join(root, "etc/os-release"))
            got = probe.look_inside(root)
            self.assertTrue(got["windows_boot"])
            self.assertEqual(got["os"], "Ubuntu 24.04.1 LTS")
            # an absolute link is read inside the file system, never on the live system
            os.unlink(os.path.join(root, "etc/os-release"))
            os.symlink("/usr/lib/os-release", os.path.join(root, "etc/os-release"))
            self.assertEqual(probe.look_inside(root)["os"], "Ubuntu 24.04.1 LTS")


if __name__ == "__main__":
    unittest.main()
