"""Integration tests using a fake Claude CLI; no model calls or network access."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "night-shift.sh"


class NightShiftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        shutil.copy2(SCRIPT, self.root / "night-shift.sh")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = "--help" ]; then echo --max-turns; exit 0; fi\n'
            'echo "summary" > SUMMARY.md\n'
        )
        fake.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("NIGHT_SHIFT_")}
        self.env["PATH"] = str(bin_dir) + os.pathsep + self.env.get("PATH", "")
        self.write_backlog("- [ ] [P1] [small] First task\n")

    def write_backlog(self, text):
        (self.root / "BACKLOG.md").write_bytes(text.encode())

    def backlog(self):
        return (self.root / "BACKLOG.md").read_bytes().decode()

    def run_script(self, *args, env=None):
        return subprocess.run(
            ["bash", str(self.root / "night-shift.sh"), *args],
            cwd=self.root, env={**self.env, **(env or {})},
            capture_output=True, text=True, timeout=15,
        )

    def test_usage_command_accepts_percentages(self):
        for value, expected in [("12", "12"), ("42.5", "42.5"), ("  7% \n", "7")]:
            with self.subTest(value=value):
                result = self.run_script(
                    "--dry-run",
                    env={"NIGHT_SHIFT_USAGE_CMD": 'printf "%s" "$TEST_USAGE"', "TEST_USAGE": value},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"Included usage at start: {expected}%", result.stdout)

    def test_usage_command_stops_at_cap(self):
        result = self.run_script(env={"NIGHT_SHIFT_USAGE_CMD": "echo 85%"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Skipping this cycle", result.stdout)
        self.assertFalse((self.root / "outputs").exists())

    def test_failed_or_invalid_usage_command_prevents_run(self):
        commands = ["exit 7", "echo 10; exit 7", "true", "echo unknown"]
        commands += [f"echo '{v}'" for v in ["-5", "1.2.3", "error 5", "12 90", "90% of 100"]]
        for command in commands:
            with self.subTest(command=command):
                result = self.run_script(env={"NIGHT_SHIFT_USAGE_CMD": command})
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("NIGHT_SHIFT_USAGE_CMD", result.stderr)
                self.assertFalse((self.root / "outputs").exists())
                self.assertIn("[ ]", self.backlog())

    def test_explicit_usage_overrides_command(self):
        result = self.run_script(
            "--dry-run", "--usage-pct", "20",
            env={"NIGHT_SHIFT_USAGE_CMD": "exit 7"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Included usage at start: 20%", result.stdout)

    def test_without_usage_source_still_runs(self):
        result = self.run_script("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Included usage was not checked", result.stdout)

    def test_successful_run_marks_task_done(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.backlog().startswith("- [x] [P1] [small] First task"))


if __name__ == "__main__":
    unittest.main()
