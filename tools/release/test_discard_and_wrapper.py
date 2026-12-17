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
    def test_local_image_map_requires_each_component_to_map_to_its_matching_run_tag(self):
        mismatched = {
            "ghcr.io/hopeful117/devlog-ai-release-core@sha256:" + "a" * 64:
                "ghcr.io/hopeful117/devlog-ai-development-ai-engine:run-123-1",
            "ghcr.io/hopeful117/devlog-ai-release-ai-engine@sha256:" + "b" * 64:
                "ghcr.io/hopeful117/devlog-ai-development-core:run-123-1",
            "ghcr.io/hopeful117/devlog-ai-release-frontend@sha256:" + "c" * 64:
                "ghcr.io/hopeful117/devlog-ai-development-frontend:run-123-1",
        }
        with patch.dict(os.environ, {"CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mismatched)}):
            with self.assertRaisesRegex(candidate_upgrade.release.ReleaseError, "exact approved"):
                candidate_upgrade._local_image_map()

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

    def test_candidate_runtime_identity_maps_only_the_exact_local_aliases_back_to_pins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "devlog-fixture"
            project.mkdir()
            compose = project / "compose.yaml"
            compose.write_text("services: {}\n")
            (root / "isolated.yaml").write_text(candidate_upgrade.ISOLATED_COMPOSE)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            fake = root / "fake-docker"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json,sys\n"
                "args=sys.argv[1:]\n"
                "if 'ps' in args:\n"
                " print(json.dumps([{'Service':'core','Project':'devlog-fixture',"
                "'Image':'ghcr.io/hopeful117/devlog-ai-development-core:run-123-1'}]))\n"
                "else:\n"
                " print('sha256:local-config-id')\n"
            )
            fake.chmod(stat.S_IRWXU)
            mapping = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{letter * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
                for name, letter in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            environment = {
                **os.environ,
                "CANDIDATE_DOCKER": str(fake),
                "CANDIDATE_ROOT": str(project),
                "CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping),
            }
            status = subprocess.run(
                [str(wrapper), "compose", "--project-name", project.name, "-f",
                 str(compose), "ps", "--all", "--format", "json"],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(status.returncode, 0, status.stderr)
            row = json.loads(status.stdout)[0]
            self.assertEqual(row["Project"], project.name)
            self.assertEqual(row["Image"], next(key for key in mapping if "-core@" in key))

            raw_status = subprocess.run(
                [str(wrapper), "compose", "--project-name", project.name, "-f",
                 str(compose), "ps", "--all", "--format", "json"],
                env={**environment, "CANDIDATE_PRESERVE_RUNTIME_IMAGE_ALIASES": "true"},
                capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(raw_status.returncode, 0, raw_status.stderr)
            self.assertEqual(json.loads(raw_status.stdout)[0]["Image"], mapping[next(
                key for key in mapping if "-core@" in key
            )])

            inspect = subprocess.run(
                [str(wrapper), "image", "inspect", "--format", "{{.Id}}",
                 next(key for key in mapping if "-core@" in key)],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(inspect.returncode, 0, inspect.stderr)
            self.assertEqual(inspect.stdout.strip(), "sha256:local-config-id")

    def test_candidate_runtime_identity_does_not_translate_an_unmapped_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "devlog-fixture"
            project.mkdir()
            compose = project / "compose.yaml"
            compose.write_text("services: {}\n")
            (root / "isolated.yaml").write_text(candidate_upgrade.ISOLATED_COMPOSE)
            wrapper = root / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            fake = root / "fake-docker"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json\n"
                "print(json.dumps([{'Service':'core','Project':'devlog-fixture',"
                "'Image':'untrusted:mutable'}]))\n"
            )
            fake.chmod(stat.S_IRWXU)
            mapping = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{letter * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
                for name, letter in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            environment = {
                **os.environ,
                "CANDIDATE_DOCKER": str(fake),
                "CANDIDATE_ROOT": str(project),
                "CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping),
            }
            result = subprocess.run(
                [str(wrapper), "compose", "--project-name", project.name, "-f",
                 str(compose), "ps", "--all", "--format", "json"],
                env=environment, capture_output=True, text=True, timeout=30, cwd=project,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)[0]["Image"], "untrusted:mutable")

    def test_trial_predecessor_requires_identical_component_and_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            wrapper = Path(directory) / "docker"
            wrapper.write_text(candidate_upgrade.DOCKER_WRAPPER)
            wrapper.chmod(0o700)
            images = {
                f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{letter * 64}":
                    f"ghcr.io/hopeful117/devlog-ai-development-{name}@sha256:{letter * 64}"
                for name, letter in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
            }
            core = next(iter(images))

            def inspect():
                return subprocess.run(
                    [str(wrapper), "image", "inspect", core], capture_output=True, text=True,
                    env={**os.environ, "CANDIDATE_DOCKER": "/bin/echo",
                         "CANDIDATE_PREDECESSOR_IMAGES": json.dumps(images)},
                )

            self.assertEqual(inspect().stdout.strip(), "image inspect " + images[core])
            ai = next(key for key in images if "-ai-engine@" in key)
            for reference in (ai, ai[:-1] + "d"):
                result = subprocess.run(
                    [str(wrapper), "run", "--pull=never", "--rm", "--network", "none",
                     "--entrypoint", "python", reference, "-c", "probe"],
                    env={**os.environ, "CANDIDATE_DOCKER": "/bin/echo",
                         "CANDIDATE_PREDECESSOR_IMAGES": json.dumps(images)},
                    capture_output=True, text=True, check=True,
                )
                self.assertIn(f"--entrypoint python {images.get(reference, reference)} -c probe", result.stdout)
            images[core] = images[core][:-1] + "b"
            self.assertNotEqual(inspect().returncode, 0)

    def test_failure_evidence_reports_expected_observed_mapping_and_journal_without_secrets(self):
        mapping = {
            f"ghcr.io/hopeful117/devlog-ai-release-{name}@sha256:{letter * 64}":
                f"ghcr.io/hopeful117/devlog-ai-development-{name}:run-123-1"
            for name, letter in (("core", "a"), ("ai-engine", "b"), ("frontend", "c"))
        }
        expected = {
            **{name: reference for name, reference in (
                ("core", next(key for key in mapping if "-core@" in key)),
                ("ai-engine", next(key for key in mapping if "-ai-engine@" in key)),
                ("frontend", next(key for key in mapping if "-frontend@" in key)),
            )},
            "postgres": "postgres@sha256:" + "d" * 64,
            "keycloak": "keycloak@sha256:" + "e" * 64,
        }
        rows = {
            service: {
                "Project": "devlog-fixture",
                "Service": service,
                "Image": mapping[next(key for key in mapping if f"-{service}@" in key)]
                if service in {"core", "ai-engine", "frontend"} else reference,
                "State": "created",
                "Health": "",
                "ID": "f" * 64,
            }
            for service, reference in expected.items()
        }
        record = {
            "lastProvenStage": "TARGET_SELECTED",
            "migration": "POSSIBLE",
            "outcome": "UNKNOWN",
            "source": {"manifestSha256": "1" * 64, "releaseVersion": "v1.0.0"},
            "target": {"manifestSha256": "2" * 64, "releaseVersion": "v1.0.1"},
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ, {"CANDIDATE_LOCAL_IMAGE_MAP": json.dumps(mapping)}), \
                    patch.object(candidate_upgrade.deploy, "compose_status", return_value=rows), \
                    patch.object(candidate_upgrade.deploy.maintenance, "runtime_project",
                                 return_value="devlog-fixture"), \
                    patch.object(candidate_upgrade.deploy, "release_images", return_value=expected), \
                    patch.object(candidate_upgrade.deploy.maintenance, "read_record", return_value=record), \
                    patch.object(candidate_upgrade.deploy, "run_command", return_value=json.dumps({
                        "ImageConfigId": "sha256:" + "9" * 64,
                        "ConfiguredImage": rows["core"]["Image"],
                        "ComposeProject": "devlog-fixture",
                        "WorkingDirectory": str(root),
                        "EnvironmentFilePath": str(root / ".env"),
                    })):
                evidence = candidate_upgrade.failure_evidence(root, {})

        self.assertEqual(evidence["expected"]["project"], "devlog-fixture")
        self.assertEqual(evidence["compose"]["core"]["Image"], mapping[next(
            key for key in mapping if "-core@" in key
        )])
        self.assertEqual(evidence["failedIdentityAssertions"], {
            "core": ["image"], "ai-engine": ["image"], "frontend": ["image"],
        })
        self.assertEqual(evidence["localImageMap"], mapping)
        self.assertEqual(evidence["operation"]["lastProvenStage"], "TARGET_SELECTED")
        self.assertEqual(evidence["containerIdentity"]["core"]["ImageConfigId"], "sha256:" + "9" * 64)
        self.assertNotIn("secret", json.dumps(evidence).lower())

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
