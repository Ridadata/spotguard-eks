"""Entry-point scripts must be executable in Git, or `make` fails with "Permission denied" on a Linux clone."""
import shutil
import subprocess
import unittest

from _helpers import ROOT


@unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs a Git checkout")
class ScriptModesTest(unittest.TestCase):
    def test_entry_point_scripts_are_executable(self):
        listing = subprocess.run(["git", "ls-files", "-s", "--", "scripts/*.sh", ".githooks/*"],
                                 cwd=ROOT, check=True, capture_output=True, text=True).stdout
        entries = [line.split(None, 3) for line in listing.splitlines()]
        self.assertTrue(entries, "no script found in the Git index")
        for mode, _sha, _stage, path in entries:
            if path.startswith("scripts/lib/"):
                continue  # sourced libraries, not executed
            with self.subTest(script=path):
                self.assertEqual(mode, "100755", f"run: git update-index --chmod=+x {path}")


if __name__ == "__main__":
    unittest.main()
