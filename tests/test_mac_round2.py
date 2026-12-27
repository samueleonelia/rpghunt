"""scripts/mac-round2.sh with stand-ins for macOS's caffeinate/launchctl and for the reader."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "mac-round2.sh"


class MacRound2(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.home = self.dir / "home"
        for d in ("scripts", "bin", ".venv/bin", "round2/in", "home"):
            (self.dir / d).mkdir(parents=True)
        shutil.copy(SCRIPT, self.dir / "scripts")
        self.tool("bin/caffeinate", 'shift; exec "$@"')
        self.tool("bin/sleep", "exit 0")
        self.tool("bin/launchctl", f'echo "$@" >> {self.dir}/launchctl.txt')
        self.tool(".venv/bin/python", 'echo "read: $@"')

    def tool(self, name, body):
        p = self.dir / name
        p.write_text(f"#!/bin/bash\n{body}\n")
        p.chmod(0o755)

    def run_script(self, request=None, *args):
        if request is not None:
            (self.dir / "round2/in/request.txt").write_text(request)
        env = dict(os.environ, HOME=str(self.home), PATH=f"{self.dir}/bin:{os.environ['PATH']}")
        subprocess.run(["bash", str(self.dir / "scripts/mac-round2.sh"), *args], env=env, capture_output=True)

    def out(self, name):
        p = self.dir / "round2/out" / name
        return p.read_text() if p.exists() else ""

    def test_reads_the_shops_asked_for_once(self):
        self.run_script("2026-12-27\nitch\nkobold-press")          # no newline at the end
        self.assertEqual(self.out("log.txt"),
                         "read: -m scraper.run --date 2026-12-27 --shop itch --shop kobold-press\n")
        self.assertTrue(self.out("status.txt").startswith("done 2026-12-27 exit 0"))
        self.assertFalse((self.dir / "round2/in/request.txt").exists())

    def test_nothing_happens_without_a_request(self):
        self.run_script()
        self.assertEqual((self.out("log.txt"), self.out("status.txt")), ("", ""))

    def test_anything_else_is_refused(self):
        for bad in ("2026-12-27\nitch; rm -rf /\n", "2026-12-27\n--platform\n", "today\nitch\n", "2026-12-27\n", ""):
            with self.subTest(bad):
                self.run_script(bad)
                self.assertTrue(self.out("status.txt").startswith("refused"), self.out("status.txt"))
                self.assertEqual(self.out("log.txt"), "")

    def test_install_and_remove_on_request(self):
        plist = self.home / "Library/LaunchAgents/com.samueleonelia.rpghunt-round2.plist"
        self.run_script(None, "install")
        self.assertIn("round2/in", plist.read_text())
        self.assertNotIn("StartCalendarInterval", plist.read_text())
        self.run_script("remove\n")
        self.assertFalse(plist.exists())
        self.assertIn("bootout", (self.dir / "launchctl.txt").read_text().splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
