"""Rehearsal container ownership checks, packaged only in local candidates."""

from pathlib import Path

def verify_containers(root: Path, release: str, rows: list[dict], volumes: dict, operations):
    installation = operations.local_candidate_installation(root)
    config = str(root / "releases" / release / "compose.yaml")
    names = {f"{installation}_{name}" for name in volumes}
    for row in rows:
        labels = row["Config"]["Labels"]
        if (labels.get("com.docker.compose.project") != installation
                or labels.get("com.docker.compose.project.config_files") != config
                or row["HostConfig"]["PortBindings"]
                or any(item["Type"] != "volume" or item["Name"] not in names for item in row["Mounts"])):
            raise operations.OperationsError("fixture containers do not belong exclusively to this rehearsal")
