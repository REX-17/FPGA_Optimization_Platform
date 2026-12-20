from flask import (
    Blueprint,
    render_template,
    jsonify,
    send_file,
    abort
)
import json
import re
from pathlib import Path
from flask import make_response, current_app

from samples.sample_manager import (
    list_samples,
    get_sample
)

from config.device_registry import DeviceRegistry


gui_blueprint = Blueprint(
    "gui",
    __name__
)


@gui_blueprint.get("/")
def workspace():

    return render_template(
        "workspace.html",
        active_page="workspace"
    )


@gui_blueprint.get("/api/health")
def health():

    return jsonify({
        "application_status": "AVAILABLE",
        "application_name": (
            "Intelligent FPGA Design Analysis "
            "and Optimization Platform"
        )
    })


@gui_blueprint.get("/api/samples")
def samples():

    try:

        return jsonify({
            "status": "SUCCESS",
            "samples": list_samples()
        })

    except Exception as error:

        return jsonify({
            "status": "ERROR",
            "message": str(error)
        }), 500


@gui_blueprint.get("/api/samples/<sample_id>")
def sample_details(sample_id):

    try:

        return jsonify({
            "status": "SUCCESS",
            "sample": get_sample(sample_id)
        })

    except ValueError as error:

        return jsonify({
            "status": "ERROR",
            "message": str(error)
        }), 400

    except Exception as error:

        return jsonify({
            "status": "ERROR",
            "message": str(error)
        }), 500


@gui_blueprint.get("/api/devices")
def fpga_devices():

    try:

        registry = DeviceRegistry()

        families = []

        for family in registry.get_families():

            devices = []

            for device in registry.get_devices(family):

                profile = registry.get_device_profile(
                    family,
                    device
                )

                devices.append({
                    "name": device,

                    "validated": registry.is_validated(
                        family,
                        device
                    ),

                    "capabilities":
                        profile["capabilities"],

                    "toolchain":
                        profile["toolchain"]
                })

            families.append({
                "name": family,
                "devices": devices
            })

        return jsonify({
            "status": "SUCCESS",
            "families": families,
            "family_count": len(families),
            "device_count": sum(
                len(family["devices"])
                for family in families
            )
        })

    except Exception as error:

        return jsonify({
            "status": "ERROR",
            "message": str(error)
        }), 500


@gui_blueprint.get("/configuration-guide")
def configuration_guide():

    return render_template(
        "help.html",
        active_page="help"
    )

from flask import request

from gui.input_validator import (
    validate_workspace_configuration,
    InputValidationError
)


@gui_blueprint.post("/api/validate-configuration")
def validate_configuration():

    try:

        payload = request.get_json(
            silent=True
        )

        result = validate_workspace_configuration(
            payload
        )

        return jsonify({

            "status": "SUCCESS",

            "validation": result

        })

    except InputValidationError as error:

        return jsonify({

            "status": "ERROR",

            "message": str(error)

        }), 400

    except Exception:

        return jsonify({

            "status": "ERROR",

            "message": (
                "An internal configuration "
                "validation error occurred."
            )

        }), 500




# ==========================================
# RUN PROGRESS AND EXECUTION STATUS
# ==========================================

from gui.execution_manager import (
    get_execution_status,
    get_execution_logs,
    get_execution_queue_summary,
    ExecutionManagerError
)

from gui.session_manager import (
    load_session,
    SessionError
)


# ==========================================
# RUN PROGRESS PAGE
# ==========================================

@gui_blueprint.get("/runs/<run_id>/progress")
def run_progress(run_id):

    try:

        session = load_session(run_id)

        return render_template(

            "execution.html",

            active_page="execution",

            run_id=run_id,

            session=session

        )

    except SessionError:

        return "Run session not found.", 404


def run_output_directory(run_id):
    session = load_session(run_id)
    root = (Path(session["paths"]["run_directory"]) / "backend" / "outputs").resolve()
    return session, root


def read_run_report(root, relative_path):
    path = (root / relative_path).resolve()
    if root not in path.parents or not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
        if not isinstance(value, dict):
            return None
        # Stage 3 latest pointers reference the immutable report artifact.
        reference = value.get("report_reference")
        if isinstance(reference, dict) and isinstance(reference.get("path"), str):
            report_path = Path(reference["path"]).resolve()
            if root in report_path.parents and report_path.is_file():
                with report_path.open("r", encoding="utf-8") as stream:
                    report = json.load(stream)
                return report if isinstance(report, dict) else None
        return value
    except (OSError, json.JSONDecodeError):
        return None


@gui_blueprint.get("/runs/<run_id>/results")
def run_results(run_id):
    try:
        session, root = run_output_directory(run_id)
    except SessionError:
        return "Run session not found.", 404
    reports = {
        "final": read_run_report(root, "stage3/latest_final_report.json"),
        "stage2": read_run_report(root, "latest_stage2_report.json"),
        "deployment": read_run_report(root, "stage3/latest_deployment.json"),
        "visualization": read_run_report(root, "stage3/latest_visualization_report.json"),
        "exports": read_run_report(root, "stage3/latest_export.json"),
    }
    visualizations = indexed_visualizations(root)
    return render_template("results.html", active_page="results", run_id=run_id, session=session, reports=reports, visualizations=visualizations)


def indexed_visualizations(root):
    report = read_run_report(root, "stage3/latest_visualization_report.json") or {}
    artifacts = report.get("visualization_artifacts", {})
    result = []
    if not isinstance(artifacts, dict):
        return result
    for key, record in artifacts.items():
        if not isinstance(record, dict) or not isinstance(record.get("path"), str):
            continue
        path = Path(record["path"])
        if not path.is_absolute():
            path = root / path
        try:
            path = path.resolve(strict=True)
            if root not in path.parents or not path.is_file():
                continue
            if record.get("sha256"):
                from finalization.artifact_manager import validate_artifact_record
                validate_artifact_record(record, root)
        except (OSError, ValueError, KeyError, RuntimeError):
            continue
        suffix = path.suffix.lower()
        if suffix not in (".svg", ".html", ".htm"):
            continue
        result.append({"key": str(key), "title": str(key).replace("/", " · ").replace("_", " ").title(), "kind": "svg" if suffix == ".svg" else "html"})
    return result


def _visualization_record(root, artifact_key):
    # Exact lookup in the run's generated visualization report; URL input is never a path.
    report = read_run_report(root, "stage3/latest_visualization_report.json") or {}
    artifacts = report.get("visualization_artifacts", {})
    record = artifacts.get(artifact_key) if isinstance(artifacts, dict) else None
    if not isinstance(record, dict) or not isinstance(record.get("path"), str):
        return None
    path = Path(record["path"])
    if not path.is_absolute():
        path = root / path
    try:
        path = path.resolve(strict=True)
        if root not in path.parents or not path.is_file():
            return None
        if record.get("sha256"):
            from finalization.artifact_manager import validate_artifact_record
            validate_artifact_record(record, root)
    except (OSError, ValueError, KeyError, RuntimeError):
        return None
    if path.suffix.lower() not in (".svg", ".html", ".htm"):
        return None
    return path


@gui_blueprint.get("/runs/<run_id>/visualizations/<path:artifact_key>")
def run_visualization(run_id, artifact_key):
    try:
        _, root = run_output_directory(run_id)
    except SessionError:
        abort(404)
    path = _visualization_record(root, artifact_key)
    if path is None:
        abort(404)
    is_html = path.suffix.lower() in (".html", ".htm")
    response = make_response(send_file(path, mimetype="text/html" if is_html else "image/svg+xml", as_attachment=request.args.get("download") == "1", download_name=path.name, conditional=True))
    response.headers["X-Content-Type-Options"] = "nosniff"
    if is_html:
        response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox allow-scripts; script-src 'unsafe-inline' 'unsafe-eval' data:; style-src 'unsafe-inline' data:; img-src data: blob:; font-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
    else:
        response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


@gui_blueprint.get("/api/runs/<run_id>/device-view")
def run_device_view(run_id):
    try:
        session, root = run_output_directory(run_id)
    except SessionError:
        return jsonify({"status": "UNAVAILABLE", "message": "Run session not found."}), 404
    report = read_run_report(root, "latest_stage2_report.json") or {}
    baseline = report.get("baseline_summary", {})
    preserved = baseline.get("preserved_artifacts", {}) if isinstance(baseline, dict) else {}
    record = preserved.get("routed_netlist") if isinstance(preserved, dict) else None
    utilization = baseline.get("physical_resources", {}).get("native_utilization", {}) if isinstance(baseline, dict) else {}
    if not isinstance(record, dict) or not isinstance(record.get("path"), str):
        return jsonify({"status": "UNAVAILABLE", "message": "The run report does not index a routed nextpnr netlist."})
    try:
        from finalization.artifact_manager import validate_artifact_record
        record = validate_artifact_record(record, root)
        with Path(record["path"]).open("r", encoding="utf-8") as stream:
            netlist = json.load(stream)
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return jsonify({"status": "UNAVAILABLE", "message": "The indexed placement artifact is missing or failed integrity validation."})
    placements = []
    resources = {"LUT": 0, "Flip-flop": 0, "DSP": 0, "BRAM": 0}
    modules = netlist.get("modules", {}) if isinstance(netlist, dict) else {}
    for module in modules.values() if isinstance(modules, dict) else []:
        cells = module.get("cells", {}) if isinstance(module, dict) else {}
        for name, cell in cells.items() if isinstance(cells, dict) else []:
            attrs = cell.get("attributes", {}) if isinstance(cell, dict) else {}
            bel = attrs.get("NEXTPNR_BEL", "")
            match = re.fullmatch(r"X(\d+)/Y(\d+)/(.+)", str(bel))
            if not match:
                continue
            cell_type = str(cell.get("type", "unknown"))
            category = "Logic"
            if cell_type in ("ICESTORM_LC", "TRELLIS_COMB"):
                category = "LUT"
                resources["LUT"] += 1
                params = cell.get("parameters", {})
                if cell_type == "ICESTORM_LC" and isinstance(params, dict) and str(params.get("DFF_ENABLE", "0")).strip("0"):
                    resources["Flip-flop"] += 1
            elif cell_type in ("SB_DFF", "SB_DFFE", "TRELLIS_FF", "TRELLIS_DPR16X4"):
                category = "Flip-flop"
                resources["Flip-flop"] += 1
            elif cell_type in ("SB_MAC16", "MULT18X18D"):
                category = "DSP"
                resources["DSP"] += 1
            elif cell_type in ("ICESTORM_RAM", "SB_RAM40_4K", "DP16KD"):
                category = "BRAM"
                resources["BRAM"] += 1
            placements.append({"x": int(match.group(1)), "y": int(match.group(2)), "bel": match.group(3), "cell": str(name), "type": cell_type, "category": category})
    if not placements:
        return jsonify({"status": "UNAVAILABLE", "message": "No placed BEL coordinates were found in the indexed nextpnr netlist. No synthetic grid is shown."})
    safe_utilization = {}
    if isinstance(utilization, dict):
        for name, values in utilization.items():
            if isinstance(values, dict) and all(isinstance(values.get(k), (int, float)) for k in ("used", "available", "remaining")):
                safe_utilization[str(name)] = {k: values[k] for k in ("used", "available", "remaining")} | ({"utilization_percent": values["utilization_percent"]} if isinstance(values.get("utilization_percent"), (int, float)) else {})
    response = jsonify({"status": "AVAILABLE", "family": (session.get("target") or {}).get("family"), "device": (session.get("target") or {}).get("device"), "placements": placements, "resource_counts": resources, "resource_utilization": safe_utilization, "routing_paths": "UNAVAILABLE: route strings do not provide validated physical routing coordinates in this view."})
    if request.args.get("download") == "1":
        response.headers["Content-Disposition"] = f'attachment; filename="{run_id}-placement.json"'
    response.headers["Cache-Control"] = "no-store"
    return response


def indexed_run_artifacts(root):
    export_report = read_run_report(root, "stage3/latest_export.json") or {}
    visualization_report = read_run_report(root, "stage3/latest_visualization_report.json") or {}
    records = []
    seen = set()
    groups = (export_report.get("exported_files", {}), visualization_report.get("visualization_artifacts", {}))
    for group in groups:
        if not isinstance(group, dict):
            continue
        for label, record in group.items():
            if not isinstance(record, dict) or not isinstance(record.get("path"), str):
                continue
            path = Path(record["path"])
            if not path.is_absolute():
                path = root / path
            try:
                resolved = path.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if root not in resolved.parents or not resolved.is_file() or resolved in seen:
                continue
            seen.add(resolved)
            records.append({"label": str(label).replace("_", " ").title(), "name": resolved.name, "path": str(resolved), "size": resolved.stat().st_size})
    return records


@gui_blueprint.get("/runs/<run_id>/downloads")
def run_downloads(run_id):
    try:
        session, root = run_output_directory(run_id)
    except SessionError:
        return "Run session not found.", 404
    return render_template("downloads.html", active_page="downloads", run_id=run_id, session=session, artifacts=indexed_run_artifacts(root))


@gui_blueprint.get("/runs/<run_id>/artifacts/<path:artifact_name>")
def download_run_artifact(run_id, artifact_name):
    try:
        _, root = run_output_directory(run_id)
    except SessionError:
        abort(404)
    for record in indexed_run_artifacts(root):
        if record["name"] == artifact_name and Path(record["path"]).name == artifact_name:
            return send_file(record["path"], as_attachment=True, download_name=artifact_name)
    abort(404)


# ==========================================
# RUN STATUS API
# ==========================================

@gui_blueprint.get("/api/runs/<run_id>/status")
def run_status(run_id):

    try:

        status = get_execution_status(run_id)

        return jsonify({

            "status": "SUCCESS",

            "execution": status

        })

    except SessionError:

        return jsonify({

            "status": "ERROR",

            "message": "Run session not found."

        }), 404

    except Exception:

        return jsonify({

            "status": "ERROR",

            "message": (
                "Unable to retrieve execution status."
            )

        }), 500


# ==========================================
# LIVE EXECUTION LOG API
# ==========================================

@gui_blueprint.get("/api/runs/<run_id>/logs")
def run_logs(run_id):

    try:

        raw_limit = request.args.get(
            "limit",
            "100"
        )

        try:

            limit = int(raw_limit)

        except (TypeError, ValueError):

            raise ExecutionManagerError(
                "Invalid log line limit."
            )

        logs = get_execution_logs(

            run_id,

            max_lines=limit

        )

        return jsonify({

            "status": "SUCCESS",

            "logs": logs

        })

    except SessionError:

        return jsonify({

            "status": "ERROR",

            "message": "Run session not found."

        }), 404

    except ExecutionManagerError as error:

        return jsonify({

            "status": "ERROR",

            "message": str(error)

        }), 400

    except Exception:

        return jsonify({

            "status": "ERROR",

            "message": (
                "Unable to retrieve execution logs."
            )

        }), 500


# ==========================================
# EXECUTION QUEUE API
# ==========================================

@gui_blueprint.get("/api/execution/queue")
def execution_queue():

    try:

        queue = get_execution_queue_summary()

        return jsonify({

            "status": "SUCCESS",

            "queue": queue

        })

    except Exception:

        return jsonify({

            "status": "ERROR",

            "message": (
                "Unable to retrieve execution queue."
            )

        }), 500


# ==========================================
# RUN ANALYSIS SUBMISSION
# ==========================================

import json

from werkzeug.exceptions import RequestEntityTooLarge

from gui.input_manager import (
    prepare_run_inputs,
    InputManagerError
)

from gui.input_validator import (
    InputValidationError
)

from gui.execution_manager import (
    submit_run
)

from gui.session_manager import (
    update_session
)

from flask import url_for


# ==========================================
# MULTIPART CONFIGURATION PARSING
# ==========================================

def parse_submission_configuration():

    if request.mimetype != "multipart/form-data":

        raise InputValidationError(
            "Expected multipart form data."
        )

    configurations = request.form.getlist(
        "configuration"
    )

    if len(configurations) != 1:

        raise InputValidationError(
            "Exactly one configuration is required."
        )

    raw_configuration = configurations[0]

    if not raw_configuration.strip():

        raise InputValidationError(
            "Run configuration is missing."
        )

    try:

        configuration = json.loads(
            raw_configuration
        )

    except json.JSONDecodeError:

        raise InputValidationError(
            "Invalid configuration JSON."
        )

    if not isinstance(configuration, dict):

        raise InputValidationError(
            "Configuration must be a JSON object."
        )

    return configuration


# ==========================================
# SINGLE FILE RETRIEVAL
# ==========================================

def get_single_submission_file(field_name):

    files = request.files.getlist(
        field_name
    )

    if len(files) > 1:

        raise InputValidationError(
            f"Only one {field_name} is allowed."
        )

    if not files:

        return None

    uploaded_file = files[0]

    if not uploaded_file.filename:

        raise InputValidationError(
            f"Invalid {field_name} filename."
        )

    return uploaded_file


# ==========================================
# RUN SUBMISSION ENDPOINT
# ==========================================

@gui_blueprint.post("/api/runs")
def create_analysis_run():

    run_id = None

    try:

        # ----------------------------------
        # Parse submitted configuration.
        # ----------------------------------

        configuration = (
            parse_submission_configuration()
        )

        allowed_file_fields = {

            "rtl_files",

            "testbench",

            "constraint_file"

        }

        unexpected_fields = (

            set(request.files.keys())

            - allowed_file_fields

        )

        if unexpected_fields:

            raise InputValidationError(
                "Unexpected uploaded file fields."
            )

        # ----------------------------------
        # Retrieve actual uploaded files.
        # ----------------------------------

        rtl_uploads = request.files.getlist(
            "rtl_files"
        )

        for uploaded_file in rtl_uploads:

            if not uploaded_file.filename:

                raise InputValidationError(
                    "Invalid RTL filename."
                )

        testbench_upload = (
            get_single_submission_file(
                "testbench"
            )
        )

        constraint_upload = (
            get_single_submission_file(
                "constraint_file"
            )
        )

        # ----------------------------------
        # Validate design source.
        # ----------------------------------

        design = configuration.get("design")

        if not isinstance(design, dict):

            raise InputValidationError(
                "Design configuration is missing."
            )

        source = design.get("source")

        if current_app.config.get("FPGA_PUBLIC_MODE"):
            if source != "BUILT_IN_SAMPLE":
                raise InputValidationError("Public hosted mode accepts trusted built-in samples only.")
            if request.files:
                raise InputValidationError("File uploads are disabled in public hosted mode.")

        if source == "BUILT_IN_SAMPLE":

            if rtl_uploads or testbench_upload is not None:

                raise InputValidationError(
                    "Built-in samples cannot include "
                    "additional uploaded RTL or testbench files."
                )

        elif source == "UPLOADED_RTL":

            if not rtl_uploads:

                raise InputValidationError(
                    "At least one RTL file is required."
                )

        else:

            raise InputValidationError(
                "Invalid design source."
            )

        # ----------------------------------
        # Prepare isolated run inputs.
        # ----------------------------------

        prepared = prepare_run_inputs(

            configuration,

            rtl_uploads=rtl_uploads,

            testbench_upload=testbench_upload,

            constraint_upload=constraint_upload

        )

        run_id = prepared["run_id"]

        if prepared["status"] != "READY":

            raise ExecutionManagerError(
                "Run preparation did not complete."
            )

        # ----------------------------------
        # Submit background execution.
        # ----------------------------------

        submission = submit_run(run_id)

        if submission["submission_status"] != "SUCCESS":

            raise ExecutionManagerError(
                "Run submission failed."
            )

        # ----------------------------------
        # Return run information.
        # ----------------------------------

        return jsonify({

            "status": "SUCCESS",

            "message": (
                "Run submitted successfully."
            ),

            "run_id": run_id,

            "execution_status":
                submission["session"]["status"],

            "progress_url": url_for(

                "gui.run_progress",

                run_id=run_id

            ),

            "status_url": url_for(

                "gui.run_status",

                run_id=run_id

            ),

            "logs_url": url_for(

                "gui.run_logs",

                run_id=run_id

            ),

            "deployment_ready": False,

            "automatic_deployment_allowed": False

        }), 202

    except RequestEntityTooLarge:

        return jsonify({

            "status": "ERROR",

            "message": (
                "Upload exceeds the maximum "
                "allowed request size."
            )

        }), 413

    except (
        InputValidationError,
        InputManagerError
    ) as error:

        return jsonify({

            "status": "ERROR",

            "message": str(error)

        }), 400

    except Exception as error:

        # Mark a prepared but unsubmitted
        # session as failed.

        if run_id is not None:

            try:

                session = load_session(run_id)

                if session["status"] == "READY":

                    update_session(

                        run_id,

                        status="FAILED",

                        current_stage="SUBMISSION_FAILURE",

                        message="Run submission failed.",

                        error=str(error)

                    )

            except Exception:

                pass

        return jsonify({

            "status": "ERROR",

            "message": (
                "Unable to prepare or submit "
                "the analysis run."
            ),

            "run_id": run_id

        }), 500
