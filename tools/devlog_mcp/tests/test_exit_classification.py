"""Exit classification: a controlled stop is NORMAL_EXIT; only an unrequested non-zero exit is a failure."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "runtime.py"
SPEC = importlib.util.spec_from_file_location("devlog_runtime_exit_classification", MODULE_PATH)
runtime = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(runtime)


class ExitClassificationTests(unittest.TestCase):
    def finalize(self, child: Mock, *, client_stop: bool = False, interrupted: bool = False) -> tuple[int, dict]:
        with tempfile.TemporaryDirectory() as directory:
            session = runtime.RuntimeSession({}, Path(directory), Mock(), runtime.TokenLease("test", 0))
            session.pusher = Mock()
            if client_stop:
                session.request_stop()  # What the stdin relay records when the client closes its pipe.
            with patch.object(runtime, "update_manifest"):
                code = runtime.finalize_owned_session(session, child, lambda: interrupted)
            exited = [c.kwargs for c in session.writer.write.call_args_list if c.args[0] == "MCP_PROCESS_EXITED"]
            self.assertEqual(len(exited), 1)
            return code, exited[0]

    def test_client_shutdown_terminating_a_running_child_is_normal_exit(self) -> None:
        child = Mock()
        child.poll.return_value = None   # Still running when the client closes the session.
        child.wait.return_value = 143    # SIGTERM from the supervisor.
        code, event = self.finalize(child, client_stop=True)
        self.assertEqual(event["code"], "NORMAL_EXIT")
        self.assertEqual(event["exitCode"], 143)  # The observed code is kept; only the classification changes.
        self.assertEqual(code, 143)

    def test_supervisor_terminating_a_running_child_is_normal_exit(self) -> None:
        child = Mock()
        child.poll.return_value = None
        child.wait.return_value = 143
        _, event = self.finalize(child)
        self.assertEqual(event["code"], "NORMAL_EXIT")

    def test_interrupt_is_normal_exit_even_with_a_non_zero_child_code(self) -> None:
        child = Mock()
        child.poll.return_value = 130
        child.wait.return_value = 130
        _, event = self.finalize(child, interrupted=True)
        self.assertEqual(event["code"], "NORMAL_EXIT")

    def test_unrequested_non_zero_exit_is_process_failure(self) -> None:
        child = Mock()
        child.poll.return_value = 1      # The child exited on its own before any stop was requested.
        child.wait.return_value = 1
        _, event = self.finalize(child)
        self.assertEqual(event["code"], "MCP_PROCESS_FAILED")
        self.assertEqual(event["exitCode"], 1)

    def test_unrequested_clean_exit_is_normal_exit(self) -> None:
        child = Mock()
        child.poll.return_value = 0
        child.wait.return_value = 0
        _, event = self.finalize(child)
        self.assertEqual(event["code"], "NORMAL_EXIT")


if __name__ == "__main__":
    unittest.main()
