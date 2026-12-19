import hashlib
import shutil

from pathlib import Path

from samples.sample_manager import load_sample

from gui.input_validator import (
    validate_workspace_configuration
)

from gui.session_manager import (
    create_session,
    load_session,
    get_session_paths,
    update_session,
    write_json_atomic
)


MAX_UPLOAD_SIZE = 50 * 1024 * 1024

RTL_EXTENSIONS = {".v", ".sv"}

CONSTRAINT_EXTENSIONS = {".pcf", ".lpf"}

CHUNK_SIZE = 1024 * 1024


class InputManagerError(Exception):

    pass


# ==========================================
# FILE VALIDATION
# ==========================================

def validate_filename(filename, allowed_extensions):

    if not isinstance(filename, str):

        raise InputManagerError(
            "Invalid filename."
        )

    if (
        not filename.strip()
        or filename in {".", ".."}
        or any(
            character in filename
            for character in '/\\:<>|?*"'
        )
        or any(
            ord(character) < 32
            for character in filename
        )
        or filename.endswith((" ", "."))
    ):

        raise InputManagerError(
            f"Unsafe filename: {filename}"
        )

    reserved_names = {
        "CON", "PRN", "AUX", "NUL",
        *{f"COM{i}" for i in range(1, 10)},
        *{f"LPT{i}" for i in range(1, 10)}
    }

    if filename.split(".")[0].upper() in reserved_names:

        raise InputManagerError(
            f"Reserved filename: {filename}"
        )

    extension = Path(filename).suffix.lower()

    if extension not in allowed_extensions:

        raise InputManagerError(
            f"Unsupported file extension: {extension}"
        )

    return filename


# ==========================================
# FILE INTEGRITY
# ==========================================

def calculate_sha256(file_path):

    digest = hashlib.sha256()

    with Path(file_path).open("rb") as file:

        while True:

            chunk = file.read(CHUNK_SIZE)

            if not chunk:

                break

            digest.update(chunk)

    return digest.hexdigest()


def create_file_record(file_path):

    file_path = Path(file_path).resolve()

    if not file_path.is_file():

        raise InputManagerError(
            f"Input file not found: {file_path.name}"
        )

    size = file_path.stat().st_size

    if size <= 0:

        raise InputManagerError(
            f"Empty input file: {file_path.name}"
        )

    return {

        "filename": file_path.name,

        "path": str(file_path),

        "size_bytes": size,

        "sha256": calculate_sha256(file_path)

    }


# ==========================================
# SAFE FILE STORAGE
# ==========================================

def save_stream(
    stream,
    filename,
    destination_directory,
    allowed_extensions,
    remaining_bytes
):

    filename = validate_filename(
        filename,
        allowed_extensions
    )

    destination_directory = Path(
        destination_directory
    ).resolve()

    destination_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    destination = (
        destination_directory / filename
    ).resolve()

    if destination.parent != destination_directory:

        raise InputManagerError(
            "Invalid destination path."
        )

    if any(
        item.name.casefold() == filename.casefold()
        for item in destination_directory.iterdir()
    ):

        raise InputManagerError(
            f"Duplicate input filename: {filename}"
        )

    if remaining_bytes <= 0:

        raise InputManagerError(
            "Maximum input size exceeded."
        )

    total_bytes = 0

    created = False

    try:

        with destination.open("xb") as output_file:

            created = True

            while True:

                chunk = stream.read(CHUNK_SIZE)

                if not chunk:

                    break

                total_bytes += len(chunk)

                if total_bytes > remaining_bytes:

                    raise InputManagerError(
                        "Maximum input size exceeded."
                    )

                output_file.write(chunk)

        return create_file_record(destination)

    except Exception:

        if created:

            destination.unlink(missing_ok=True)

        raise


def save_uploaded_file(
    uploaded_file,
    destination_directory,
    allowed_extensions,
    remaining_bytes
):

    if uploaded_file is None:

        raise InputManagerError(
            "Required uploaded file is missing."
        )

    uploaded_file.stream.seek(0)

    return save_stream(

        uploaded_file.stream,

        uploaded_file.filename,

        destination_directory,

        allowed_extensions,

        remaining_bytes

    )


def copy_sample_file(
    source_file,
    destination_directory,
    allowed_extensions,
    remaining_bytes
):

    source_file = Path(source_file).resolve()

    if not source_file.is_file():

        raise InputManagerError(
            f"Sample file missing: {source_file.name}"
        )

    with source_file.open("rb") as stream:

        return save_stream(

            stream,

            source_file.name,

            destination_directory,

            allowed_extensions,

            remaining_bytes

        )


# ==========================================
# METADATA VERIFICATION
# ==========================================

def verify_file_metadata(record, metadata):

    if not isinstance(metadata, dict):

        raise InputManagerError(
            "Missing file metadata."
        )

    if record["filename"] != metadata.get("name"):

        raise InputManagerError(
            "Filename does not match configuration."
        )

    if record["size_bytes"] != metadata.get("size"):

        raise InputManagerError(

            f"File size mismatch: "
            f"{record['filename']}"

        )


# ==========================================
# UPLOADED DESIGN PREPARATION
# ==========================================

def prepare_uploaded_design(
    payload,
    paths,
    rtl_uploads,
    testbench_upload
):

    design = payload["design"]

    rtl_metadata = design["rtl_files"]

    rtl_uploads = list(rtl_uploads or [])

    if len(rtl_uploads) != len(rtl_metadata):

        raise InputManagerError(
            "RTL file count does not match configuration."
        )

    uploaded_by_name = {}

    for uploaded_file in rtl_uploads:

        filename = validate_filename(

            uploaded_file.filename,

            RTL_EXTENSIONS

        )

        key = filename.casefold()

        if key in uploaded_by_name:

            raise InputManagerError(
                f"Duplicate RTL file: {filename}"
            )

        uploaded_by_name[key] = uploaded_file

    rtl_records = []

    testbench_record = None

    total_bytes = 0

    for metadata in rtl_metadata:

        filename = metadata["name"]

        uploaded_file = uploaded_by_name.get(
            filename.casefold()
        )

        if uploaded_file is None:

            raise InputManagerError(
                f"Missing RTL file: {filename}"
            )

        record = save_uploaded_file(

            uploaded_file,

            paths["rtl_directory"],

            RTL_EXTENSIONS,

            MAX_UPLOAD_SIZE - total_bytes

        )

        verify_file_metadata(record, metadata)

        rtl_records.append(record)

        total_bytes += record["size_bytes"]

    testbench_metadata = design.get("testbench")

    if testbench_metadata is not None:

        testbench_record = save_uploaded_file(

            testbench_upload,

            paths["verification_directory"],

            RTL_EXTENSIONS,

            MAX_UPLOAD_SIZE - total_bytes

        )

        verify_file_metadata(

            testbench_record,

            testbench_metadata

        )

        total_bytes += testbench_record["size_bytes"]

    elif testbench_upload is not None:

        raise InputManagerError(
            "Unexpected testbench upload."
        )

    return {

        "source": "UPLOADED_RTL",

        "sample_id": None,

        "top_module": design["top_module"],

        "testbench_top_module":
            design.get("testbench_top_module"),

        "rtl_files": rtl_records,

        "testbench": testbench_record,

        "parameter_defaults": {},

        "total_input_bytes": total_bytes

    }


# ==========================================
# BUILT-IN SAMPLE PREPARATION
# ==========================================

def prepare_sample_design(payload, paths):

    sample_id = payload["design"]["sample_id"]

    sample = load_sample(sample_id)

    rtl_records = []

    testbench_record = None

    total_bytes = 0

    for source_file in sample["rtl_files"]:

        record = copy_sample_file(

            source_file,

            paths["rtl_directory"],

            RTL_EXTENSIONS,

            MAX_UPLOAD_SIZE - total_bytes

        )

        rtl_records.append(record)

        total_bytes += record["size_bytes"]

    if sample.get("testbench"):

        testbench_record = copy_sample_file(

            sample["testbench"],

            paths["verification_directory"],

            RTL_EXTENSIONS,

            MAX_UPLOAD_SIZE - total_bytes

        )

        total_bytes += testbench_record["size_bytes"]

    return {

        "source": "BUILT_IN_SAMPLE",

        "sample_id": sample_id,

        "sample_name": sample["name"],

        "top_module": sample["top_module"],

        "testbench_top_module":
            sample["testbench_top_module"],

        "rtl_files": rtl_records,

        "testbench": testbench_record,

        "parameter_defaults":
            sample.get("parameter_defaults", {}),

        "total_input_bytes": total_bytes

    }


# ==========================================
# PHYSICAL CONSTRAINT PREPARATION
# ==========================================

def prepare_constraint_file(
    payload,
    paths,
    constraint_upload,
    remaining_bytes
):

    metadata = payload["optional"].get(
        "constraint_file"
    )

    if metadata is None:

        if constraint_upload is not None:

            raise InputManagerError(
                "Unexpected constraint file upload."
            )

        return None

    record = save_uploaded_file(

        constraint_upload,

        paths["constraints_directory"],

        CONSTRAINT_EXTENSIONS,

        remaining_bytes

    )

    verify_file_metadata(record, metadata)

    family = payload["basic"]["family"]

    expected_extension = (

        ".lpf"

        if family == "ECP5"

        else ".pcf"

    )

    actual_extension = Path(
        record["filename"]
    ).suffix.lower()

    if actual_extension != expected_extension:

        raise InputManagerError(
            "Constraint file is incompatible "
            "with the selected FPGA family."
        )

    return record


# ==========================================
# COMPLETE RUN INPUT PREPARATION
# ==========================================

def prepare_run_inputs(

    payload,

    rtl_uploads=None,

    testbench_upload=None,

    constraint_upload=None

):

    # Revalidate all configuration values.

    validated = validate_workspace_configuration(
        payload
    )

    session = create_session()

    run_id = session["run_id"]

    paths = get_session_paths(run_id)

    try:

        update_session(

            run_id,

            current_stage="INPUT_PREPARATION",

            progress_percent=2,

            message="Preparing design inputs."

        )

        source = payload["design"]["source"]

        if source == "BUILT_IN_SAMPLE":

            if rtl_uploads or testbench_upload is not None:

                raise InputManagerError(
                    "Unexpected RTL or testbench uploads "
                    "for a built-in sample."
                )

            design = prepare_sample_design(

                payload,

                paths

            )

        elif source == "UPLOADED_RTL":

            design = prepare_uploaded_design(

                payload,

                paths,

                rtl_uploads,

                testbench_upload

            )

        else:

            raise InputManagerError(
                "Unsupported design source."
            )

        constraint_record = prepare_constraint_file(

            payload,

            paths,

            constraint_upload,

            MAX_UPLOAD_SIZE -
            design["total_input_bytes"]

        )

        if constraint_record is not None:

            design["total_input_bytes"] += (
                constraint_record["size_bytes"]
            )

        design["rtl_file_count"] = len(
            design["rtl_files"]
        )

        design["testbench_available"] = (
            design["testbench"] is not None
        )

        design["constraint_file"] = constraint_record

        design["analysis_only"] = (
            constraint_record is None
        )

        execution = validated["execution"]

        if (

            execution["run_functional_verification"]

            and not design["testbench_available"]

        ):

            raise InputManagerError(
                "Functional verification requires "
                "a testbench."
            )

        configuration = {

            "schema_version": "1.0",

            "run_id": run_id,

            "design": design,

            "basic": validated["basic"],

            "optional": validated["optional"],

            "advanced": validated["advanced"],

            "execution": execution,

            "warnings": validated.get(
                "warnings", []
            ),

            "input_storage_status": "COMPLETED",

            "file_integrity_status": "HASHES_RECORDED",

            "rtl_contents_validated": False,

            "constraint_contents_validated": False,

            "pipeline_started": False,

            "deployment_ready": False,

            "automatic_deployment_allowed": False

        }

        configuration_path = (

            paths["configuration_directory"]

            / "run_configuration.json"

        )

        write_json_atomic(

            configuration,

            configuration_path

        )

        manifest = {

            "schema_version": "1.0",

            "run_id": run_id,

            "rtl_files": design["rtl_files"],

            "testbench": design["testbench"],

            "constraint_file": constraint_record,

            "total_input_bytes":
                design["total_input_bytes"]

        }

        write_json_atomic(

            manifest,

            paths["configuration_directory"]

            / "input_manifest.json"

        )

        update_session(

            run_id,

            status="READY",

            progress_percent=5,

            current_stage="INPUT_PREPARATION",

            message=(
                "Design inputs and configuration "
                "prepared successfully."
            ),

            design={

                "source": design["source"],

                "sample_id": design["sample_id"],

                "top_module": design["top_module"],

                "rtl_file_count":
                    design["rtl_file_count"],

                "testbench_available":
                    design["testbench_available"],

                "analysis_only":
                    design["analysis_only"]

            },

            target={

                "family":
                    validated["basic"]["family"],

                "device":
                    validated["basic"]["device"],

                "target_frequency_mhz":
                    validated["basic"][
                        "target_frequency_mhz"
                    ]

            }

        )

        return {

            "run_id": run_id,

            "status": "READY",

            "configuration_path":
                str(configuration_path),

            "configuration": configuration,

            "session": load_session(run_id)

        }

    except Exception as error:

        # Remove partially prepared input files.

        for key in (

            "rtl_directory",

            "verification_directory",

            "constraints_directory",

            "configuration_directory"

        ):

            directory = paths[key]

            shutil.rmtree(

                directory,

                ignore_errors=True

            )

            directory.mkdir(

                parents=True,

                exist_ok=True

            )

        update_session(

            run_id,

            status="FAILED",

            current_stage="INPUT_PREPARATION",

            message="Input preparation failed.",

            error=str(error)

        )

        raise