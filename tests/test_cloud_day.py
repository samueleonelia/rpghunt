"""scripts/cloud-day.sh with a stand-in for python: what it restores, runs and keeps."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "cloud-day.sh"
DAY = "2026-12-28"


class CloudDay(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.repo, self.state = self.dir / "repo", self.dir / "state"
        for d in ("repo/scripts", "repo/data/deals/raw", "state", "old/data/deals"):
            (self.dir / d).mkdir(parents=True)
        shutil.copy(SCRIPT, self.repo / "scripts")
        for name in ("agent-memory", "page-meta-cache", "itch-pages"):
            (self.dir / f"old/data/deals/{name}.json").write_text("old")
        (self.dir / "old/data/ttrpg-hunt.sqlite").write_text("old")
        subprocess.run(["tar", "czf", str(self.state / "state.tar.gz"), "-C", str(self.dir / "old"), "data"], check=True)
        (self.repo / f"data/deals/raw/{DAY}-scraper.json").write_text("[]")
        (self.repo / f"data/deals/scrape-report-{DAY}.json").write_text("{}")
        self.python = self.dir / "python"
        self.python.write_text('#!/bin/bash\necho "$@" >> args.txt\ncp data/deals/agent-memory.json seen.txt\n'
                               'echo new > data/deals/agent-memory.json\nexit ${CODE:-0}\n')
        self.python.chmod(0o755)

    def run_script(self, step, *args, code="0"):
        env = dict(os.environ, PYTHON=str(self.python), CODE=code)
        return subprocess.run(["bash", str(self.repo / "scripts/cloud-day.sh"), step, DAY, str(self.state), *args],
                              env=env, capture_output=True, text=True).returncode

    def saved(self):
        return subprocess.run(["tar", "xzOf", str(self.state / "state.tar.gz"), "data/deals/agent-memory.json"],
                              capture_output=True, text=True).stdout.strip()

    def test_prepare_restores_the_state_and_writes_the_lists(self):
        self.assertEqual(self.run_script("prepare"), 0)
        self.assertEqual((self.repo / "seen.txt").read_text().strip(), "new")     # restored, then used in turn
        self.assertEqual([l.split()[1] for l in (self.repo / "args.txt").read_text().splitlines()],
                         ["scraper.discover", "scraper.missed", "scraper.judge"])
        self.assertEqual(self.saved(), "old")          # nothing kept before the check is done

    def test_finish_checks_and_keeps_the_state(self):
        self.run_script("prepare")
        (self.repo / "args.txt").unlink()
        self.assertEqual(self.run_script("finish"), 0)
        self.assertEqual((self.repo / "args.txt").read_text().split(),
                         ["-m", "scraper.daily", "--date", DAY, "--claude-check", "--max-agent-jobs", "0",
                          "-m", "scraper.db", "day", "--date", DAY])
        self.assertEqual(self.saved(), "new")
        (self.repo / "data/ttrpg-hunt.sqlite").write_text("db")
        self.assertEqual(self.run_script("golive"), 0)
        self.assertEqual((self.state / "ttrpg-hunt.sqlite").read_text(), "db")
        self.assertTrue((self.state / f"state-before-{DAY}.tar.gz").exists())

    def test_a_failure_is_passed_on(self):
        self.run_script("prepare")
        self.assertEqual(self.run_script("finish", code="1"), 1)

    def test_going_live_and_picking_again_are_steps_of_their_own(self):
        self.run_script("prepare")
        (self.repo / "args.txt").unlink()
        self.assertEqual(self.run_script("golive"), 0)
        self.assertIn("--go-live-only", (self.repo / "args.txt").read_text())
        (self.repo / "args.txt").unlink()
        self.assertEqual(self.run_script("again"), 0)                 # without pages from the Mac: only pick again
        self.assertIn("--publish-only", (self.repo / "args.txt").read_text())
        self.assertNotIn("go-live", (self.repo / "args.txt").read_text())

    def test_no_database_means_no_run(self):
        self.run_script("prepare")
        (self.repo / "args.txt").unlink()
        (self.repo / "data/ttrpg-hunt.sqlite").unlink()
        self.assertEqual(self.run_script("finish"), 1)
        self.assertFalse((self.repo / "args.txt").exists())
        self.assertEqual(self.saved(), "old")

    def test_no_state_means_no_run(self):
        (self.state / "state.tar.gz").unlink()
        self.assertEqual(self.run_script("prepare"), 1)
        self.assertFalse((self.repo / "args.txt").exists())


if __name__ == "__main__":
    unittest.main()
