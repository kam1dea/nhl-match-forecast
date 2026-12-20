import csv
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from nhl import update_data


class UpdateDataTests(unittest.TestCase):
    def test_update_invokes_package_modules_from_project_root(self):
        preferred = Path(os.environ.get("LOCALAPPDATA", "")) / "Temp" / "opencode"
        with tempfile.TemporaryDirectory(dir=preferred if preferred.is_dir() else None) as directory:
            root = Path(directory)
            data = root / "data"
            data.mkdir()
            with (data / "matches.csv").open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=["game_id"])
                writer.writeheader()
                writer.writerow({"game_id": "1"})
            (data / "errors.json").write_text(json.dumps([]), encoding="utf-8")
            completed = types.SimpleNamespace(returncode=0, stdout="", stderr="")
            with patch.object(update_data, "ROOT", root), \
                 patch("nhl.update_data.subprocess.run", return_value=completed) as execute, \
                 patch("nhl.team_catalog.team_catalog.cache_clear"), \
                 patch.dict(update_data.state, {"running": True, "error": None,
                                                "finished_at": None, "added": None, "total": None}):
                update_data.run("2025-01-02")
                commands = [call.args[0] for call in execute.call_args_list]
                self.assertEqual(commands[0][:3], [sys.executable, "-m", "nhl.collect"])
                self.assertEqual(commands[1], [sys.executable, "-m", "nhl.features"])
                self.assertIn("from nhl.experiment import load_features", commands[2][-1])
                self.assertTrue(all(call.kwargs["cwd"] == root for call in execute.call_args_list))
                self.assertIsNone(update_data.state["error"])
                self.assertFalse(update_data.state["running"])


if __name__ == "__main__":
    unittest.main()
