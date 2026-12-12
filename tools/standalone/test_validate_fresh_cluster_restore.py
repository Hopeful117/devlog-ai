"""Focused tests for validate_fresh_cluster_restore.sh source protection (Story 0297).

The refusal tests run the script and assert it exits 2 before any container or copy is created.
The static tests assert the stream design: the source is mounted read-only into a copy step, and no
dump file is written to a host or container path.
"""

import os
import re
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("validate_fresh_cluster_restore.sh")
DIGEST_IMAGE = "pgvector/pgvector:pg17@sha256:" + "a" * 64
ID = "devlog-0123456789abcdef"


def run_script(*args):
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "TMPDIR": os.environ.get("TMPDIR", "/tmp")},
    )


class SourceProtectionRefusalTests(unittest.TestCase):
    def assert_refused(self, result):
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        self.assertIn("refused", result.stderr)

    def test_production_volume_name_is_refused(self):
        result = run_script(
            "--source-volume", "devlog-cda8c6278d8748ec_postgres-data",
            "--image", DIGEST_IMAGE, "--installation-id", ID,
        )
        self.assert_refused(result)

    def test_recovery_prefix_with_other_volume_suffix_is_refused(self):
        result = run_script(
            "--source-volume", "dlrestore-b4b3ae97a9534fdc_ai-data",
            "--image", DIGEST_IMAGE, "--installation-id", ID,
        )
        self.assert_refused(result)

    def test_recovery_prefix_with_wrong_length_is_refused(self):
        result = run_script(
            "--source-volume", "dlrestore-b4b3ae97_postgres-data",
            "--image", DIGEST_IMAGE, "--installation-id", ID,
        )
        self.assert_refused(result)

    def test_unpinned_image_is_refused(self):
        result = run_script(
            "--source-volume", "dlrestore-b4b3ae97a9534fdc_postgres-data",
            "--image", "pgvector/pgvector:pg17", "--installation-id", ID,
        )
        self.assert_refused(result)

    def test_invalid_installation_id_is_refused(self):
        result = run_script(
            "--source-volume", "dlrestore-b4b3ae97a9534fdc_postgres-data",
            "--image", DIGEST_IMAGE, "--installation-id", "devlog-XYZ",
        )
        self.assert_refused(result)


class StreamDesignStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SCRIPT.read_text()

    def test_source_is_mounted_read_only_only_for_the_copy_step(self):
        self.assertIn("-v \"$SOURCE_VOLUME\":/from:ro", self.text)
        writable_source_mounts = re.findall(r"-v \"\$SOURCE_VOLUME\":/var/lib/postgresql/data", self.text)
        self.assertEqual(writable_source_mounts, [])

    def test_source_volume_is_only_ever_mounted_read_only(self):
        mounts = re.findall(r"\"\$SOURCE_VOLUME\":[^ \n]*", self.text)
        self.assertTrue(mounts)
        for mount in mounts:
            self.assertTrue(mount.endswith(":ro"), mount)

    def test_no_dump_file_is_written_or_copied(self):
        self.assertNotIn("docker cp \"$SRC\"", self.text)
        self.assertNotIn("-f /tmp/", self.text)
        self.assertNotIn(".dump\"", self.text)

    def test_dumps_are_streamed_through_pipes(self):
        self.assertRegex(self.text, r"pg_dump -Fc[^\n]*\n\s*\|\s*docker exec -i")

    def test_keep_retains_only_reports_and_logs(self):
        self.assertIn("kept report and logs", self.text)
        self.assertNotIn("cp \"$REPORT\"", self.text)

    def test_reservation_probe_runs_as_application_role_over_tcp(self):
        probe_lines = [line for line in self.text.splitlines() if "$PROBE" in line and "psql" in line]
        self.assertEqual(len(probe_lines), 1, probe_lines)
        self.assertIn("-h 127.0.0.1 -U devlog -d devlog_ai", probe_lines[0])
        self.assertNotIn("devlog_bootstrap", probe_lines[0])

    def test_gaps_are_stated_in_the_script(self):
        self.assertIn("Flyway validation", self.text)
        self.assertIn("Keycloak realm user authentication", self.text)
        self.assertIn("SQLite", self.text)


if __name__ == "__main__":
    unittest.main()
