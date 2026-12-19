
import json
import hashlib
import os
import tempfile

from pathlib import Path
from datetime import datetime, timezone


PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_DIR = PROJECT_ROOT / "outputs"

ARTIFACT_DIR = OUTPUT_DIR / "stage3" / "artifacts"


def create_artifact_record(file_path):

    path = Path(file_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Artifact does not exist: {path}"
        )

    sha256 = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            sha256.update(chunk)

    return {
        "path": str(path),
        "filename": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": sha256.hexdigest()
    }


def validate_artifact_record(
    reference,
    allowed_directory
):

    path = Path(reference["path"]).resolve()

    allowed = Path(allowed_directory).resolve()

    if allowed not in path.parents:

        raise ValueError(
            f"Artifact outside permitted directory: {path}"
        )

    actual = create_artifact_record(path)

    for field in ("path", "size_bytes", "sha256"):

        if actual[field] != reference[field]:

            raise ValueError(
                f"Artifact integrity mismatch: {field}"
            )

    return actual


def write_json_atomic(data, file_path):

    path = Path(file_path).resolve()

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False
        ) as file:

            temporary_path = Path(file.name)

            json.dump(
                data,
                file,
                indent=4,
                allow_nan=False
            )

        os.replace(
            temporary_path,
            path
        )

    finally:

        if (
            temporary_path is not None
            and temporary_path.exists()
        ):
            temporary_path.unlink()

    return str(path)


def create_artifact_directory(snapshot_id):

    import re

    if not isinstance(snapshot_id, str):

        raise ValueError(
            "Invalid snapshot identifier."
        )

    if not re.fullmatch(
        r"\d{8}_\d{6}_\d{6}",
        snapshot_id
    ):

        raise ValueError(
            "Invalid snapshot identifier."
        )

    parent = ARTIFACT_DIR / snapshot_id

    parent.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%d_%H%M%S_%f")

    directory = parent / f"BITSTREAM_{timestamp}"

    directory.mkdir(
        parents=False,
        exist_ok=False
    )

    return directory


def create_artifact_manifest(
    directory,
    artifacts,
    metadata
):

    directory = Path(directory).resolve()

    records = {}

    for name, file_path in artifacts.items():

        record = create_artifact_record(file_path)

        records[name] = validate_artifact_record(
            record,
            directory
        )

    manifest = {
        "schema_version": "1.0",

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "metadata": metadata,

        "artifact_count": len(records),

        "artifacts": records,

        "integrity_status": "PASSED"
    }

    manifest_path = directory / "artifact_manifest.json"

    write_json_atomic(
        manifest,
        manifest_path
    )

    return manifest_path, manifest


def validate_artifact_manifest(manifest_path):

    path = Path(manifest_path).resolve()

    with path.open(
        "r",
        encoding="utf-8"
    ) as file:

        manifest = json.load(file)

    artifacts = manifest["artifacts"]

    if manifest["artifact_count"] != len(artifacts):

        raise ValueError(
            "Artifact manifest count mismatch."
        )

    if not artifacts:

        raise ValueError(
            "Artifact manifest is empty."
        )

    for reference in artifacts.values():

        validate_artifact_record(
            reference,
            path.parent
        )

    if manifest["integrity_status"] != "PASSED":

        raise ValueError(
            "Artifact manifest validation failed."
        )

    return manifest
