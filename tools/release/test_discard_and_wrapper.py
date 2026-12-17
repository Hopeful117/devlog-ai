"""Failure cleanup removes only this run's empty placeholder; the candidate Docker wrapper passes read-only queries."""

import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import candidate_upgrade

HERE = Path(__file__).resolve().parent
VERSION = "v0.4.0-rc.21"
REVISION = "d981bea754b31653d599ac266caedffcbcc118ef"
FAKE_GH = """#!/usr/bin/env python3
import json, os, subprocess, sys
args = sys.argv[1:]
if "DELETE" in args:
    open(os.environ["FAKE_DELETE_LOG"], "a").write(args[-1] + "\\n")
    sys.exit(0)
path = next(a for a in args if a.startswith("repos/"))
fixture = json.load(open(os.environ["FAKE_RELEASES"]))
data = fixture["list"] if "/releases?" in path else next(
    r for r in fixture["list"] if str(r["id"]) == path.rsplit("/", 1)[1])
out = json.dumps(data)
if "--jq" in args:
    out = subprocess.run(["jq", args[args.index("--jq") + 1]], input=out, capture_output=True, text=True).stdout
print(out.strip())
"""


def release(identifier, *, draft=True, assets=0, revision=REVISION, tag=VERSION):
    return {"id": identifier, "draft": draft, "prerelease": True, "tag_name": tag,
            "target_commitish": revision, "assets": [{"name": f"a{i}"} for i in range(assets)]}


class DiscardTest(unittest.TestCase):
    def run_discard(self, releases):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "gh").write_text(FAKE_GH)
            (root / "gh").chmod(0o755)
            fixture = root / "releases.json"
            fixture.write_text(json.dumps({"list": releases}))
            log = root / "deleted.txt"
            environment = {
                **os.environ, "PATH": f"{root}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_RUN_ATTEMPT": "1", "RELEASE_VERSION": VERSION, "SOURCE_SHA": REVISION,
                "FAKE_RELEASES": str(fixture), "FAKE_DELETE_LOG": str(log),
            }
            result = subprocess.run(["bash", str(HERE / "github-release.sh"), "discard"],
                                    env=environment, capture_output=True, text=True, timeout=60)
            deleted = log.read_text().splitlines() if log.exists() else []
            return result, deleted

    def test_one_empty_placeholder_for_this_version_and_revision_is_discarded(self):
        result, deleted = self.run_discard([release(11)])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(deleted, ["repos/owner/repo/releases/11"])

    def test_no_reservation_is_a_clean_no_op(self):
        result, deleted = self.run_discard([])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, [])

    def test_published_release_is_never_discarded(self):
        result, deleted = self.run_discard([release(12, draft=False)])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(deleted, [])

    def test_placeholder_with_assets_is_refused(self):
        result, deleted = self.run_discard([release(13, assets=2)])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(deleted, [])

    def test_another_revision_is_refused(self):
        result, deleted = self.run_discard([release(14, revision="a" * 40)])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(deleted, [])

    def test_several_matches_are_refused(self):
        result, deleted = self.run_discard([release(15), release(16)])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(deleted, [])


class CandidateDockerWrapperTest(unittest.TestCase):
    def test_dynamic_manager_loaders_register_modules_before_dataclass_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = Path(directory) / "manager.py"
            manager.write_text(
                "from dataclasses import dataclass\n"
                "@dataclass\n"
                "class ManagerFixture:\n"
                "    value: int\n"
            )
            module = candidate_upgrade.load_manager(manager)

        self.assertEqual(module.ManagerFixture(7).value, 7)
        harness = candidate_upgrade.MANAGER_HARNESS
        self.assertLess(harness.index("sys.modules[spec.name] = module"),
                        harness.index("spec.loader.exec_module(module)"))

    def test_candidate_image_pull_uses_the_loaded_local_image_without_registry_access(self):
        source = "ghcr.io/hopeful117/devlog-ai-release-core@sha256:" + "a" * 64
        local = "ghcr.io/hopeful117/devlog-ai-development-core:run-123-1"
        mapping = json.dumps({source: local, **{
            f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{letter * 64}":
                f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
            for name, letter in (("ai-engine", "b"), ("frontend", "c"))
        }})
        with patch.dict(os.environ, {"CANDIDATE_LOCAL_IMAGE_MAP": mapping}):
            with patch.object(candidate_upgrade, "_docker", return_value="sha256:local") as docker:
                result = candidate_upgrade.docker(
                    ["pull", "--platform", "linux/amd64", source],
                    stage="Candidate immutable image pull failed.",
                )

        self.assertEqual(result, "sha256:local")
        docker.assert_called_once_with(
            ["image", "inspect", "--format", "{{.Id}}", local],
            stage="Candidate local image unavailable.",
            env=None,
            timeout=300,
        )

    def run_wrapper(self, arguments):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            fake = root / "fake-docker"
            fake.write_text("#!/bin/sh\necho \"fake-docker $*\"\n")
            fake.chmod(stat.S_IRWXU)
            environment = {**os.environ, "CANDIDATE_DOCKER": str(fake), "CANDIDATE_ROOT": str(root / "devlog-x")}
            return subprocess.run([str(wrapper), *arguments], env=environment, capture_output=True,
                                  text=True, timeout=30, cwd=str(root))

    def test_read_only_compose_version_passes_through_unchanged(self):
        result = self.run_wrapper(["compose", "version", "--short"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fake-docker compose version --short", result.stdout)

    def test_project_free_compose_commands_are_refused(self):
        result = self.run_wrapper(["compose", "up", "-d"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside its disposable project", result.stderr)

    def test_project_compose_without_a_file_is_refused_cleanly(self):
        result = self.run_wrapper(["compose", "--project-name", "devlog-x", "up"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("outside its disposable project", result.stderr)

    def test_candidate_images_override_the_isolated_services_without_duplicate_yaml_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "devlog-x"
            project.mkdir()
            compose = project / "compose.yaml"
            compose.write_text("services: {}\n")
            overlay = root / "isolated.yaml"
            overlay.write_text(candidate_upgrade.ISOLATED_COMPOSE)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            fake = root / "fake-docker"
            fake.write_text("#!/bin/sh\nexit 0\n")
            fake.chmod(stat.S_IRWXU)
            mapping = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{index * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
                for name, index in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            environment = {
                **os.environ,
                "CANDIDATE_DOCKER": str(fake),
                "CANDIDATE_ROOT": str(project),
                "CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping),
                "DEVLOG_COMPOSE_RELEASE_DIGEST": "f" * 64,
            }
            result = subprocess.run(
                [str(wrapper), "compose", "--project-name", "devlog-x", "-f", str(compose), "up"],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rendered = overlay.read_text()
            self.assertEqual(rendered.count("  frontend:"), 1)
            self.assertEqual(rendered.count("  core:"), 1)
            self.assertEqual(rendered.count("  ai-engine:"), 1)
            for value in mapping.values():
                self.assertIn(value, rendered)

    def test_candidate_compose_pull_checks_local_images_without_registry_pull(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "devlog-x"
            project.mkdir()
            compose = project / "compose.yaml"
            compose.write_text("services: {}\n")
            (root / "isolated.yaml").write_text(candidate_upgrade.ISOLATED_COMPOSE)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            log = root / "docker.log"
            fake = root / "fake-docker"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$DOCKER_LOG\"\n"
                "[ \"$2\" = inspect ] && exit 0\n"
                "exit 91\n"
            )
            fake.chmod(stat.S_IRWXU)
            mapping = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{index * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
                for name, index in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            environment = {
                **os.environ,
                "CANDIDATE_DOCKER": str(fake),
                "CANDIDATE_ROOT": str(project),
                "CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping),
                "DEVLOG_COMPOSE_RELEASE_DIGEST": "f" * 64,
                "DOCKER_LOG": str(log),
            }
            result = subprocess.run(
                [str(wrapper), "compose", "--project-name", "devlog-x", "-f",
                 str(compose), "pull"],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            commands = log.read_text().splitlines()
            self.assertEqual(len(commands), 3)
            self.assertTrue(all(command.startswith("image inspect ") for command in commands))
            self.assertEqual({command.rsplit(" ", 1)[-1] for command in commands}, set(mapping.values()))

    def test_candidate_compose_pull_fails_when_a_local_image_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "devlog-x"
            project.mkdir()
            compose = project / "compose.yaml"
            compose.write_text("services: {}\n")
            (root / "isolated.yaml").write_text(candidate_upgrade.ISOLATED_COMPOSE)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            fake = root / "fake-docker"
            fake.write_text("#!/bin/sh\n[ \"$2\" = inspect ] && exit 1\nexit 91\n")
            fake.chmod(stat.S_IRWXU)
            mapping = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{index * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
                for name, index in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            environment = {
                **os.environ,
                "CANDIDATE_DOCKER": str(fake),
                "CANDIDATE_ROOT": str(project),
                "CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping),
                "DEVLOG_COMPOSE_RELEASE_DIGEST": "f" * 64,
            }
            result = subprocess.run(
                [str(wrapper), "compose", "--project-name", "devlog-x", "-f",
                 str(compose), "pull"],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Candidate local image unavailable.", result.stderr)


if __name__ == "__main__":
    unittest.main()
