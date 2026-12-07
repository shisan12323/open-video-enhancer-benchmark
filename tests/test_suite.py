import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class BenchmarkRepoTests(unittest.TestCase):
    def test_inspect_video_cli_json(self) -> None:
        clip = REPO_ROOT / "clips" / "clip2-lowlight-night-source.mp4"
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "inspect_video.py"), str(clip), "--json"],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        self.assertEqual(data["metadata"]["resolution"], "854x480")
        self.assertIn("underexposed_dark_footage", data["recommendation"]["detected_issues"])
        self.assertTrue(
            data["recommendation"]["recommended_tool_url"].endswith("/brighten-dark-video")
        )

    def test_evaluate_suite_cli_json(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "scripts" / "evaluate_pair.py"),
                "--suite",
                str(REPO_ROOT / "clips"),
                "--json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        rows = json.loads(proc.stdout)
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertGreater(row["comparison"]["upscale_factor_x"], 1.0)
            self.assertIsNotNone(row["comparison"]["ssim_enhanced_vs_bicubic_source"])

    def test_mcp_stdio_roundtrip(self) -> None:
        payload = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {
                            "name": "inspect_video_quality",
                            "arguments": {"path": "clips/clip1-vhs-480p-source.mp4"},
                        },
                    }
                ),
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {"name": "list_benchmark_suite", "arguments": {}},
                    }
                ),
            ]
        ) + "\n"

        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "mcp" / "server.py")],
            input=payload,
            capture_output=True,
            text=True,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines[0]["result"]["serverInfo"]["name"], "open-video-enhancer-benchmark-mcp")
        self.assertEqual(len(lines[1]["result"]["tools"]), 3)
        inspect_data = json.loads(lines[2]["result"]["content"][0]["text"])
        self.assertEqual(inspect_data["metadata"]["resolution"], "640x480")
        suite_data = json.loads(lines[3]["result"]["content"][0]["text"])
        self.assertEqual(len(suite_data["clips"]), 4)


if __name__ == "__main__":
    unittest.main()
