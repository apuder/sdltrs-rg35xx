"""Run with python3 -B -m unittest discover -s rg35xx -p 'test_*.py'."""

import csv
from email.message import Message
import hashlib
from http.client import IncompleteRead
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError, URLError

import build


class DownloadTests(unittest.TestCase):
    URL = "https://example.com/trs80/?-d+-a+13+-p+5+-f+1"
    CMD = b"\x01\x03\x00\x52\xc9\x02\x02\x00\x52"

    @staticmethod
    def response(data, content_type="application/octet-stream"):
        response = io.BytesIO(data)
        response.headers = Message()
        response.headers["Content-Type"] = content_type
        return response

    def test_url_entry_downloads_into_disk_and_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apps_json = root / "apps.json"
            apps_json.write_text(json.dumps([{"name": "13 Ghosts", "url": self.URL}]))
            output = root / "out"
            with patch.object(build, "APPS_JSON", apps_json), \
                    patch("sys.argv", ["build.py", "--output-dir", str(output)]), \
                    patch.object(build, "assemble_launcher", return_value=self.CMD), \
                    patch.object(build, "urlopen", return_value=self.response(self.CMD)) as fetch:
                build.main()
            fetch.assert_called_once()
            request = fetch.call_args.args[0]
            self.assertEqual(request.full_url, self.URL)
            self.assertIn("sdltrs-rg35xx", request.get_header("User-agent"))
            self.assertEqual(fetch.call_args.kwargs, {"timeout": 30})
            self.assertIn(b"13 Ghosts", (output / "LIST.TXT").read_bytes())
            image = (output / "games.hdv").read_bytes()
            start = build.SECTOR + 16 * build.GRANULE
            self.assertEqual(image[start:start + len(self.CMD)], self.CMD)
            with (output / "manifest.csv").open(newline="") as manifest:
                row = next(csv.DictReader(manifest))
            self.assertEqual(row, {
                "dos_name": "G13GHOST/CMD", "source": self.URL,
                "bytes": str(len(self.CMD)), "sha256": hashlib.sha256(self.CMD).hexdigest(),
            })

    def test_invalid_sources_are_rejected_without_downloading(self):
        sources = [{}, {"url": ""}, {"url": None}, {"url": 13},
                   {"url": "file:///tmp/game.cmd"}, {"url": "https:///missing-host"},
                   {"url": self.URL, "path": "game.cmd"}]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "apps.json"
            for source in sources:
                with self.subTest(source=source), self.assertRaises(ValueError):
                    path.write_text(json.dumps([{"name": "Game", **source}]))
                    build.load_apps(path)

    def test_basic_url_preserves_machine_code_and_uses_bas(self):
        # Dancing Demon uses the same tokenized BASIC/embedded-code format.
        basic = (build.TPK_ROOT / 'src/main/resources/apps/dancing_demon/DEMON.BAS').read_bytes()
        self.assertTrue(basic.startswith(b'\xff'))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apps_json = root / 'apps.json'
            apps_json.write_text(json.dumps([{'name': 'Valkyrie', 'url': self.URL}]))
            output = root / 'out'
            with patch.object(build, 'APPS_JSON', apps_json), \
                    patch('sys.argv', ['build.py', '--output-dir', str(output)]), \
                    patch.object(build, 'assemble_launcher', return_value=self.CMD), \
                    patch.object(build, 'urlopen', return_value=self.response(basic)):
                build.main()
            catalog = (output / 'LIST.TXT').read_bytes()
            self.assertIn(b'VALKYRIE/BAS\t', catalog)
            self.assertNotIn(b'VALKYRIE/CMD', catalog)
            image = (output / 'games.hdv').read_bytes()
            start = build.SECTOR + 16 * build.GRANULE
            self.assertEqual(image[start:start + len(basic)], basic)
            with (output / 'manifest.csv').open(newline='') as manifest:
                row = next(csv.DictReader(manifest))
            self.assertEqual(row['dos_name'], 'VALKYRIE/BAS')
            self.assertEqual(row['sha256'], hashlib.sha256(basic).hexdigest())
            self.assertEqual(int(row['bytes']), len(basic))

    def test_bad_downloads_are_rejected(self):
        cases = [(b"", "application/octet-stream", "empty"),
                 (b"error page", "text/html", "HTML"),
                 (b"  <!DOCTYPE html><html>error</html>", "application/octet-stream", "HTML"),
                 (b"x" * (32 * build.GRANULE + 1), "application/octet-stream", "256 KiB")]
        for data, content_type, message in cases:
            with self.subTest(message=message), \
                    patch.object(build, "urlopen", side_effect=lambda *args, **kwargs: self.response(data, content_type)), \
                    patch.object(build.time, "sleep"), patch('sys.stderr', io.StringIO()), \
                    self.assertRaisesRegex(ValueError, message):
                build.download_program(self.URL)

    def test_download_errors_identify_url(self):
        with patch.object(build, "urlopen", side_effect=URLError("unavailable")) as fetch, \
                patch.object(build.time, "sleep") as sleep, \
                patch('sys.stderr', io.StringIO()) as errors:
            with self.assertRaisesRegex(ValueError, "after 5 attempts.*https://example.com.*unavailable"):
                build.download_program(self.URL)
        self.assertEqual(fetch.call_count, 5)
        self.assertEqual(sleep.call_args_list, [call(2), call(4), call(8), call(16)])
        self.assertEqual(errors.getvalue().count('retrying in'), 4)

    def test_http_errors_and_timeouts_are_retried(self):
        responses = [HTTPError(self.URL, 500, 'Internal Server Error', None, None),
                     TimeoutError('timed out'), self.response(self.CMD)]
        with patch.object(build, 'urlopen', side_effect=responses) as fetch, \
                patch.object(build.time, 'sleep') as sleep, \
                patch('sys.stderr', io.StringIO()) as errors:
            self.assertEqual(build.download_program(self.URL), self.CMD)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(2), call(4)])
        self.assertIn('HTTP Error 500', errors.getvalue())
        self.assertIn('timed out', errors.getvalue())

    def test_incomplete_response_is_discarded_before_retry(self):
        broken = self.response(self.CMD)
        broken.read = Mock(side_effect=IncompleteRead(b'\x01', len(self.CMD) - 1))
        with patch.object(build, 'urlopen', side_effect=[broken, self.response(self.CMD)]) as fetch, \
                patch.object(build.time, 'sleep') as sleep, \
                patch('sys.stderr', io.StringIO()):
            self.assertEqual(build.download_program(self.URL), self.CMD)
        self.assertEqual(fetch.call_count, 2)
        sleep.assert_called_once_with(2)

    def test_html_and_empty_responses_are_retried(self):
        responses = [self.response(b'error', 'text/html'), self.response(b''), self.response(self.CMD)]
        with patch.object(build, 'urlopen', side_effect=responses) as fetch, \
                patch.object(build.time, 'sleep') as sleep, \
                patch('sys.stderr', io.StringIO()):
            self.assertEqual(build.download_program(self.URL), self.CMD)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(2), call(4)])

    def test_exhausted_download_prints_error_and_preserves_existing_images(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apps_json = root / 'apps.json'
            apps_json.write_text(json.dumps([{'name': 'Game', 'url': self.URL}]))
            output = root / 'out'
            output.mkdir()
            image = output / 'games.hdv'
            image.write_bytes(b'existing disk')
            with patch.object(build, 'APPS_JSON', apps_json), \
                    patch('sys.argv', ['build.py', '--output-dir', str(output)]), \
                    patch.object(build, 'assemble_launcher', return_value=self.CMD), \
                    patch.object(build, 'urlopen', side_effect=URLError('unavailable')), \
                    patch.object(build.time, 'sleep'), \
                    patch('sys.stderr', io.StringIO()) as errors:
                self.assertEqual(build.cli(), 1)
            self.assertEqual(image.read_bytes(), b'existing disk')
            self.assertFalse((output / 'LIST.TXT').exists())
            self.assertIn('Error: Download failed after 5 attempts:', errors.getvalue())
            self.assertIn(self.URL, errors.getvalue())
            self.assertIn('unavailable', errors.getvalue())


class ControlMappingTests(unittest.TestCase):
    def test_empty_and_x_cells_are_ignored(self):
        self.assertEqual(build.encode_controls({"ENTER": "x", "CLEAR": "", "SPACE": " x ",
                                                "1": "L1", "2": "L2", "D": "Y"}),
                         "L1:1,L2:2,Y:D")
        self.assertEqual(build.encode_controls({"ENTER": "x", "ANY_KEY": "", "TEXT_INPUT": "x"}), "")

    def test_custom_chords_and_direction_tokens(self):
        self.assertEqual(build.encode_controls({
            "SPACE": "B", "LEFT": "D-pad Left", "LEFT+SPACE": "D_L+B",
            "SHIFT+BREAK": "SELECT+START", "A+PERIOD+SPACE": "LS_U+Right stick Down+R1",
        }), "B:SPACE,D_L:LEFT,D_L+B:LEFT+SPACE,SELECT+START:SHIFT+BREAK,LS_U+RS_D+R1:A+PERIOD+SPACE")

    def test_multi_key_action_cells_preserve_every_key(self):
        keys = "+".join(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@") + [
            "ENTER", "CLEAR", "BREAK", "SPACE", "UP", "DOWN", "LEFT", "RIGHT",
            "COMMA", "PERIOD", "SEMICOLON", "SHIFT"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action-map.csv"
            with path.open("w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["game", "SPACE", "LEFT+RIGHT", keys])
                writer.writerow(["Missile Defense", "R1", "R2", ""])
                writer.writerow(["All keys", "", "", "R2"])
            mappings = build.load_control_mappings(path)
        self.assertEqual(mappings["Missile Defense"], "R1:SPACE,R2:LEFT+RIGHT")
        self.assertEqual(mappings["All keys"], "R2:" + keys)

    def test_example_csv_bindings(self):
        # A fixture avoids pinning the user's manually edited game mappings.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action-map.csv"
            path.write_text("game,SPACE,1,2,D,ENTER\nCosmic Fighter,R1,L1,L2,Y,x\nOther,x,,,,\n")
            mappings = build.load_control_mappings(path)
        self.assertEqual(mappings["Cosmic Fighter"], "R1:SPACE,L1:1,L2:2,Y:D")
        self.assertEqual(mappings["Other"], "")

    def test_every_custom_cell_survives_encoding(self):
        mappings = build.load_control_mappings()
        with (build.HERE / "action-map.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), len(mappings))
        for row in rows:
            game = row.pop("game")
            encoded = mappings[game]
            with self.subTest(game=game):
                self.assertFalse(any(c.isspace() for c in encoded))
                actions = [binding.split(":")[1] for binding in encoded.split(",")] if encoded else []
                self.assertEqual(actions, [key for key, value in row.items()
                                          if value.strip() not in {"", "x"}])

    def test_bad_controls_keys_and_duplicate_triggers_are_rejected(self):
        for actions in ({"ENTER": "Power"}, {"NOT_A_KEY": "A"},
                        {"TEXT_INPUT": "A"}, {"ANY_KEY": "A"}, {"NUMERIC_INPUT": "A"},
                        {"A": "A+A"}, {"A+A": "B"}, {"A": "B", "D": "B"},
                        {"A": "SELECT+B", "B": "B+SELECT"}):
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                build.encode_controls(actions)

    def test_hint_encoding_supports_control_aliases(self):
        self.assertEqual(build.encode_hints({"R1": "Fire", "D-pad Left": "Move"}),
                         "R1:Fire,D_L:Move")

    def test_grouped_pad_hints_are_hint_only_tokens(self):
        self.assertEqual(build.encode_hints({
            "D": "Change direction", "R2": "Move forward", "RS": "Aim", "R1": "Fire",
        }), "D:Change direction,R2:Move forward,RS:Aim,R1:Fire")
        for control in ("D", "RS", "D+R1", "RS+R1", "D+RS"):
            with self.subTest(control=control), self.assertRaises(ValueError):
                build.encode_controls({"SPACE": control})
        for control in ("D+R1", "RS+R1", "D+RS"):
            with self.subTest(control=control), self.assertRaises(ValueError):
                build.encode_hints({control: "Invalid group chord"})

    def test_hint_encoding_rejects_invalid_values(self):
        bad_hints = [
            {"Power": "Oops"},
            {"R1": ""},
            {"R1": "Line\nBreak"},
            {"R1": "No,comma"},
            {"D": "Steer", " D ": "Duplicate"},
            {"RS": "Aim", " RS ": "Duplicate"},
            {"R1": "ASCII ok", "Right stick Down": "Also ok", "RS_D": "Duplicate"},
        ]
        for hints in bad_hints:
            with self.subTest(hints=hints), self.assertRaises(ValueError):
                build.encode_hints(hints)

    def test_uppercase_x_assigns_console_button(self):
        self.assertEqual(build.encode_controls({"SPACE": "X"}), "X:SPACE")

    def test_bad_csv_rows_are_rejected(self):
        cases = ["game,SPACE,SPACE\nG,B,B\n", "game,SPACE\nG,B,A\n",
                 "game,SPACE\nG\n", "game,SPACE\nG,B\nG,A\n", "name,SPACE\nG,B\n"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.csv"
            for contents in cases:
                with self.subTest(contents=contents), self.assertRaises(ValueError):
                    path.write_text(contents)
                    build.load_control_mappings(path)

    def test_all_marker_rows_are_valid_and_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action-map.csv"
            path.write_text("game,ENTER,SPACE\nG,x,\nH,,x\n")
            self.assertEqual(build.load_control_mappings(path), {"G": "", "H": ""})

    def test_catalog_keeps_mapping_in_third_field(self):
        mapping = ",".join(f"SELECT+{c}:{c}" for c in "ABXY")
        hints = "R1:Fire,L1:One player,L2:Two players"
        catalog = build.game_list([("Zulu", "Z/BAS", mapping, hints),
                                   ("A title with spaces", "FIRST/CMD", "L1:1,L2:2,Y:D", ""),
                                   ("Empty", "EMPTY/CMD", "", "")])
        self.assertNotIn(b"\n", catalog)
        lines = catalog.decode("ascii").split("\r")
        self.assertEqual(len(lines), 6)
        first, empty, last = [line.split("\t") for line in lines[2:5]]
        self.assertEqual(first[0].split()[-1], "FIRST/CMD")
        self.assertEqual(first[1], "L1:1,L2:2,Y:D")
        self.assertEqual(first[2], "")
        self.assertEqual(empty[1], "")
        self.assertEqual(empty[2], "")
        self.assertEqual(last[0].split()[-1], "Z/BAS")
        self.assertEqual(last[1], mapping)
        self.assertEqual(last[2], hints)

    def test_apps_loader_encodes_hint_overrides(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apps_json = root / "apps.json"
            source = root / "tpk/src/main/resources/apps/example/EXAMPLE.CMD"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"cmd")
            apps_json.write_text(json.dumps([{
                "name": "Example",
                "path": "tpk/src/main/resources/apps/example/EXAMPLE.CMD",
                "keymap": "R1:SPACE",
                "hint": {
                    "R1": "Fire",
                    "L1": "One player",
                    "L2": "Two players",
                },
            }]))
            old_root = build.ROOT
            try:
                build.ROOT = root
                apps = build.load_apps(apps_json)
            finally:
                build.ROOT = old_root
        self.assertEqual(apps[0]["hint"], "R1:Fire,L1:One player,L2:Two players")

    def test_catalog_rejects_oversized_or_multiline_prefix(self):
        for title in ("X" * 125, "A\tB", "A\rB", "A\nB"):
            with self.subTest(title=title), self.assertRaises(ValueError):
                build.game_list([(title, "GAME/CMD", "B:SPACE")])

    def test_catalog_mapping_matches_launcher_buffer_limit(self):
        mapping = ",".join(["A:A"] * 1024)  # Exercise the transport buffer, not token semantics.
        self.assertEqual(len(mapping), 4095)
        build.game_list([("Game", "GAME/CMD", mapping)])
        with self.assertRaisesRegex(ValueError, "exceeds 4095 bytes"):
            build.game_list([("Game", "GAME/CMD", mapping + "A")])


if __name__ == "__main__":
    unittest.main()
