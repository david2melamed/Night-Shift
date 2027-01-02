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


    def test_backslash_titles_are_marked_exactly(self):
        title = r"Check paths C:\new\tmp and C:\temp"
        original = (
            "- [x] [P1] [small] Previous\n"
            f"- [ ] [P1] [small] {title}\n"
            f"- [ ] [P1] [small] {title}\n"
        )
        self.write_backlog(original)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = self.backlog().splitlines()
        self.assertEqual(lines[1], f"- [x] [P1] [small] {title}")
        self.assertIn("Completed by Night Shift", lines[2])
        self.assertEqual(lines[3], f"- [ ] [P1] [small] {title}")

    def test_crlf_backlog_keeps_line_endings(self):
        self.write_backlog("- [ ] [P1] [small] Windows task\r\n  - Goal: x\r\n")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = (self.root / "BACKLOG.md").read_bytes()
        self.assertTrue(data.startswith(b"- [x] [P1] [small] Windows task\r\n"))
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_private_backlog_permissions_are_preserved(self):
        backlog = self.root / "BACKLOG.md"
        backlog.chmod(0o600)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(backlog.stat().st_mode & 0o777, 0o600)

    def test_symlinked_backlog_remains_a_symlink(self):
        backlog = self.root / "BACKLOG.md"
        actual = self.root / "actual.md"
        backlog.rename(actual)
        backlog.symlink_to(actual.name)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(backlog.is_symlink())
        self.assertTrue(actual.read_text().startswith("- [x]"))

    def test_relative_backlog_is_readable_from_the_output_folder(self):
        # Claude runs inside the output folder, so the prompt needs an absolute path.
        fake = self.root / "bin" / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = "--help" ]; then exit 0; fi\n'
            'path="$(printf "%s\\n" "$2" | sed -n "s/^Read the item\'s notes (.*) in \\(.*\\)\\.$/\\1/p")"\n'
            'cat -- "$path" > SUMMARY.md\n'
        )
        content = "- [ ] [P1] [small] Relative task\n  - Goal: x\n"
        (self.root / "my lists").mkdir()
        for name in ["work.md", "./work.md", "my lists/work.md", "-work.md"]:
            with self.subTest(name=name):
                backlog = self.root / name
                backlog.write_text(content)
                result = self.run_script("--backlog", name)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(backlog.read_text().startswith("- [x]"))
                summaries = (self.root / "outputs").glob("*/SUMMARY.md")
                self.assertEqual({p.read_text() for p in summaries}, {content})
                shutil.rmtree(self.root / "outputs")

    def test_edited_backlog_is_not_reported_as_completed(self):
        fake = self.root / "bin" / "claude"
        changed = self.root / "BACKLOG.md"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = "--help" ]; then exit 0; fi\n'
            f'printf "%s\\n" "- [ ] [P1] [small] Edited task" > "{changed}"\n'
            "echo summary > SUMMARY.md\n"
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("Done. Marked complete", result.stdout)
        self.assertEqual(self.backlog(), "- [ ] [P1] [small] Edited task\n")
        self.assertIn("done-unmarked", (self.root / "outputs" / "history.log").read_text())
        self.assertEqual(list(self.root.glob(".night-shift.*")), [])

    def test_invalid_or_unlimited_budgets_are_rejected(self):
        for timeout in ["0", "00", "0.0s", ".000m", "0e5", "0x0", "invalid", "-1", "inf", "1x", "", "1.2.3"]:
            for mode in [(), ("--dry-run",)]:
                with self.subTest(timeout=timeout, mode=mode):
                    result = self.run_script(*mode, "--timeout", timeout)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn("timeout", result.stderr)
                    self.assertFalse((self.root / "outputs").exists())
                    self.assertTrue(self.backlog().startswith("- [ ]"))
        for turns in ["0", "000"]:
            result = self.run_script("--max-turns", turns)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("greater than zero", result.stderr)
            self.assertFalse((self.root / "outputs").exists())
        result = self.run_script(env={"NIGHT_SHIFT_TIMEOUT": "0"})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_positive_timeout_formats_remain_supported(self):
        for timeout in ["30", "1.5m", ".5s", "2.h", "1d", "1e3", "1e-2", "0x10", "0xd"]:
            with self.subTest(timeout=timeout):
                result = self.run_script("--dry-run", "--timeout", timeout)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


    def test_concurrent_run_does_not_execute_the_same_task(self):
        import time
        self.write_backlog("- [ ] [P1] [small] First task\n- [ ] [P2] [small] Second task\n")
        fake = self.root / "bin" / "claude"
        fake.write_text(
            "#!/usr/bin/env bash\n"
            'if [ "$1" = "--help" ]; then exit 0; fi\n'
            f'touch "{self.root}/started"\n'
            "for _ in $(seq 1 100); do\n"
            f'  [ -e "{self.root}/release" ] && break\n'
            "  sleep 0.05\n"
            "done\n"
            "echo summary > SUMMARY.md\n"
        )
        proc = subprocess.Popen(
            ["bash", str(self.root / "night-shift.sh")],
            cwd=self.root, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(100):
                if (self.root / "started").exists():
                    break
                time.sleep(0.05)
            self.assertTrue((self.root / "started").exists())
            dry = self.run_script("--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stderr)
            second = self.run_script()
            self.assertEqual(second.returncode, 1, second.stdout + second.stderr)
            self.assertIn("another Night Shift run is already active", second.stderr)
            self.assertEqual(len([p for p in (self.root / "outputs").iterdir() if p.is_dir()]), 1)
        finally:
            (self.root / "release").touch()
            out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0, out + err)
        # The lock is released after a run, including the normal completion path.
        fake = self.root / "bin" / "claude"
        fake.write_text('#!/usr/bin/env bash\nif [ "$1" = "--help" ]; then exit 0; fi\necho summary > SUMMARY.md\n')
        third = self.run_script()
        self.assertEqual(third.returncode, 0, third.stderr)
        self.assertIn("- [x] [P2] [small] Second task", self.backlog())

if __name__ == "__main__":
    unittest.main()
