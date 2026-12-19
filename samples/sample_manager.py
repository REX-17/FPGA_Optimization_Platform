import json
import math
import re

from copy import deepcopy
from pathlib import Path


SAMPLES_DIR = Path(__file__).resolve().parent

REGISTRY_PATH = SAMPLES_DIR / "sample_registry.json"

SUPPORTED_EXTENSIONS = {".v", ".sv"}

SUPPORTED_DEVICES = {
    "ECP5": {
        "LFE5U-12F",
        "LFE5U-25F",
        "LFE5U-45F",
        "LFE5U-85F"
    },
    "iCE40": {
        "LP384",
        "LP1K",
        "LP4K",
        "LP8K",
        "HX1K",
        "HX4K",
        "HX8K",
        "UP3K",
        "UP5K"
    }
}

SUPPORTED_OBJECTIVES = {
    "performance",
    "area",
    "balanced"
}


def resolve_sample_file(relative_path):

    if not isinstance(relative_path, str):

        raise ValueError(
            "Invalid sample file reference."
        )

    relative = Path(relative_path)

    if relative.is_absolute():

        raise ValueError(
            "Absolute sample paths are not allowed."
        )

    path = (SAMPLES_DIR / relative).resolve()

    if SAMPLES_DIR.resolve() not in path.parents:

        raise ValueError(
            "Sample file is outside the sample directory."
        )

    if not path.is_file():

        raise FileNotFoundError(
            f"Sample file not found: {path}"
        )

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:

        raise ValueError(
            f"Unsupported sample file format: {path}"
        )

    if path.stat().st_size == 0:

        raise ValueError(
            f"Sample file is empty: {path}"
        )

    return path


def validate_module_name(name):

    if not isinstance(name, str):

        raise ValueError(
            "Invalid module name."
        )

    if not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_$]*",
        name
    ):

        raise ValueError(
            f"Invalid module name: {name}"
        )

    return name


def validate_recommended_settings(settings):

    if not isinstance(settings, dict):

        raise ValueError(
            "Invalid recommended settings."
        )

    family = settings.get("family")

    device = settings.get("device")

    frequency = settings.get(
        "target_frequency_mhz"
    )

    objective = settings.get(
        "optimisation_objective"
    )

    if family not in SUPPORTED_DEVICES:

        raise ValueError(
            f"Unsupported FPGA family: {family}"
        )

    if device not in SUPPORTED_DEVICES[family]:

        raise ValueError(
            f"Unsupported FPGA device: {device}"
        )

    if (
        not isinstance(frequency, (int, float))
        or isinstance(frequency, bool)
        or not math.isfinite(frequency)
        or frequency <= 0
    ):

        raise ValueError(
            "Target frequency must be positive and finite."
        )

    if objective not in SUPPORTED_OBJECTIVES:

        raise ValueError(
            f"Invalid optimization goal: {objective}"
        )

    return deepcopy(settings)


def validate_sample(sample):

    if not isinstance(sample, dict):

        raise ValueError(
            "Invalid sample entry."
        )

    required_fields = (
        "id",
        "name",
        "difficulty",
        "description",
        "learning_objectives",
        "rtl_files",
        "testbench",
        "top_module",
        "testbench_top_module",
        "recommended_settings",
        "parameters"
    )

    for field in required_fields:

        if field not in sample:

            raise ValueError(
                f"Missing sample field: {field}"
            )

    sample_id = sample["id"]

    if (
        not isinstance(sample_id, str)
        or not re.fullmatch(
            r"[a-z0-9_]+",
            sample_id
        )
    ):

        raise ValueError(
            f"Invalid sample ID: {sample_id}"
        )

    for field in ("name", "description"):

        if (
            not isinstance(sample[field], str)
            or not sample[field].strip()
        ):

            raise ValueError(
                f"Invalid sample field: {field}"
            )

    if sample["difficulty"] not in (
        "Beginner",
        "Intermediate",
        "Advanced"
    ):

        raise ValueError(
            f"Invalid difficulty: {sample_id}"
        )

    objectives = sample["learning_objectives"]

    if (
        not isinstance(objectives, list)
        or not objectives
        or not all(
            isinstance(item, str) and item.strip()
            for item in objectives
        )
    ):

        raise ValueError(
            f"Invalid learning objectives: {sample_id}"
        )

    rtl_files = sample["rtl_files"]

    if (
        not isinstance(rtl_files, list)
        or not rtl_files
    ):

        raise ValueError(
            f"No RTL files specified: {sample_id}"
        )

    resolved_rtl = [
        resolve_sample_file(file)
        for file in rtl_files
    ]

    if len(resolved_rtl) != len(set(resolved_rtl)):

        raise ValueError(
            f"Duplicate RTL files: {sample_id}"
        )

    testbench = resolve_sample_file(
        sample["testbench"]
    )

    if testbench in resolved_rtl:

        raise ValueError(
            "Testbench cannot also be an RTL input."
        )

    sample_directory = (
        SAMPLES_DIR / sample_id
    ).resolve()

    for path in resolved_rtl + [testbench]:

        if sample_directory not in path.parents:

            raise ValueError(
                f"File outside its sample directory: {path}"
            )

    validate_module_name(
        sample["top_module"]
    )

    validate_module_name(
        sample["testbench_top_module"]
    )

    validate_recommended_settings(
        sample["recommended_settings"]
    )

    parameters = sample["parameters"]

    if not isinstance(parameters, dict):

        raise ValueError(
            f"Invalid parameters: {sample_id}"
        )

    for name, value in parameters.items():

        validate_module_name(name)

        if (
            not isinstance(value, int)
            or isinstance(value, bool)
        ):

            raise ValueError(
                f"Invalid parameter value: {name}"
            )

    return deepcopy(sample)


def load_sample_registry():

    if not REGISTRY_PATH.is_file():

        raise FileNotFoundError(
            "Sample registry not found."
        )

    with REGISTRY_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:

        registry = json.load(file)

    if not isinstance(registry, dict):

        raise ValueError(
            "Invalid sample registry."
        )

    if registry.get("schema_version") != "1.0":

        raise ValueError(
            "Unsupported sample registry version."
        )

    samples = registry.get("samples")

    if (
        not isinstance(samples, list)
        or not samples
    ):

        raise ValueError(
            "Sample registry contains no designs."
        )

    validated_samples = []

    sample_ids = set()

    for sample in samples:

        validated = validate_sample(sample)

        sample_id = validated["id"]

        if sample_id in sample_ids:

            raise ValueError(
                f"Duplicate sample ID: {sample_id}"
            )

        sample_ids.add(sample_id)

        validated_samples.append(validated)

    return {
        "schema_version": "1.0",
        "samples": validated_samples
    }


def list_samples():

    registry = load_sample_registry()

    summaries = []

    for sample in registry["samples"]:

        summaries.append({
            "id": sample["id"],
            "name": sample["name"],
            "difficulty": sample["difficulty"],
            "description": sample["description"],
            "learning_objectives":
                deepcopy(sample["learning_objectives"]),
            "rtl_file_count":
                len(sample["rtl_files"]),
            "testbench_available": True,
            "recommended_settings":
                deepcopy(sample["recommended_settings"])
        })

    return summaries


def get_sample(sample_id):

    registry = load_sample_registry()

    for sample in registry["samples"]:

        if sample["id"] == sample_id:

            return deepcopy(sample)

    raise ValueError(
        f"Unknown sample design: {sample_id}"
    )


def load_sample(sample_id):

    sample = get_sample(sample_id)

    rtl_files = [
        str(resolve_sample_file(file))
        for file in sample["rtl_files"]
    ]

    testbench = str(
        resolve_sample_file(
            sample["testbench"]
        )
    )

    return {
        "source": "BUILT_IN_SAMPLE",

        "sample_id": sample["id"],

        "name": sample["name"],

        "description": sample["description"],

        "difficulty": sample["difficulty"],

        "learning_objectives":
            deepcopy(sample["learning_objectives"]),

        "rtl_files": rtl_files,

        "rtl_file_count": len(rtl_files),

        "testbench": testbench,

        "top_module": sample["top_module"],

        "testbench_top_module":
            sample["testbench_top_module"],

        "recommended_settings":
            deepcopy(sample["recommended_settings"]),

        "parameter_defaults":
            deepcopy(sample["parameters"]),

        "parameter_overrides": {},

        "parameter_exploration_ranges": {},

        "constraint_file": None,

        "analysis_only": True,

        "run_functional_simulation": True,

        "deployment_ready": False,

        "automatic_deployment_allowed": False
    }


def get_sample_library_summary():

    samples = list_samples()

    return {
        "library_status": "AVAILABLE",

        "sample_count": len(samples),

        "total_rtl_files": sum(
            sample["rtl_file_count"]
            for sample in samples
        ),

        "total_testbenches": sum(
            sample["testbench_available"]
            for sample in samples
        ),

        "difficulty_counts": {
            difficulty: sum(
                sample["difficulty"] == difficulty
                for sample in samples
            )

            for difficulty in (
                "Beginner",
                "Intermediate",
                "Advanced"
            )
        },

        "samples": samples
    }


def print_sample_library():

    summary = get_sample_library_summary()

    print("\n" + "=" * 60)

    print("BUILT-IN SAMPLE RTL LIBRARY")

    print("=" * 60)

    for index, sample in enumerate(
        summary["samples"],
        start=1
    ):

        print(
            f"\n{index}. {sample['name']} "
            f"({sample['difficulty']})"
        )

        print(
            f"   {sample['description']}"
        )

        print(
            f"   RTL files: "
            f"{sample['rtl_file_count']}"
        )

        print("   Testbench: Available")

    print("\n" + "-" * 60)

    print(
        "Total sample designs:",
        summary["sample_count"]
    )

    print(
        "Total RTL files:",
        summary["total_rtl_files"]
    )

    print(
        "Total testbenches:",
        summary["total_testbenches"]
    )

    print(
        "Library status:",
        summary["library_status"]
    )


if __name__ == "__main__":

    print_sample_library()