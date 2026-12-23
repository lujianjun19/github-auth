"""Offline tests: every HTTP call is faked and the token cache is a temp file."""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("get_token", ROOT / "scripts" / "get_token.py")
get_token = importlib.util.module_from_spec(spec)
spec.loader.exec_module(get_token)


def http_error(code):
    return urllib.error.HTTPError("https://example.invalid", code, "error", {}, None)


class TokenTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cache = self.dir / "token"
        self.patch(get_token, "TOKEN_FILE", str(self.cache))
        self.urlopen = self.patch(get_token.urllib.request, "urlopen",
                                  mock.Mock(return_value=io.BytesIO()))
        self.stderr = io.StringIO()
        self.patch(sys, "stderr", self.stderr)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)
        return value

    def run_main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["get_token.py", *args]), \
                contextlib.redirect_stdout(out):
            get_token.main()
        return out.getvalue().strip()


class CacheFileTests(TokenTestCase):
    def assert_refused(self):
        with self.assertRaises(SystemExit):
            get_token._load_cached()

    def test_saved_token_is_private(self):
        self.addCleanup(os.umask, os.umask(0))
        get_token._save_token("fake")
        self.assertEqual(stat.S_IMODE(self.cache.stat().st_mode), 0o600)
        self.assertEqual(get_token._load_cached(), "fake")
        self.assertEqual(os.listdir(self.dir), ["token"])

    def test_group_readable_file_is_refused(self):
        self.cache.write_text("fake")
        self.cache.chmod(0o640)
        self.assert_refused()

    def test_symlink_is_refused_and_never_written_through(self):
        victim = self.dir / "victim"
        victim.write_text("keep")
        self.cache.symlink_to(victim)
        self.assert_refused()
        get_token._save_token("fake")
        self.assertFalse(self.cache.is_symlink())
        self.assertEqual(victim.read_text(), "keep")

    def test_fifo_is_refused_without_blocking(self):
        os.mkfifo(self.cache, 0o600)
        self.assert_refused()


class MainTests(TokenTestCase):
    def test_output_never_contains_token_fragments(self):
        get_token._save_token("gho_SECRETSECRET")
        self.run_main()
        self.run_main("--status")
        self.assertNotIn("SECR", self.stderr.getvalue())
        self.assertNotIn("gho_", self.stderr.getvalue())

    def test_rejected_token_is_replaced(self):
        get_token._save_token("old")
        self.urlopen.side_effect = http_error(401)
        with mock.patch.object(get_token, "_device_flow", return_value="fresh"):
            self.assertEqual(self.run_main(), "fresh")
        self.assertEqual(get_token._load_cached(), "fresh")

    def test_token_is_kept_when_check_is_inconclusive(self):
        get_token._save_token("old")
        for error in (http_error(403), http_error(500),
                      urllib.error.URLError("offline"), TimeoutError()):
            with self.subTest(error=error):
                self.urlopen.side_effect = error
                self.assertEqual(self.run_main(), "old")

    def test_authorization_header_is_not_redirected(self):
        get_token._is_rejected("fake")
        request = self.urlopen.call_args.args[0]
        self.assertEqual(request.unredirected_hdrs, {"Authorization": "Bearer fake"})
        self.assertNotIn("Authorization", request.headers)

    def test_clear_only_deletes_the_cache(self):
        get_token._save_token("fake")
        self.run_main("--clear")
        self.assertFalse(self.cache.exists())
        self.urlopen.assert_not_called()

    def test_revoke_sends_token_then_deletes_cache(self):
        get_token._save_token("fake")
        self.run_main("--revoke")
        request = self.urlopen.call_args.args[0]
        self.assertEqual(request.full_url, get_token.REVOKE_URL)
        self.assertEqual(json.loads(request.data), {"credentials": ["fake"]})
        self.assertFalse(request.has_header("Authorization"))
        self.assertFalse(self.cache.exists())

    def test_failed_revoke_keeps_cache(self):
        get_token._save_token("fake")
        self.urlopen.side_effect = http_error(422)
        with self.assertRaises(SystemExit):
            self.run_main("--revoke")
        self.assertTrue(self.cache.exists())


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class SkillDocTests(unittest.TestCase):
    def ask(self, host):
        doc = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        helper = re.search(r"'(credential\.https://github\.com\.helper=.*)'", doc).group(1)
        env = dict(os.environ, TOKEN="fake", GIT_TERMINAL_PROMPT="0",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        env.pop("GIT_ASKPASS", None)
        env.pop("SSH_ASKPASS", None)
        return subprocess.run(
            ["git", "-c", "credential.helper=", "-c", helper, "credential", "fill"],
            input=f"protocol=https\nhost={host}\n\n", env=env, cwd=ROOT,
            capture_output=True, text=True, timeout=10)

    def test_git_helper_answers_github_only(self):
        self.assertIn("password=fake", self.ask("github.com").stdout)
        other = self.ask("example.com")
        self.assertNotEqual(other.returncode, 0)
        self.assertNotIn("fake", other.stdout)


if __name__ == "__main__":
    unittest.main()
