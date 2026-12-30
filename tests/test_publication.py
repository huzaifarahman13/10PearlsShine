"""Exercise publication retry, freshness and redaction without touching GitHub."""
import json
from pathlib import Path
from subprocess import CalledProcessError, CompletedProcess, TimeoutExpired
from unittest import TestCase
from unittest.mock import call, patch

import pandas as pd

from agentweather.dashboard import _publish_once, publish


def snapshot(minutes=30):
    now = pd.Timestamp.now(tz="UTC")
    return {"origin": now.floor("h").isoformat(), "published": int(now.timestamp() * 1000),
            "start": (now + pd.Timedelta(minutes=minutes)).isoformat(), "data_mode": "production"}


@patch("builtins.print", new=lambda *args, **kwargs: None)
class PublicationTests(TestCase):
    @patch("agentweather.dashboard.sleep")
    @patch("agentweather.dashboard._publish_once")
    def test_transient_git_errors_retry_from_fresh_checkout(self, once, sleep):
        once.side_effect = [CalledProcessError(128, ["git", "clone"], stderr="URL returned error: 403"),
                            TimeoutExpired(["git", "push"], 35), None]
        publish(ui_only=True)
        self.assertEqual(once.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(20), call(45)])

    @patch("agentweather.dashboard.sleep")
    @patch("agentweather.dashboard._publish_once")
    def test_permanent_error_stops_and_hides_diagnostics(self, once, sleep):
        once.side_effect = CalledProcessError(128, ["git", "push"], stderr="Authentication failed: private")
        with self.assertRaisesRegex(RuntimeError, r"^Git push failed on attempt 1 \(exit 128\)\.$"):
            publish(ui_only=True)
        sleep.assert_not_called()

    @patch("agentweather.dashboard.sleep")
    @patch("agentweather.dashboard._publish_once")
    def test_transient_error_exhaustion_is_visible(self, once, sleep):
        once.side_effect = CalledProcessError(128, ["git", "clone"], stderr="error: 503")
        with self.assertRaisesRegex(RuntimeError, "attempt 3"):
            publish(ui_only=True)
        self.assertEqual(sleep.call_count, 2)

    @patch("agentweather.dashboard.sleep")
    @patch("agentweather.dashboard._publish_once")
    def test_no_backoff_past_first_target(self, once, sleep):
        once.side_effect = TimeoutExpired(["git", "clone"], 5)
        with patch("agentweather.dashboard._snapshot", return_value=snapshot(0.2)):
            with self.assertRaisesRegex(ValueError, "First target"):
                publish()
        sleep.assert_not_called()

    @patch("agentweather.dashboard.subprocess.run")
    def test_newer_same_hour_issue_cannot_be_rolled_back(self, run):
        original = snapshot()
        newer = dict(original, published=original["published"] + 1)
        def clone(command, cwd, **options):
            self.assertEqual(command[1], "clone")
            self.assertLessEqual(options["timeout"], 35)
            (Path(cwd) / "outlook.js").write_text("window.outlook=" + json.dumps(newer) + ";")
            return CompletedProcess(command, 0, stdout="")
        run.side_effect = clone
        _publish_once(original)
        self.assertEqual(run.call_count, 1)
