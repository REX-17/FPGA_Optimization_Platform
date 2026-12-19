
import math

from pathlib import Path

import plotly.graph_objects as go


COLORS = {
    "baseline": "#64748B",
    "final": "#2563EB",
    "target": "#D97706",
    "used": "#2563EB",
    "remaining": "#CBD5E1",
    "selected": "#059669",
    "candidate": "#64748B",
    "pareto": "#0D9488",
    "negative": "#DC2626"
}


def is_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def unavailable(reason):

    return {
        "status": "NOT_AVAILABLE",
        "reason": reason
    }


def configure_figure(
    figure,
    title,
    x_title=None,
    y_title=None
):

    figure.update_layout(
        title=title,
        template="plotly_white",
        font=dict(
            family="Arial",
            size=13
        ),
        xaxis_title=x_title,
        yaxis_title=y_title,
        margin=dict(
            l=65,
            r=40,
            t=85,
            b=75
        ),
        height=520,
        hoverlabel=dict(
            namelength=-1
        ),
        legend=dict(
            orientation="h",
            y=-0.2
        )
    )

    return figure


def save_figure(
    figure,
    output_path,
    title,
    metadata=None
):

    path = Path(output_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    figure.write_html(
        str(path),
        include_plotlyjs=True,
        full_html=True,
        config={
            "responsive": True,
            "displaylogo": False,
            "scrollZoom": True
        }
    )

    if not path.is_file():

        raise RuntimeError(
            f"Visualization was not generated: {path}"
        )

    if path.stat().st_size == 0:

        raise RuntimeError(
            f"Visualization is empty: {path}"
        )

    return {
        "status": "COMPLETED",

        "title": title,

        "path": str(path.resolve()),

        "format": "HTML",

        "interactive": True,

        "metadata": metadata or {}
    }


def get_native_resources(data, scope):

    resources = data.get(
        "resources", {}
    ).get(scope, {})

    return {
        item["resource"]: item

        for item in resources.get(
            "native_resources", []
        )

        if isinstance(item, dict)
        and item.get("resource")
    }


def generate_resource_utilization(
    data,
    scope,
    output_path
):

    resources = get_native_resources(
        data,
        scope
    )

    names = []

    used = []

    remaining = []

    percentages = []

    for name, resource in resources.items():

        count = resource.get("used")

        capacity = resource.get("available")

        if not (
            is_number(count)
            and is_number(capacity)
            and capacity > 0
            and count >= 0
        ):

            continue

        names.append(name)

        used.append(
            count / capacity * 100
        )

        remaining.append(
            max(capacity - count, 0)
            / capacity * 100
        )

        percentages.append([
            count,
            capacity
        ])

    if not names:

        return unavailable(
            "Physical resource utilization unavailable."
        )

    figure = go.Figure()

    figure.add_trace(
        go.Bar(
            name="Used",
            x=names,
            y=used,
            customdata=percentages,
            marker_color=COLORS["used"],
            hovertemplate=(
                "%{x}<br>"
                "Used: %{customdata[0]}<br>"
                "Capacity: %{customdata[1]}<br>"
                "Utilization: %{y:.3f}%"
                "<extra></extra>"
            )
        )
    )

    figure.add_trace(
        go.Bar(
            name="Remaining capacity",
            x=names,
            y=remaining,
            marker_color=COLORS["remaining"],
            hovertemplate=(
                "%{x}<br>"
                "Remaining: %{y:.3f}%"
                "<extra></extra>"
            )
        )
    )

    title = (
        f"{scope.title()} FPGA Resource Utilization"
    )

    configure_figure(
        figure,
        title,
        "FPGA resource",
        "Capacity utilization (%)"
    )

    figure.update_layout(
        barmode="stack"
    )

    figure.add_hline(
        y=100,
        line_dash="dash",
        line_color=COLORS["target"],
        annotation_text="Device capacity"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "scope": scope,
            "resource_count": len(names),
            "measurement": "PHYSICAL_UTILIZATION"
        }
    )


def generate_resource_comparison(
    data,
    output_path
):

    baseline = get_native_resources(
        data,
        "baseline"
    )

    final = get_native_resources(
        data,
        "final"
    )

    names = sorted(
        set(baseline) & set(final)
    )

    valid_names = []

    baseline_values = []

    final_values = []

    for name in names:

        values = []

        for source in (baseline, final):

            used = source[name].get("used")

            capacity = source[name].get(
                "available"
            )

            if not (
                is_number(used)
                and is_number(capacity)
                and used >= 0
                and capacity > 0
            ):

                break

            values.append(
                used / capacity * 100
            )

        if len(values) == 2:

            valid_names.append(name)

            baseline_values.append(values[0])

            final_values.append(values[1])

    if not valid_names:

        return unavailable(
            "Comparable resource utilization unavailable."
        )

    figure = go.Figure()

    figure.add_bar(
        name="Baseline",
        x=valid_names,
        y=baseline_values,
        marker_color=COLORS["baseline"]
    )

    figure.add_bar(
        name="Final",
        x=valid_names,
        y=final_values,
        marker_color=COLORS["final"]
    )

    title = "Baseline vs Final Resource Utilization"

    configure_figure(
        figure,
        title,
        "FPGA resource",
        "Utilization (%)"
    )

    figure.update_layout(
        barmode="group"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "resource_count": len(valid_names)
        }
    )


def generate_primitive_comparison(
    data,
    output_path,
    resource_type="physical"
):

    field = (
        f"{resource_type}_primitive_counts"
    )

    resources = data.get("resources", {})

    baseline = resources.get(
        "baseline", {}
    ).get(field, {})

    final = resources.get(
        "final", {}
    ).get(field, {})

    if not baseline and not final:

        return unavailable(
            f"{resource_type.title()} primitive data unavailable."
        )

    names = sorted(
        set(baseline) | set(final)
    )

    figure = go.Figure()

    for scope, counts in (
        ("baseline", baseline),
        ("final", final)
    ):

        if not counts:
            continue

        values = [
            counts.get(name, 0)
            for name in names
        ]

        figure.add_bar(
            name=scope.title(),
            x=names,
            y=values,
            marker_color=COLORS[scope]
        )

    title = (
        f"{resource_type.title()} Primitive Comparison"
    )

    configure_figure(
        figure,
        title,
        "Primitive type",
        "Primitive count"
    )

    figure.update_layout(
        barmode="group"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "resource_type": resource_type,
            "primitive_types": len(names)
        }
    )


def generate_frequency_comparison(
    data,
    output_path
):

    timing = data.get("timing", {})

    labels = []

    values = []

    colors = []

    for scope in ("baseline", "final"):

        metrics = timing.get(scope, {})

        value = metrics.get(
            "achieved_fmax_mhz"
        )

        if is_number(value) and value > 0:

            labels.append(scope.title())

            values.append(value)

            colors.append(COLORS[scope])

    if not values:

        return unavailable(
            "Achieved Fmax data unavailable."
        )

    figure = go.Figure()

    figure.add_bar(
        x=labels,
        y=values,
        marker_color=colors,
        text=[
            f"{value:.3f} MHz"
            for value in values
        ],
        textposition="auto"
    )

    requirements = data.get(
        "requirements"
    ) or {}

    target = requirements.get(
        "target_frequency_mhz"
    )

    if not is_number(target):

        target = timing.get(
            "baseline", {}
        ).get("target_frequency_mhz")

    if is_number(target) and target > 0:

        figure.add_hline(
            y=target,
            line_dash="dash",
            line_color=COLORS["target"],
            annotation_text=(
                f"Target: {target:.3f} MHz"
            )
        )

    title = "Target Frequency and Achieved Fmax"

    configure_figure(
        figure,
        title,
        "Implementation",
        "Frequency (MHz)"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "target_frequency_mhz": target,
            "measurement_type":
                "POST_ROUTE_TIMING_ESTIMATION",
            "full_timing_signoff": False
        }
    )


def generate_timing_margin(
    data,
    output_path
):

    timing = data.get("timing", {})

    labels = []

    values = []

    for scope in ("baseline", "final"):

        value = timing.get(
            scope, {}
        ).get("timing_margin_ns")

        if is_number(value):

            labels.append(scope.title())

            values.append(value)

    if not values:

        return unavailable(
            "Timing margin data unavailable."
        )

    figure = go.Figure()

    figure.add_bar(
        x=labels,
        y=values,
        marker_color=[
            COLORS["selected"]
            if value >= 0
            else COLORS["negative"]
            for value in values
        ],
        text=[
            f"{value:.3f} ns"
            for value in values
        ],
        textposition="auto"
    )

    figure.add_hline(
        y=0,
        line_dash="dash",
        line_color=COLORS["target"]
    )

    title = "Implementation Timing Margins"

    configure_figure(
        figure,
        title,
        "Implementation",
        "Timing margin (ns)"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "full_timing_signoff": False
        }
    )


def generate_critical_path(
    data,
    scope,
    output_path
):

    metrics = data.get(
        "timing", {}
    ).get(scope, {})

    path = metrics.get(
        "critical_synchronous_path"
    ) or {}

    path_type = "CRITICAL_SYNCHRONOUS_PATH"

    if not path:

        path = metrics.get(
            "longest_reported_path"
        ) or {}

        path_type = "LONGEST_REPORTED_PATH"

    if not isinstance(path, dict):

        return unavailable(
            "Critical path information unavailable."
        )

    segments = []

    for field in (
        "segments",
        "path",
        "path_segments"
    ):

        if isinstance(path.get(field), list):

            segments = path[field]

            break

    labels = []

    delays = []

    details = []

    for index, segment in enumerate(
        segments,
        start=1
    ):

        if not isinstance(segment, dict):
            continue

        delay = segment.get("delay_ns")

        if not is_number(delay):

            delay = segment.get("delay")

        if not is_number(delay):
            continue

        label = segment.get(
            "type", "Segment"
        )

        labels.append(
            f"{index}: {label}"
        )

        delays.append(delay)

        details.append(
            str(segment)
        )

    if not delays:

        for field, value in path.items():

            if (
                field.endswith("_delay_ns")
                and field not in (
                    "total_delay_ns",
                    "path_delay_ns",
                    "cumulative_delay_ns",
                    "critical_path_delay_ns"
                )
                and is_number(value)
            ):

                labels.append(
                    field.replace(
                        "_delay_ns", ""
                    ).replace("_", " ").title()
                )

                delays.append(value)

                details.append(field)

    if not delays:

        return unavailable(
            "No supported path delay breakdown available."
        )

    figure = go.Figure()

    figure.add_bar(
        x=labels,
        y=delays,
        customdata=details,
        marker_color=COLORS[scope],
        hovertemplate=(
            "%{x}<br>"
            "Delay: %{y:.4f} ns<br>"
            "%{customdata}"
            "<extra></extra>"
        )
    )

    title = (
        f"{scope.title()} "
        + path_type.replace("_", " ").title()
    )

    configure_figure(
        figure,
        title,
        "Reported path component",
        "Delay (ns)"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "scope": scope,
            "path_type": path_type,
            "component_count": len(delays),
            "component_labels": labels,
            "component_delays_ns": delays,
            "plotted_delay_sum_ns": sum(delays),
            "reported_total_delay_ns": path.get("total_delay_ns"),
            "full_timing_signoff": False
        }
    )


def generate_candidate_performance(
    data,
    output_path
):

    optimization = data.get(
        "optimization", {}
    )

    selected = optimization.get(
        "selected_candidate_id"
    )

    candidates = optimization.get(
        "candidates", []
    )

    names = []

    frequencies = []

    colors = []

    statuses = []

    for candidate in candidates:

        name = candidate.get("candidate_id")

        frequency = candidate.get(
            "achieved_fmax_mhz"
        )

        if not name:
            continue

        if not (
            is_number(frequency)
            and frequency > 0
        ):

            continue

        names.append(str(name))

        frequencies.append(frequency)

        colors.append(
            COLORS["selected"]
            if name == selected
            else COLORS["candidate"]
        )

        statuses.append(
            candidate.get(
                "requirement_status",
                "UNKNOWN"
            )
        )

    if not names:

        return unavailable(
            "Candidate performance data unavailable."
        )

    figure = go.Figure()

    figure.add_bar(
        x=names,
        y=frequencies,
        marker_color=colors,
        customdata=statuses,
        hovertemplate=(
            "Candidate: %{x}<br>"
            "Fmax: %{y:.3f} MHz<br>"
            "Requirements: %{customdata}"
            "<extra></extra>"
        )
    )

    title = "Exploration Candidate Performance"

    configure_figure(
        figure,
        title,
        "Candidate",
        "Achieved Fmax (MHz)"
    )

    figure.update_xaxes(
        type="category"
    )

    return save_figure(
        figure,
        output_path,
        title,
        {
            "candidate_count": len(names),
            "selected_candidate_id": selected
        }
    )


def calculate_pareto_front(points):

    frontier = []

    for point in points:

        dominated = False

        for other in points:

            if other is point:
                continue

            better_or_equal = (
                other["resource_count"]
                <= point["resource_count"]

                and other["frequency_mhz"]
                >= point["frequency_mhz"]
            )

            strictly_better = (
                other["resource_count"]
                < point["resource_count"]

                or other["frequency_mhz"]
                > point["frequency_mhz"]
            )

            if better_or_equal and strictly_better:

                dominated = True

                break

        if not dominated:

            frontier.append(point)

    return sorted(
        frontier,
        key=lambda point: (
            point["resource_count"],
            point["frequency_mhz"]
        )
    )


def generate_pareto_visualizations(
    data,
    output_directory
):

    optimization = data.get(
        "optimization", {}
    )

    candidates = optimization.get(
        "candidates", []
    )

    selected = optimization.get(
        "selected_candidate_id"
    )

    groups = optimization.get(
        "comparison_groups", []
    )

    candidate_lookup = {
        item["candidate_id"]: item

        for item in candidates

        if item.get("candidate_id")
    }

    results = {}

    for index, group in enumerate(
        groups,
        start=1
    ):

        if not isinstance(group, dict):
            continue

        members = group.get("candidate_ids")

        if not isinstance(members, list):

            members = group.get("configurations")

        if not isinstance(members, list):

            members = group.get("candidates")

        if not isinstance(members, list):
            continue

        points = []

        for member in members:

            if isinstance(member, dict):

                candidate_id = member.get(
                    "candidate_id"
                )

            else:

                candidate_id = member

            candidate = candidate_lookup.get(
                candidate_id
            )

            if not candidate:
                continue

            if candidate.get(
                "requirement_status"
            ) != "PASS":

                continue

            if candidate.get(
                "functional_verification_status"
            ) == "FAIL":

                continue

            frequency = candidate.get(
                "achieved_fmax_mhz"
            )

            resources = candidate.get(
                "resources", {}
            )

            count = resources.get(
                "total_mapped_cells"
            )

            if not (
                is_number(frequency)
                and frequency > 0
                and is_number(count)
                and count >= 0
            ):

                continue

            points.append({
                "candidate_id": candidate_id,

                "frequency_mhz": frequency,

                "resource_count": count
            })

        if len(points) < 2:
            continue

        frontier = calculate_pareto_front(
            points
        )

        figure = go.Figure()

        figure.add_trace(
            go.Scatter(
                x=[
                    point["resource_count"]
                    for point in points
                ],
                y=[
                    point["frequency_mhz"]
                    for point in points
                ],
                text=[
                    point["candidate_id"]
                    for point in points
                ],
                mode="markers",
                name="Comparable candidates",
                marker=dict(
                    size=11,
                    color=[
                        COLORS["selected"]
                        if point["candidate_id"]
                        == selected
                        else COLORS["candidate"]

                        for point in points
                    ]
                ),
                hovertemplate=(
                    "%{text}<br>"
                    "Mapped cells: %{x}<br>"
                    "Fmax: %{y:.3f} MHz"
                    "<extra></extra>"
                )
            )
        )

        figure.add_trace(
            go.Scatter(
                x=[
                    point["resource_count"]
                    for point in frontier
                ],
                y=[
                    point["frequency_mhz"]
                    for point in frontier
                ],
                mode="lines+markers",
                name="Two-metric Pareto frontier",
                line=dict(
                    color=COLORS["pareto"],
                    dash="dash"
                ),
                marker=dict(
                    symbol="diamond",
                    size=10
                )
            )
        )

        title = (
            f"Performance–Resource Trade-off "
            f"– Comparison Group {index}"
        )

        configure_figure(
            figure,
            title,
            "Total mapped cells (lower is better)",
            "Achieved Fmax (MHz)"
        )

        name = f"pareto_group_{index}"

        results[name] = save_figure(
            figure,
            Path(output_directory)
            / f"{name}.html",
            title,
            {
                "candidate_count": len(points),

                "frontier_candidate_ids": [
                    point["candidate_id"]
                    for point in frontier
                ],

                "comparison_group_index": index,
                "plotted_points": points,

                "frontier_type":
                    "VISUALIZATION_TWO_METRIC",

                "replaces_optimizer_ranking": False
            }
        )

    return results


def generate_candidate_ranking(data, output_directory):
    """Display reported ranks and scores independently for each group."""
    optimization = data.get("optimization", {})
    selected = optimization.get("selected_candidate_id")
    results = {}
    for index, group in enumerate(optimization.get("comparison_groups", []), 1):
        if not isinstance(group, dict):
            continue
        rows = []
        for item in group.get("configurations", []):
            if not isinstance(item, dict) or not item.get("candidate_id"):
                continue
            rank = item.get("rank")
            score = item.get("objective_score")
            rows.append({
                "candidate_id": item["candidate_id"],
                "rank": rank if is_number(rank) and rank > 0 else None,
                "objective_score": score if is_number(score) else None,
                "ranking_status": item.get("ranking_status", "UNKNOWN"),
                "ranking_reason": item.get("ranking_reason") or "",
                "selected": item["candidate_id"] == selected
            })
        if not rows:
            continue
        rows.sort(key=lambda row: (row["rank"] is None, row["rank"] or 0, row["candidate_id"]))
        ranked = [row for row in rows if row["rank"] is not None]
        figure = go.Figure()
        # A table preserves unranked entries without inventing zero scores.
        figure.add_trace(go.Table(
            header=dict(values=["Candidate", "Rank", "Objective score", "Ranking status", "Selected"]),
            cells=dict(values=[
                [row["candidate_id"] for row in rows],
                [row["rank"] if row["rank"] is not None else "Not ranked" for row in rows],
                [f'{row["objective_score"]:.6g}' if row["objective_score"] is not None else "N/A" for row in rows],
                [row["ranking_status"] for row in rows],
                ["Yes" if row["selected"] else "No" for row in rows]
            ], height=28),
            domain=dict(y=[0, 0.45] if ranked else [0, 1])
        ))
        if ranked:
            figure.add_trace(go.Bar(
                x=[row["candidate_id"] for row in ranked],
                y=[row["rank"] for row in ranked],
                marker_color=[COLORS["selected"] if row["selected"] else COLORS["candidate"] for row in ranked],
                customdata=[row["ranking_reason"] for row in ranked],
                hovertemplate="%{x}<br>Rank: %{y}<br>%{customdata}<extra></extra>"
            ))
        title = f"Optimizer Candidate Ranking – Comparison Group {index}"
        configure_figure(figure, title)
        figure.update_layout(height=max(620, 320 + 30 * len(rows)), showlegend=False)
        if ranked:
            figure.update_yaxes(domain=[0.56, 1], title="Reported rank (1 is best)", dtick=1)
            figure.update_xaxes(type="category", anchor="y")
        name = f"candidate_ranking_group_{index}"
        results[name] = save_figure(figure, Path(output_directory) / f"{name}.html", title, {
            "comparison_group_index": index,
            "ranking_source": "OPTIMIZER_REPORTED",
            "ranked_count": len(ranked),
            "candidates": rows
        })
    return results


def generate_performance_visualizations(
    data,
    output_directory
):

    directory = Path(output_directory)

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    results = {}

    for scope in ("baseline", "final"):

        name = f"{scope}_resource_utilization"

        results[name] = (
            generate_resource_utilization(
                data,
                scope,
                directory / f"{name}.html"
            )
        )

        name = f"{scope}_critical_path"

        results[name] = generate_critical_path(
            data,
            scope,
            directory / f"{name}.html"
        )

    results["resource_comparison"] = (
        generate_resource_comparison(
            data,
            directory / "resource_comparison.html"
        )
    )

    for resource_type in (
        "logical",
        "physical"
    ):

        name = (
            f"{resource_type}_primitive_comparison"
        )

        results[name] = (
            generate_primitive_comparison(
                data,
                directory / f"{name}.html",
                resource_type
            )
        )

    results["frequency_comparison"] = (
        generate_frequency_comparison(
            data,
            directory / "frequency_comparison.html"
        )
    )

    results["timing_margin"] = (
        generate_timing_margin(
            data,
            directory / "timing_margin.html"
        )
    )

    results["candidate_performance"] = (
        generate_candidate_performance(
            data,
            directory / "candidate_performance.html"
        )
    )

    ranking = generate_candidate_ranking(data, directory)
    if ranking:
        results.update(ranking)
    else:
        results["candidate_ranking"] = unavailable("Optimizer ranking records unavailable.")

    pareto = generate_pareto_visualizations(
        data,
        directory
    )

    if pareto:

        results.update(pareto)

    else:

        results["pareto_tradeoff"] = unavailable(
            "Insufficient comparable candidate metrics."
        )

    completed = sum(
        item["status"] == "COMPLETED"

        for item in results.values()
    )

    return {
        "status": "COMPLETED"
        if completed else "NOT_AVAILABLE",

        "generated_chart_count": completed,

        "charts": results,

        "full_timing_signoff": False,

        "physical_hardware_validated": False,

        "deployment_ready": False
    }


def print_performance_summary(result):

    print("\n" + "=" * 65)

    print("PERFORMANCE AND OPTIMIZATION VISUALIZATION")

    print("=" * 65)

    for name, chart in result["charts"].items():

        print(f"\n{name}:")

        print("  Status:", chart["status"])

        if chart["status"] == "COMPLETED":

            print("  File:", chart["path"])

        else:

            print(
                "  Reason:",
                chart.get("reason")
            )

    print(
        "\nGenerated charts:",
        result["generated_chart_count"]
    )

    print("=" * 65)
