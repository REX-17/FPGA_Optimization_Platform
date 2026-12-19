
import re

from pathlib import Path
from collections import defaultdict

import plotly.graph_objects as go

from finalization.artifact_manager import (
    validate_artifact_record
)


DEFAULT_SIGNAL_LIMIT = 24

DEFAULT_TRANSITION_LIMIT = 100000

DEFAULT_FILE_SIZE_LIMIT = 100 * 1024 * 1024


TIME_UNITS = {
    "s": 1e9,
    "ms": 1e6,
    "us": 1e3,
    "ns": 1,
    "ps": 1e-3,
    "fs": 1e-6
}


def parse_timescale(value):

    match = re.fullmatch(
        r"(1|10|100)\s*(s|ms|us|ns|ps|fs)",
        value.strip()
    )

    if not match:

        raise ValueError(
            f"Unsupported VCD timescale: {value}"
        )

    magnitude = int(match.group(1))

    unit = match.group(2)

    return {
        "magnitude": magnitude,
        "unit": unit,
        "nanoseconds_per_tick":
            magnitude * TIME_UNITS[unit]
    }


def tokenize_vcd(file):

    for line in file:

        for token in line.split():

            yield token


def read_directive(tokens):

    values = []

    for token in tokens:

        if token == "$end":
            return values

        values.append(token)

    raise ValueError(
        "Unterminated VCD directive."
    )


def normalize_signal_value(value, width):

    value = value.lower()

    if not value:

        raise ValueError(
            "Empty VCD signal value."
        )

    if any(
        bit not in "01xz"
        for bit in value
    ):

        raise ValueError(
            f"Invalid digital value: {value}"
        )

    if len(value) > width:

        raise ValueError(
            "VCD value exceeds signal width."
        )

    if len(value) < width:

        padding = (
            value[0]
            if value[0] in "xz"
            else "0"
        )

        value = value.rjust(
            width,
            padding
        )

    return value


def parse_vcd(
    file_path,
    transition_limit=DEFAULT_TRANSITION_LIMIT,
    file_size_limit=DEFAULT_FILE_SIZE_LIMIT
):

    path = Path(file_path).resolve()

    if not path.is_file():

        raise FileNotFoundError(
            f"VCD file unavailable: {path}"
        )

    if path.stat().st_size == 0:

        raise ValueError(
            "VCD file is empty."
        )

    if path.stat().st_size > file_size_limit:

        raise ValueError(
            "VCD exceeds configured file size limit."
        )

    if transition_limit < 1:

        raise ValueError(
            "Transition limit must be positive."
        )

    scopes = []

    signals = []

    identifiers = {}

    transitions = defaultdict(list)

    timescale = None

    current_time = 0

    end_time = 0

    transition_count = 0

    ignored_variable_count = 0

    truncated = False

    definitions_complete = False

    warnings = []

    with path.open(
        "r",
        encoding="utf-8",
        errors="strict"
    ) as file:

        tokens = iter(
            tokenize_vcd(file)
        )

        # Parse the VCD header.

        for token in tokens:

            if not token.startswith("$"):

                raise ValueError(
                    "Unexpected VCD header token."
                )

            values = read_directive(tokens)

            if token == "$timescale":

                timescale = parse_timescale(
                    " ".join(values)
                )

            elif token == "$scope":

                if len(values) < 2:

                    raise ValueError(
                        "Invalid VCD scope."
                    )

                scopes.append(values[1])

            elif token == "$upscope":

                if not scopes:

                    raise ValueError(
                        "Invalid VCD scope hierarchy."
                    )

                scopes.pop()

            elif token == "$var":

                if len(values) < 4:

                    raise ValueError(
                        "Invalid VCD variable declaration."
                    )

                variable_type = values[0]

                width = int(values[1])

                identifier = values[2]

                reference = " ".join(
                    values[3:]
                )

                if width < 1:

                    raise ValueError(
                        "Invalid signal width."
                    )

                if variable_type in (
                    "real",
                    "realtime",
                    "string"
                ):

                    ignored_variable_count += 1

                    continue

                full_name = ".".join(
                    scopes + [reference]
                )

                signal = {
                    "name": full_name,

                    "reference": reference,

                    "identifier": identifier,

                    "width": width,

                    "variable_type": variable_type,

                    "scope": ".".join(scopes),

                    "hierarchy_depth": len(scopes)
                }

                signals.append(signal)

                if identifier in identifiers:

                    if (
                        identifiers[identifier]["width"]
                        != width
                    ):

                        raise ValueError(
                            "Inconsistent VCD alias width."
                        )

                else:

                    identifiers[identifier] = signal

            elif token == "$enddefinitions":

                definitions_complete = True

                break

        if not definitions_complete:

            raise ValueError(
                "VCD header is incomplete."
            )

        if timescale is None:

            raise ValueError(
                "VCD timescale is missing."
            )

        if not signals:

            raise ValueError(
                "No supported digital signals found."
            )

        # Parse digital value changes.

        for token in tokens:

            if token.startswith("#"):

                timestamp = int(token[1:])

                if timestamp < current_time:

                    raise ValueError(
                        "Non-monotonic VCD timestamps."
                    )

                current_time = timestamp

                end_time = max(
                    end_time,
                    current_time
                )

                continue

            if token in (
                "$dumpvars",
                "$dumpall",
                "$dumpon",
                "$dumpoff",
                "$end"
            ):

                continue

            if token.startswith("$"):

                read_directive(tokens)

                continue

            first = token[0].lower()

            if first in "01xz":

                value = first

                identifier = token[1:]

            elif first == "b":

                value = token[1:]

                identifier = next(
                    tokens,
                    None
                )

            elif first in ("r", "s"):

                # Real and string values are not
                # rendered by the digital viewer.

                next(tokens, None)

                continue

            else:

                raise ValueError(
                    f"Unsupported VCD value token: {token}"
                )

            if not identifier:

                raise ValueError(
                    "Missing VCD signal identifier."
                )

            if identifier not in identifiers:

                continue

            if truncated:

                continue

            width = identifiers[
                identifier
            ]["width"]

            value = normalize_signal_value(
                value,
                width
            )

            history = transitions[
                identifier
            ]

            if history:

                previous_time, previous_value = (
                    history[-1]
                )

                if previous_time == current_time:

                    history[-1] = (
                        current_time,
                        value
                    )

                    continue

                if previous_value == value:

                    continue

            if transition_count >= transition_limit:

                truncated = True

                continue

            history.append((
                current_time,
                value
            ))

            transition_count += 1

    if ignored_variable_count:

        warnings.append(
            f"{ignored_variable_count} unsupported "
            "non-digital variables ignored."
        )

    if truncated:

        warnings.append(
            "Transition limit reached. "
            "Waveform contains partial simulation data."
        )

    return {
        "path": str(path),

        "timescale": timescale,

        "signals": signals,

        "transitions": dict(transitions),

        "signal_count": len(signals),

        "unique_identifier_count":
            len(identifiers),

        "transition_count": transition_count,

        "end_time_ticks": end_time,

        "end_time_ns": (
            end_time
            * timescale["nanoseconds_per_tick"]
        ),

        "truncated": truncated,

        "warnings": warnings
    }


def signal_priority(signal):

    name = signal[
        "reference"
    ].lower()

    base_name = name.split()[0]

    if base_name in (
        "clk",
        "clock",
        "i_clk",
        "sys_clk"
    ):

        priority = 0

    elif base_name in (
        "rst",
        "reset",
        "rst_n",
        "reset_n",
        "aresetn"
    ):

        priority = 1

    elif base_name in (
        "q",
        "y",
        "out",
        "data_out",
        "valid",
        "ready",
        "done"
    ):

        priority = 2

    else:

        priority = 3

    return (
        signal["hierarchy_depth"],
        priority,
        signal["name"]
    )


def select_signals(
    parsed,
    signal_limit=DEFAULT_SIGNAL_LIMIT,
    requested_signals=None
):

    if signal_limit < 1:

        raise ValueError(
            "Signal limit must be positive."
        )

    signals = parsed["signals"]

    if requested_signals is not None:

        if isinstance(requested_signals, str):

            raise ValueError(
                "Requested signals must be a list."
            )

        lookup = {
            signal["name"]: signal
            for signal in signals
        }

        selected = []

        for name in requested_signals:

            if name not in lookup:

                raise ValueError(
                    f"Requested signal unavailable: {name}"
                )

            selected.append(
                lookup[name]
            )

    else:

        selected = sorted(
            signals,
            key=signal_priority
        )

    unique = []

    seen = set()

    for signal in selected:

        identifier = signal[
            "identifier"
        ]

        if identifier in seen:

            continue

        seen.add(identifier)

        unique.append(signal)

    return unique[:signal_limit]


def format_bus_value(
    value,
    radix="hex"
):

    if radix not in (
        "binary",
        "hex",
        "decimal"
    ):

        raise ValueError(
            f"Unsupported radix: {radix}"
        )

    if any(
        bit in "xz"
        for bit in value
    ):

        return value.upper()

    if radix == "binary":

        return "0b" + value

    number = int(value, 2)

    if radix == "decimal":

        return str(number)

    digits = max(
        1,
        (len(value) + 3) // 4
    )

    return (
        "0x"
        + format(number, f"0{digits}X")
    )


def build_intervals(
    history,
    end_time,
    width
):

    history = list(history)

    if not history:

        return [
            (0, end_time, "x" * width)
        ]

    if history[0][0] > 0:

        history.insert(
            0,
            (0, "x" * width)
        )

    intervals = []

    for index, (start, value) in enumerate(
        history
    ):

        if index + 1 < len(history):

            stop = history[
                index + 1
            ][0]

        else:

            stop = end_time

        if stop < start:

            raise ValueError(
                "Invalid waveform interval."
            )

        intervals.append((
            start,
            stop,
            value
        ))

    return intervals


def scalar_level(value):

    if value == "0":

        return 0.15

    if value == "1":

        return 0.85

    return 0.5


def add_scalar_waveform(
    figure,
    signal,
    intervals,
    offset,
    scale
):

    x_values = []

    y_values = []

    hover_values = []

    for start, stop, value in intervals:

        level = (
            offset
            + scalar_level(value)
        )

        x_values.extend([
            start * scale,
            stop * scale
        ])

        y_values.extend([
            level,
            level
        ])

        hover_values.extend([
            value.upper(),
            value.upper()
        ])

    figure.add_trace(
        go.Scatter(
            x=x_values,

            y=y_values,

            mode="lines",

            line=dict(
                color="#059669",
                width=2
            ),

            name=signal["name"],

            customdata=hover_values,

            hovertemplate=(
                signal["name"]
                + "<br>Time: %{x:.6g} ns"
                + "<br>Value: %{customdata}"
                + "<extra></extra>"
            ),

            showlegend=False
        )
    )

    # Distinguish unknown and high-impedance states.

    for state, color in (
        ("x", "#DC2626"),
        ("z", "#D97706")
    ):

        state_x = []

        state_y = []

        for start, stop, value in intervals:

            if value != state:

                continue

            state_x.extend([
                start * scale,
                stop * scale,
                None
            ])

            state_y.extend([
                offset + 0.5,
                offset + 0.5,
                None
            ])

        if state_x:

            figure.add_trace(
                go.Scatter(
                    x=state_x,

                    y=state_y,

                    mode="lines",

                    line=dict(
                        color=color,
                        width=4,
                        dash="dot"
                    ),

                    name=state.upper(),

                    hovertemplate=(
                        state.upper()
                        + " state"
                        + "<extra></extra>"
                    ),

                    showlegend=False
                )
            )


def add_bus_waveform(
    figure,
    signal,
    intervals,
    offset,
    scale,
    radix
):

    x_values = []

    y_values = []

    hover_values = []

    label_x = []

    label_y = []

    label_text = []

    unknown_x = []

    unknown_y = []

    for start, stop, value in intervals:

        start_ns = start * scale

        stop_ns = stop * scale

        formatted = format_bus_value(
            value,
            radix
        )

        x_values.extend([
            start_ns,
            stop_ns,
            None,
            start_ns,
            stop_ns,
            None,
            start_ns,
            start_ns,
            None
        ])

        y_values.extend([
            offset + 0.2,
            offset + 0.2,
            None,
            offset + 0.8,
            offset + 0.8,
            None,
            offset + 0.2,
            offset + 0.8,
            None
        ])

        hover_values.extend(
            [formatted] * 9
        )

        if any(
            bit in "xz"
            for bit in value
        ):

            unknown_x.extend([
                start_ns,
                stop_ns,
                None
            ])

            unknown_y.extend([
                offset + 0.5,
                offset + 0.5,
                None
            ])

        if stop > start:

            label_x.append(
                (start_ns + stop_ns) / 2
            )

            label_y.append(
                offset + 0.5
            )

            label_text.append(formatted)

    figure.add_trace(
        go.Scatter(
            x=x_values,

            y=y_values,

            mode="lines",

            line=dict(
                color="#2563EB",
                width=2
            ),

            name=signal["name"],

            customdata=hover_values,

            hovertemplate=(
                signal["name"]
                + "<br>Time: %{x:.6g} ns"
                + "<br>Value: %{customdata}"
                + "<extra></extra>"
            ),

            showlegend=False
        )
    )

    if unknown_x:

        figure.add_trace(
            go.Scatter(
                x=unknown_x,

                y=unknown_y,

                mode="lines",

                line=dict(
                    color="#DC2626",
                    width=3,
                    dash="dot"
                ),

                hoverinfo="skip",

                showlegend=False
            )
        )

    # Avoid overcrowding very active buses.

    if len(label_text) <= 100:

        figure.add_trace(
            go.Scatter(
                x=label_x,

                y=label_y,

                text=label_text,

                mode="text",

                textfont=dict(
                    size=10,
                    color="#1E293B"
                ),

                hoverinfo="skip",

                showlegend=False
            )
        )


def render_waveform(
    parsed,
    output_path,
    title,
    signal_limit=DEFAULT_SIGNAL_LIMIT,
    requested_signals=None,
    radix="hex"
):

    if radix not in (
        "binary",
        "hex",
        "decimal"
    ):

        raise ValueError(
            "Invalid waveform radix."
        )

    selected = select_signals(
        parsed,
        signal_limit,
        requested_signals
    )

    if not selected:

        return {
            "status": "NOT_AVAILABLE",

            "reason": "No selected digital signals."
        }

    scale = parsed[
        "timescale"
    ]["nanoseconds_per_tick"]

    end_time = parsed["end_time_ticks"]

    if parsed["truncated"]:

        # Do not extend partial traces to the
        # actual end of the simulation.

        end_time = max(
            (
                history[-1][0]

                for history in parsed[
                    "transitions"
                ].values()

                if history
            ),
            default=0
        )

    figure = go.Figure()

    tick_values = []

    tick_labels = []

    for index, signal in enumerate(
        selected
    ):

        offset = (
            len(selected) - index - 1
        ) * 1.4

        width = signal["width"]

        history = parsed[
            "transitions"
        ].get(
            signal["identifier"],
            []
        )

        intervals = build_intervals(
            history,
            end_time,
            width
        )

        tick_values.append(
            offset + 0.5
        )

        tick_labels.append(
            signal["name"]
        )

        if width == 1:

            add_scalar_waveform(
                figure,
                signal,
                intervals,
                offset,
                scale
            )

        else:

            add_bus_waveform(
                figure,
                signal,
                intervals,
                offset,
                scale,
                radix
            )

        figure.add_hline(
            y=offset - 0.15,

            line_color="#E2E8F0",

            line_width=1
        )

    if parsed["truncated"]:

        title += " — Partial waveform"

    figure.update_layout(
        title=title,

        template="plotly_white",

        height=max(
            420,
            len(selected) * 75 + 150
        ),

        margin=dict(
            l=230,
            r=40,
            t=90,
            b=80
        ),

        font=dict(
            family="Arial",
            size=12
        ),

        xaxis=dict(
            title="Simulation time (ns)",

            rangeslider=dict(
                visible=True
            ),

            showgrid=True
        ),

        yaxis=dict(
            tickmode="array",

            tickvals=tick_values,

            ticktext=tick_labels,

            range=[
                -0.3,
                len(selected) * 1.4
            ],

            fixedrange=True,

            showgrid=False,

            zeroline=False
        ),

        hovermode="closest",

        dragmode="pan"
    )

    figure.add_annotation(
        text=(
            "Green: digital signal | "
            "Blue: bus | "
            "Red: unknown X | "
            "Orange: scalar high impedance Z"
        ),

        xref="paper",

        yref="paper",

        x=0,

        y=1.04,

        showarrow=False,

        font=dict(size=11)
    )

    output_path = Path(
        output_path
    ).resolve()

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    figure.write_html(
        str(output_path),

        include_plotlyjs=True,

        full_html=True,

        config={
            "responsive": True,

            "displaylogo": False,

            "scrollZoom": True
        }
    )

    if (
        not output_path.is_file()
        or output_path.stat().st_size == 0
    ):

        raise RuntimeError(
            "Waveform HTML generation failed."
        )

    warnings = list(
        parsed["warnings"]
    )

    if len(selected) < parsed[
        "unique_identifier_count"
    ]:

        warnings.append(
            "Only selected signals are displayed."
        )

    return {
        "status": "COMPLETED",

        "title": title,

        "path": str(output_path),

        "format": "HTML",

        "interactive": True,

        "source_format": "VCD",

        "timescale": parsed["timescale"],

        "available_signal_count":
            parsed["signal_count"],

        "displayed_signal_count":
            len(selected),

        "displayed_signals": [
            signal["name"]
            for signal in selected
        ],

        "transition_count":
            parsed["transition_count"],

        "simulation_end_time_ns":
            parsed["end_time_ns"],

        "displayed_end_time_ns":
            end_time * scale,

        "radix": radix,

        "truncated": parsed["truncated"],

        "warnings": warnings
    }


def generate_waveform_visualizations(
    data,
    output_directory,
    signal_limit=DEFAULT_SIGNAL_LIMIT,
    transition_limit=DEFAULT_TRANSITION_LIMIT,
    radix="hex"
):

    directory = Path(
        output_directory
    ).resolve()

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    waveform_data = data.get(
        "waveforms", {}
    )

    waveforms = waveform_data.get(
        "waveforms", []
    )

    results = {}

    stage_counts = defaultdict(int)

    allowed_stages = {
        "RTL_FUNCTIONAL",

        "POST_SYNTHESIS_FUNCTIONAL",

        "POST_ROUTE_FUNCTIONAL"
    }

    for waveform in waveforms:

        stage = waveform.get(
            "simulation_stage"
        )

        if stage not in allowed_stages:

            raise ValueError(
                f"Unsupported simulation stage: {stage}"
            )

        if waveform.get(
            "integrity_status"
        ) != "PASSED":

            raise ValueError(
                "Unvalidated waveform artifact."
            )

        reference = waveform[
            "reference"
        ]

        source_path = Path(
            reference["path"]
        ).resolve()

        run_id = data.get(
            "exploration_run_id"
        )

        project_root = Path(__file__).resolve().parent.parent
        output_root = project_root / "outputs"

        if run_id is None:
            if (data.get("report_scope") != "RTL_ANALYSIS_ONLY"
                    or stage != "RTL_FUNCTIONAL"):
                raise ValueError("Missing exploration run identity.")
            allowed_directory = output_root
            if source_path != (output_root / "waveform.vcd").resolve():
                raise ValueError("Unexpected Stage 1 waveform path.")
        else:
            if not isinstance(run_id, str) or not re.fullmatch(
                r"EXPLORATION_\d{8}_\d{6}_\d{6}", run_id
            ):
                raise ValueError("Invalid exploration run identity.")
            allowed_directory = (
                output_root / "exploration" / "runs" / run_id /
                ("rtl_verification" if stage == "RTL_FUNCTIONAL"
                 else "reimplementation")
            )

        validate_artifact_record(
            reference,
            allowed_directory
        )

        if source_path.suffix.lower() != ".vcd":

            raise ValueError(
                "Expected a VCD waveform file."
            )

        stage_counts[stage] += 1

        index = stage_counts[stage]

        name = (
            stage.lower()
            + f"_waveform_{index}"
        )

        parsed = parse_vcd(
            source_path,

            transition_limit=transition_limit
        )

        title = (
            stage.replace(
                "_", " "
            ).title()

            + " Waveform"
        )

        result = render_waveform(
            parsed,

            directory / f"{name}.html",

            title,

            signal_limit=signal_limit,

            radix=radix
        )

        # Confirm that the source remained unchanged.

        validate_artifact_record(
            reference,
            allowed_directory
        )

        result["simulation_stage"] = stage

        result["source_reference"] = reference

        result["timing_simulation"] = False

        results[name] = result

    completed = sum(
        result["status"] == "COMPLETED"

        for result in results.values()
    )

    return {
        "status": "COMPLETED"
        if completed else "NOT_AVAILABLE",

        "generated_waveform_count":
            completed,

        "waveforms": results,

        "source_waveform_count":
            len(waveforms),

        "post_route_timing_simulation_performed":
            False,

        "physical_hardware_validated":
            False,

        "deployment_ready":
            False
    }


def print_waveform_summary(result):

    print("\n" + "=" * 65)

    print("SIMULATION WAVEFORM VISUALIZATION")

    print("=" * 65)

    for name, waveform in result[
        "waveforms"
    ].items():

        print(f"\n{name}:")

        print(
            "  Status:",
            waveform["status"]
        )

        if waveform["status"] == "COMPLETED":

            print(
                "  Available signals:",
                waveform["available_signal_count"]
            )

            print(
                "  Displayed signals:",
                waveform["displayed_signal_count"]
            )

            print(
                "  Simulation duration:",
                waveform["simulation_end_time_ns"],
                "ns"
            )

            print(
                "  File:",
                waveform["path"]
            )

            for warning in waveform[
                "warnings"
            ]:

                print(
                    "  Warning:",
                    warning
                )

    print(
        "\nGenerated waveforms:",
        result["generated_waveform_count"]
    )

    print("=" * 65)
