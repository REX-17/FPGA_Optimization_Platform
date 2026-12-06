from pathlib import Path


def get_rtl_files():
    print("\nEnter RTL file paths.")
    print("For multiple files, separate paths using commas.")

    user_input = input("RTL file path(s): ")

    file_paths = [
        Path(path.strip().strip('"')).resolve()
        for path in user_input.split(",")
        if path.strip()
    ]

    if not file_paths:
        raise ValueError("No RTL files provided.")

    for path in file_paths:

        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        if path.suffix.lower() not in [".v", ".sv"]:
            raise ValueError(f"Unsupported file format: {path}")

        if path.stat().st_size == 0:
            raise ValueError(f"Empty RTL file: {path}")

    print("\nRTL files validated successfully.")

    return file_paths


import re


def get_top_module():

    top_module = input(
        "\nEnter RTL top module name "
        "(press Enter for automatic detection): "
    ).strip()

    if not top_module:
        return None

    if not re.fullmatch(
        r"[a-zA-Z_][a-zA-Z0-9_$]*",
        top_module
    ):
        raise ValueError("Invalid top module name.")

    return top_module