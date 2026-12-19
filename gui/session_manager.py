import json
import os
import re
import tempfile
import threading
import uuid

from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

RUNS_DIRECTORY = PROJECT_ROOT / "outputs" / "gui_runs"

SESSION_LOCK = threading.RLock()


VALID_STATUSES = {
    "CREATED",
    "READY",
    "QUEUED",
    "RUNNING",
    "COMPLETED",
    "FAILED"
}


ALLOWED_TRANSITIONS = {

    "CREATED": {"READY", "FAILED"},

    "READY": {"QUEUED", "FAILED"},

    "QUEUED": {"RUNNING", "FAILED"},

    "RUNNING": {"COMPLETED", "FAILED"},

    "COMPLETED": set(),

    "FAILED": set()

}


RUN_ID_PATTERN = re.compile(
    r"^RUN_\d{8}T\d{12}Z_[a-f0-9]{12}$"
)


class SessionError(Exception):

    pass


def utc_timestamp():

    return datetime.now(timezone.utc).isoformat()


def generate_run_id():

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    unique_id = uuid.uuid4().hex[:12]

    return f"RUN_{timestamp}_{unique_id}"


def write_json_atomic(data, destination):

    destination = Path(destination)

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(

            mode="w",

            encoding="utf-8",

            dir=destination.parent,

            suffix=".tmp",

            delete=False

        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

            json.dump(

                data,

                temporary_file,

                indent=4,

                ensure_ascii=False,

                allow_nan=False

            )

            temporary_file.flush()

            os.fsync(temporary_file.fileno())

        os.replace(
            temporary_path,
            destination
        )

    finally:

        if (
            temporary_path is not None
            and temporary_path.exists()
        ):

            temporary_path.unlink()


def get_run_directory(run_id):

    if (
        not isinstance(run_id, str)
        or not RUN_ID_PATTERN.fullmatch(run_id)
    ):

        raise SessionError("Invalid Run ID.")

    root = RUNS_DIRECTORY.resolve()

    run_directory = (
        root / run_id
    ).resolve()

    if run_directory.parent != root:

        raise SessionError(
            "Invalid run directory."
        )

    return run_directory


def get_session_paths(run_id):

    run_directory = get_run_directory(run_id)

    return {

        "run_directory": run_directory,

        "input_directory":
            run_directory / "inputs",

        "rtl_directory":
            run_directory / "inputs" / "rtl",

        "verification_directory":
            run_directory / "inputs" / "verification",

        "constraints_directory":
            run_directory / "inputs" / "constraints",

        "configuration_directory":
            run_directory / "configuration",

        "output_directory":
            run_directory / "outputs",

        "logs_directory":
            run_directory / "logs",

        "session_file":
            run_directory / "session.json"

    }


def create_session():

    with SESSION_LOCK:

        RUNS_DIRECTORY.mkdir(
            parents=True,
            exist_ok=True
        )

        run_id = generate_run_id()

        paths = get_session_paths(run_id)

        paths["run_directory"].mkdir(
            exist_ok=False
        )

        for name, path in paths.items():

            if name.endswith("_directory"):

                path.mkdir(
                    parents=True,
                    exist_ok=True
                )

        timestamp = utc_timestamp()

        session = {

            "schema_version": "1.0",

            "run_id": run_id,

            "status": "CREATED",

            "created_at": timestamp,

            "updated_at": timestamp,

            "started_at": None,

            "finished_at": None,

            "progress_percent": 0,

            "current_stage": "INITIALIZATION",

            "message": "Run session initialized.",

            "error": None,

            "design": None,

            "target": None,

            "paths": {

                name: str(path)

                for name, path in paths.items()

            },

            "history": [

                {

                    "timestamp": timestamp,

                    "status": "CREATED",

                    "stage": "INITIALIZATION",

                    "progress_percent": 0,

                    "message":
                        "Run session initialized."

                }

            ],

            "deployment_ready": False,

            "automatic_deployment_allowed": False

        }

        write_json_atomic(
            session,
            paths["session_file"]
        )

        return session


def load_session(run_id):

    with SESSION_LOCK:

        paths = get_session_paths(run_id)

        session_file = paths["session_file"]

        if not session_file.is_file():

            raise SessionError(
                f"Session not found: {run_id}"
            )

        try:

            with session_file.open(
                "r",
                encoding="utf-8"
            ) as file:

                session = json.load(file)

        except (OSError, json.JSONDecodeError) as error:

            raise SessionError(
                "Unable to read run session."
            ) from error

        if (
            not isinstance(session, dict)
            or session.get("run_id") != run_id
            or session.get("status")
            not in VALID_STATUSES
        ):

            raise SessionError(
                "Invalid session data."
            )

        return session


def update_session(

    run_id,

    status=None,

    progress_percent=None,

    current_stage=None,

    message=None,

    error=None,

    design=None,

    target=None

):

    with SESSION_LOCK:

        session = load_session(run_id)

        old_status = session["status"]

        new_status = (
            status
            if status is not None
            else old_status
        )

        if new_status not in VALID_STATUSES:

            raise SessionError(
                "Invalid session status."
            )

        if old_status in {"COMPLETED", "FAILED"}:

            raise SessionError(
                "A finished session cannot be modified."
            )

        if new_status != old_status:

            if new_status not in ALLOWED_TRANSITIONS[
                old_status
            ]:

                raise SessionError(

                    f"Invalid status transition: "
                    f"{old_status} -> {new_status}"

                )

        if progress_percent is not None:

            if (
                type(progress_percent) is not int
                or not 0 <= progress_percent <= 100
            ):

                raise SessionError(
                    "Progress must be an integer "
                    "between 0 and 100."
                )

            if (
                progress_percent
                < session["progress_percent"]
            ):

                raise SessionError(
                    "Progress cannot move backwards."
                )

            if (
                progress_percent == 100
                and new_status != "COMPLETED"
            ):

                raise SessionError(
                    "Only completed runs may reach 100%."
                )

            session["progress_percent"] = (
                progress_percent
            )

        timestamp = utc_timestamp()

        session["status"] = new_status

        session["updated_at"] = timestamp

        if current_stage is not None:

            session["current_stage"] = str(
                current_stage
            )

        if message is not None:

            session["message"] = str(message)

        if design is not None:

            session["design"] = design

        if target is not None:

            session["target"] = target

        if error is not None:

            session["error"] = str(error)

        if new_status == "RUNNING":

            if session["started_at"] is None:

                session["started_at"] = timestamp

        if new_status == "COMPLETED":

            session["progress_percent"] = 100

            session["finished_at"] = timestamp

            session["error"] = None

        elif new_status == "FAILED":

            session["finished_at"] = timestamp

            if not session["error"]:

                session["error"] = session["message"]

        session["deployment_ready"] = False

        session["automatic_deployment_allowed"] = False

        session["history"].append({

            "timestamp": timestamp,

            "status": session["status"],

            "stage": session["current_stage"],

            "progress_percent":
                session["progress_percent"],

            "message": session["message"]

        })

        paths = get_session_paths(run_id)

        write_json_atomic(
            session,
            paths["session_file"]
        )

        return session


def list_sessions():

    with SESSION_LOCK:

        if not RUNS_DIRECTORY.exists():

            return []

        sessions = []

        for directory in RUNS_DIRECTORY.iterdir():

            if not directory.is_dir():

                continue

            if not RUN_ID_PATTERN.fullmatch(
                directory.name
            ):

                continue

            try:

                session = load_session(
                    directory.name
                )

                sessions.append(session)

            except SessionError:

                continue

        sessions.sort(

            key=lambda item: item["created_at"],

            reverse=True

        )

        return sessions