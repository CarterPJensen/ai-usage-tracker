import tempfile
import unittest
from pathlib import Path
from unittest import mock

import app
import history
import lmstudio

PS = """\
  10     1   3.0 /Applications/LM Studio.app/Contents/MacOS/LM Studio
  11    10   1.0 /Applications/LM Studio.app/Contents/Frameworks/LM Studio Helper.app/Contents/MacOS/LM Studio Helper
  12    10  42.9 /opt/lmstudio/node
  13     1   9.0 /usr/bin/node
"""


class TrackerTest(unittest.TestCase):
    def test_finds_only_lm_studio_processes(self):
        found = lmstudio.app_processes(PS)
        self.assertEqual([(p["pid"], p["worker"]) for p in found], [(10, False), (11, False), (12, True)])

    def test_biggest_model_gets_biggest_process(self):
        self.assertEqual(lmstudio.match_memory([1, 40, 20], [21, 0, 2, 44]), [2, 44, 21])
        self.assertEqual(lmstudio.match_memory([5, 9], [10]), [None, 10])

    def test_each_loaded_copy_is_listed_first(self):
        models = [
            {"key": "a", "size_bytes": 9, "loaded_instances": []},
            {"key": "b", "size_bytes": 5, "quantization": None,
             "loaded_instances": [{"config": {"context_length": 8}}, {"config": {}}]},
        ]
        with mock.patch.object(lmstudio, "fetch_models", return_value=models):
            result = lmstudio.snapshot()["models"]
        self.assertEqual([(m["name"], m["loaded"]) for m in result], [("b", True), ("b", True), ("a", False)])

    def test_server_off_is_reported(self):
        with mock.patch.object(lmstudio, "fetch_models", side_effect=OSError("refused")):
            result = lmstudio.snapshot()
        self.assertEqual((result["models"], result["error"]), ([], "refused"))

    def test_history_averages_and_leaves_out_old_readings(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(history, "DB", Path(folder, "new/h.db")):
            cpu, gpu = ("lmstudio", "cpu"), ("computer", "gpu")
            history.save({cpu: 99}, now=1000)
            history.save({cpu: 10, gpu: None}, now=90_000)
            history.save({cpu: 30, gpu: 5}, now=90_010)
            result = history.read(86_400, now=90_020)
        self.assertEqual(result["step"], 288)
        self.assertEqual(result["series"], {"lmstudio/cpu": [[89_856, 20, 30]], "computer/gpu": [[89_856, 5, 5]]})

    def test_only_this_computer_and_tailscale_names_are_allowed(self):
        for host in ("127.0.0.1:8765", "localhost:8765", "my-mac.tail1234.ts.net", "my-mac.tail1234.ts.net:80"):
            self.assertTrue(app.allowed_host(host), host)
        for host in ("", "evil.example", "evil.example:8765", "ts.net.evil.example", "evil.example:.ts.net", "evilts.net"):
            self.assertFalse(app.allowed_host(host), host)

    def test_gpu_percent(self):
        self.assertEqual(app.gpu_percent('{"Device Utilization %"=99,"Other"=1}'), 99)
        self.assertIsNone(app.gpu_percent(""))


if __name__ == "__main__":
    unittest.main()
