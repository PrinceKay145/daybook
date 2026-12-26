"""Only an identical script checked by the same Node may reuse a syntax result."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


@patch.dict(os.environ, NODE_OPTIONS="")
@patch("daybook.assertions.subprocess.run", return_value=subprocess.CompletedProcess([], 0))
@patch("daybook.assertions.shutil.which")
class V1_NodeReuse(unittest.TestCase):
    html = "<script>const value = 1;</script>"

    def setUp(self):
        from daybook import assertions

        self.check = assertions._v1
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.node = Path(tmp.name) / "node"
        self.node.touch()

    def test_only_reuses_success_for_the_same_script_and_still_scans(self, which, run):
        from daybook import assertions

        which.return_value = str(self.node)
        with patch.object(assertions, "_balanced", wraps=assertions._balanced) as scan:
            self.assertTrue(self.check(self.html).ok)
            self.assertTrue(self.check("Different heading" + self.html).ok)
            self.assertEqual(2, scan.call_count)
        self.assertEqual(1, run.call_count)

        # Same length and balanced, but rejected by Node. Retry even a repeated failure.
        run.return_value = subprocess.CompletedProcess([], 1, stderr="SyntaxError")
        for _ in range(2):
            self.assertFalse(self.check(self.html.replace("1;", " ;")).ok)
        self.assertEqual(3, run.call_count)

    def test_rechecks_after_node_changes_or_disappears(self, which, run):
        which.return_value = str(self.node)
        self.assertTrue(self.check(self.html).ok)
        self.node.write_text("replacement")
        self.assertTrue(self.check(self.html).ok)
        self.assertEqual(2, run.call_count)
        which.return_value = None
        self.assertIn("stdlib", self.check(self.html).detail)
        which.return_value = str(self.node)
        run.return_value = subprocess.CompletedProcess([], 1, stderr="SyntaxError")
        self.assertFalse(self.check(self.html).ok)

    def test_custom_node_options_disable_reuse(self, which, run):
        which.return_value = str(self.node)
        self.assertTrue(self.check(self.html).ok)
        os.environ["NODE_OPTIONS"] = "--require=custom.js"
        run.return_value = subprocess.CompletedProcess([], 1, stderr="SyntaxError")
        self.assertFalse(self.check(self.html).ok)
