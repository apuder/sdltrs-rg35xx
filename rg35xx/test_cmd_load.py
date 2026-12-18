"""Deferred CMD packaging must preserve the game's final memory image."""

import csv
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build
from cmd_load import DRIVER_START, cmd_records, defer_high_memory, load_records


class DeferredCmdTests(unittest.TestCase):
    @staticmethod
    def cmd(*blocks, entry=0x5200):
        return b"".join(load_records(address, data) for address, data in blocks) + \
            b"\x02\x02" + entry.to_bytes(2, "little")

    def test_normal_cmd_is_unchanged(self):
        data = self.cmd((0x5200, b"\xc9"))
        self.assertEqual(defer_high_memory(data), data)

    def test_block_crossing_driver_boundary_is_split_without_changing_bytes(self):
        data = self.cmd((0x5200, b"\xc9"), (DRIVER_START - 10, bytes(range(30))))
        packaged = list(cmd_records(defer_high_memory(data)))
        memory = bytearray(65536)
        for kind, payload in packaged:
            if kind == 1:
                address = int.from_bytes(payload[:2], "little")
                self.assertLessEqual(address + len(payload) - 2, DRIVER_START)
                memory[address:address + len(payload) - 2] = payload[2:]
        entry = int.from_bytes(packaged[-1][1], "little")
        stub = memory[entry:entry + 15]
        self.assertEqual(stub[0:2], b"\xf3\x21")
        stage = int.from_bytes(stub[2:4], "little")
        destination = int.from_bytes(stub[5:7], "little")
        length = int.from_bytes(stub[8:10], "little")
        self.assertEqual((destination, length), (DRIVER_START, 20))
        self.assertEqual(memory[stage:stage + length], bytes(range(10, 30)))
        self.assertEqual(memory[DRIVER_START - 10:DRIVER_START], bytes(range(10)))
        self.assertEqual(stub[10:], b"\xed\xb0\xc3\x00\x52")

    def test_256_byte_load_records(self):
        data = b"\x01\x02\x00\x52" + bytes(range(256)) + b"\x02\x02\x00\x52"
        self.assertEqual(list(cmd_records(data))[0][1][2:], bytes(range(256)))

    def test_missing_staging_space_is_rejected(self):
        data = self.cmd((0x5200, b"x" * (65536 - 0x5200)))
        with self.assertRaisesRegex(ValueError, "No unused CMD memory gap"):
            defer_high_memory(data)

    def test_malformed_cmd_is_rejected(self):
        for data in (b"\x01", b"\x01\x04\x00\x52", b"\x02\x02\x00\x52junk", b""):
            with self.subTest(data=data), self.assertRaises(ValueError):
                defer_high_memory(data)

    def test_wrapping_load_and_sparse_high_region_are_rejected(self):
        for data in (self.cmd((0xffff, b"xx")),
                     self.cmd((0xf900, b"x"), (0xffff, b"x"))):
            with self.subTest(data=data), self.assertRaises(ValueError):
                defer_high_memory(data)

    def test_build_packages_missile_defense_and_records_installed_hash(self):
        app = next(app for app in build.load_apps() if app["name"] == "Missile Defense")
        source = (build.ROOT / app["path"]).read_bytes()
        packaged = defer_high_memory(source)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with patch("sys.argv", ["build.py", "--output-dir", str(output)]), \
                    patch("sys.stdout", io.StringIO()):
                build.main()
            with (output / "manifest.csv").open(newline="") as manifest:
                rows = list(csv.DictReader(manifest))
            row = next(row for row in rows if row["source"] == app["path"])
            self.assertEqual(row["sha256"], hashlib.sha256(packaged).hexdigest())
            self.assertEqual(int(row["bytes"]), len(packaged))
            self.assertEqual(row["source"], app["path"])
            # Files are placed consecutively at granule 16 by the disk writer.
            offset = build.SECTOR + 16 * build.GRANULE
            image = (output / "games.hdv").read_bytes()
            for entry in rows:
                size = int(entry["bytes"])
                if entry is row:
                    self.assertEqual(image[offset:offset + size], packaged)
                    break
                offset += (size + build.GRANULE - 1) // build.GRANULE * build.GRANULE
        self.assertEqual((build.ROOT / app["path"]).read_bytes(), source)
