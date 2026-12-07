"""Identity and pre-write checks for the three official public GHCR packages."""

import argparse
from contextlib import closing
import http.client
import json
import os
import re
import sys


REPOSITORY = "Hopeful117/devlog-ai"
OWNER = REPOSITORY.split("/")[0]
COMPONENTS = ("core", "ai-engine", "frontend")
PAGE_SIZE = 100
MAX_PAGE_BYTES = 2 * 1024 * 1024


class RegistryError(ValueError):
    """A fixed diagnostic safe for public build logs."""


def image_name(repository, component):
    if repository != REPOSITORY or component not in COMPONENTS:
        raise RegistryError("Unapproved OCI destination.")
    return f"ghcr.io/{REPOSITORY.lower()}-release-{component}"


def get_json(path, token):
    try:
        with closing(http.client.HTTPSConnection("api.github.com", timeout=15)) as connection:
            connection.request("GET", path, headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "devlog-release",
                "X-GitHub-Api-Version": "2026-03-10",
            })
            response = connection.getresponse()
            status = response.status
            body = response.read(MAX_PAGE_BYTES + 1) if status == 200 else b""
    except (OSError, ValueError, http.client.HTTPException):
        raise RegistryError("Cannot contact the package API.") from None
    if status != 200:
        raise RegistryError(f"Package API denied or could not establish the destination (HTTP {status}).")
    try:
        if len(body) > MAX_PAGE_BYTES:
            raise ValueError
        return json.loads(body, object_pairs_hook=unique_fields)
    except ValueError:
        raise RegistryError("Invalid package API response.") from None


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON field.")
    return fields


def check_package(path, name, token):
    package = get_json(path, token)
    owner = package.get("owner") if isinstance(package, dict) else None
    repo = package.get("repository") if isinstance(package, dict) else None
    login = owner.get("login") if isinstance(owner, dict) else None
    if (not isinstance(login, str) or login.lower() != OWNER.lower()
            or not isinstance(repo, dict) or repo.get("full_name") != REPOSITORY
            or package.get("name") != name or package.get("package_type") != "container"
            or package.get("visibility") != "public"):
        raise RegistryError(f"Expected an identifiable public release package: {name}.")


def check_unused_tag(path, tag, token):
    for page in range(1, 101):
        versions = get_json(f"{path}/versions?per_page={PAGE_SIZE}&page={page}", token)
        if not isinstance(versions, list) or len(versions) > PAGE_SIZE:
            raise RegistryError("Invalid package version listing.")
        for version in versions:
            try:
                tags = version["metadata"]["container"]["tags"]
            except (KeyError, TypeError):
                raise RegistryError("Invalid package version tag data.") from None
            if not isinstance(tags, list) or not all(isinstance(value, str) for value in tags):
                raise RegistryError("Invalid package version tag data.")
            if tag in tags:
                raise RegistryError("The OCI staging tag already exists.")
        if len(versions) < PAGE_SIZE:
            return
    raise RegistryError("Cannot establish OCI tag availability: package listing limit reached.")


def check_destinations(repository, token, staging_tag=None):
    if not token:
        raise RegistryError("GitHub Actions token unavailable for package metadata.")
    if staging_tag is not None and not re.fullmatch(r"run-[1-9][0-9]*-1", staging_tag):
        raise RegistryError("Invalid OCI staging tag.")
    for component in COMPONENTS:
        name = image_name(repository, component).rsplit("/", 1)[1]
        path = f"/users/{OWNER}/packages/container/{name}"
        check_package(path, name, token)
        if staging_tag is not None:
            check_unused_tag(path, staging_tag, token)
        print(f"Confirmed public release destination: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    operations.add_parser("check").add_argument("--staging-tag")
    operations.add_parser("image-name").add_argument("component", choices=COMPONENTS)
    args = parser.parse_args()
    repository = os.environ.get("GITHUB_REPOSITORY")
    try:
        if args.operation == "image-name":
            print(image_name(repository, args.component))
        else:
            check_destinations(repository, os.environ.get("GH_TOKEN"), args.staging_tag)
    except RegistryError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
