"""Bounded retry policy: transient failures retry, deterministic ones never do."""

import unittest

import retry


class Script:
    def __init__(self, *results):
        self.results = list(results)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.results.pop(0)


def no_sleep(_seconds):
    pass


class RetryPolicyTest(unittest.TestCase):
    def test_a_gateway_failure_is_retried_until_success(self):
        script = Script((1, "", "tlog entry: (502) Bad Gateway"), (0, "ok", ""))
        code, used, out, _ = retry.run_with_retries(script, attempts=3, sleep=no_sleep, rng=lambda: 0.5)
        self.assertEqual((code, used, out), (0, 2, "ok"))
        self.assertEqual(script.calls, 2)

    def test_a_timeout_and_a_reset_are_transient(self):
        for text in ("dial tcp: i/o timeout", "read: connection reset by peer", "HTTP 503 from API"):
            with self.subTest(text=text):
                self.assertTrue(retry.is_transient(text))

    def test_a_deterministic_refusal_is_never_retried(self):
        script = Script((1, "", "Expected a v-prefixed SemVer prerelease."), (0, "should not run", ""))
        code, used, _, _ = retry.run_with_retries(script, attempts=3, sleep=no_sleep)
        self.assertEqual((code, used, script.calls), (1, 1, 1))

    def test_attempts_are_bounded(self):
        script = Script(*[(1, "", "502 Bad Gateway")] * 5)
        code, used, _, _ = retry.run_with_retries(script, attempts=3, sleep=no_sleep)
        self.assertEqual((code, used, script.calls), (1, 3, 3))

    def test_backoff_is_exponential_jittered_and_capped(self):
        self.assertEqual(retry.backoff(1, base=5, cap=120, rng=lambda: 1.0), 10)
        self.assertEqual(retry.backoff(2, base=5, cap=120, rng=lambda: 1.0), 20)
        self.assertLessEqual(retry.backoff(20, base=5, cap=120, rng=lambda: 1.0), 120)
        self.assertEqual(retry.backoff(3, base=5, cap=120, rng=lambda: 0.0), 0)

    def test_sleep_happens_between_transient_attempts_only(self):
        sleeps = []
        script = Script((1, "", "502 Bad Gateway"), (1, "", "502 Bad Gateway"), (0, "ok", ""))
        retry.run_with_retries(script, attempts=3, base=5, sleep=sleeps.append, rng=lambda: 1.0)
        self.assertEqual(sleeps, [10, 20])

    def test_zero_attempts_is_refused(self):
        with self.assertRaises(ValueError):
            retry.run_with_retries(Script((0, "", "")), attempts=0, sleep=no_sleep)


if __name__ == "__main__":
    unittest.main()
