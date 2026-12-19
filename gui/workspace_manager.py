import shutil

from pathlib import Path

from gui.session_manager import (
    PROJECT_ROOT,
    get_session_paths,
    write_json_atomic
)

from gui.input_manager import calculate_sha256


BACKEND_DIRECTORIES = (

    "rtl",
    "analysis",
    "config",
    "implementation",
    "optimization",
    "verification",
    "finalization",
    "visualization"

)


BACKEND_FILES = (

    "main.py",
    "input_handler.py",
    "error_handler.py",
    "report_generator.py",
    "pin_probe.py"

)


class WorkspaceError(Exception):

    pass


def create_backend_workspace(run_id):

    paths = get_session_paths(run_id)

    workspace = paths["run_directory"] / "backend"

    if workspace.exists():

        raise WorkspaceError(
            "Backend workspace already exists."
        )

    workspace.mkdir()

    try:

        copied_files = []

        for filename in BACKEND_FILES:

            source = PROJECT_ROOT / filename

            if not source.is_file():

                raise WorkspaceError(
                    f"Missing backend file: {filename}"
                )

            destination = workspace / filename

            shutil.copy2(source, destination)

        for directory_name in BACKEND_DIRECTORIES:

            source = PROJECT_ROOT / directory_name

            if not source.is_dir():

                raise WorkspaceError(
                    f"Missing backend directory: "
                    f"{directory_name}"
                )

            shutil.copytree(

                source,

                workspace / directory_name,

                ignore=shutil.ignore_patterns(

                    "__pycache__",
                    "*.pyc",
                    "*.pyo",
                    ".git",
                    "outputs"

                )

            )

        for file in sorted(workspace.rglob("*")):

            if file.is_file():

                copied_files.append({

                    "relative_path": (
                        file.relative_to(workspace)
                        .as_posix()
                    ),

                    "size_bytes": file.stat().st_size,

                    "sha256": calculate_sha256(file)

                })

        output_directory = workspace / "outputs"

        output_directory.mkdir()

        manifest = {

            "schema_version": "1.0",

            "run_id": run_id,

            "workspace": str(workspace),

            "output_directory": str(output_directory),

            "copied_file_count": len(copied_files),

            "files": copied_files,

            "workspace_status": "READY"

        }

        write_json_atomic(

            manifest,

            paths["configuration_directory"]

            / "backend_manifest.json"

        )

        return {

            "workspace": workspace,

            "output_directory": output_directory,

            "main_file": workspace / "main.py",

            "manifest": manifest

        }

    except Exception:

        shutil.rmtree(
            workspace,
            ignore_errors=True
        )

        raise


def verify_backend_workspace(run_id):

    import json

    paths = get_session_paths(run_id)

    workspace = (
        paths["run_directory"] / "backend"
    ).resolve()

    manifest_path = (

        paths["configuration_directory"]

        / "backend_manifest.json"

    )

    if not manifest_path.is_file():

        raise WorkspaceError(
            "Backend manifest not found."
        )

    with manifest_path.open(
        "r",
        encoding="utf-8"
    ) as file:

        manifest = json.load(file)

    if manifest.get("run_id") != run_id:

        raise WorkspaceError(
            "Backend manifest Run ID mismatch."
        )

    records = manifest["files"]

    if len(records) != manifest["copied_file_count"]:

        raise WorkspaceError(
            "Backend manifest file count mismatch."
        )

    for record in records:

        file_path = (

            workspace / record["relative_path"]

        ).resolve()

        if workspace not in file_path.parents:

            raise WorkspaceError(
                "Invalid backend file path."
            )

        if not file_path.is_file():

            raise WorkspaceError(
                f"Missing backend file: {file_path.name}"
            )

        if file_path.stat().st_size != record["size_bytes"]:

            raise WorkspaceError(
                f"Backend file size mismatch: "
                f"{file_path.name}"
            )

        if calculate_sha256(file_path) != record["sha256"]:

            raise WorkspaceError(
                f"Backend file integrity failure: "
                f"{file_path.name}"
            )

    return {

        "run_id": run_id,

        "workspace_status": "READY",

        "integrity_status": "PASSED",

        "verified_file_count": len(records)

    }