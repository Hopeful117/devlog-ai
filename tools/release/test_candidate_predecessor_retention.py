"""Regression: a predecessor that is also the fixture source must not be retained twice.

Before the fix, install_predecessor_controls wrote releases/<predecessor digest> with only the manifest
and deployment package, then retain_source_release installed the full source under the same digest.
install_release refused that directory as differing from its verified inventory
("staged release inventory differs from the verified release", deploy.py). Contract test with synthetic
bytes; it does not execute the full fixture.
"""

import hashlib
import unittest

import candidate_upgrade as cu


class PredecessorRetentionTest(unittest.TestCase):
    def test_skips_control_only_retention_when_source_is_the_predecessor(self):
        raw = b'{"releaseVersion": "v0.4.0-rc.20"}\n'
        digest = hashlib.sha256(raw).hexdigest()

        class Directory:
            name = digest

        self.assertFalse(cu.control_only_retention_required(raw, Directory()))

    def test_keeps_control_only_retention_for_a_distinct_source(self):
        raw = b'{"releaseVersion": "v0.4.0-rc.21"}\n'

        class Directory:
            name = "1" * 64

        self.assertTrue(cu.control_only_retention_required(raw, Directory()))


if __name__ == "__main__":
    unittest.main()
