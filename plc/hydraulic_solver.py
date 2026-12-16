"""Small dependency-free pressure/flow solver for hydraulic networks.

The solver uses modified nodal analysis: one pressure variable per non-boundary
junction and one flow variable per element. This keeps branch conservation and
component pressure laws in the same system, including closed loops and reverse
flow through passive elements.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal


EdgeKind = Literal["resistance", "darcy", "pump", "ideal", "fixed_flow", "closed"]


@dataclass(frozen=True)
class HydraulicEdge:
    edge_id: str
    start: str
    end: str
    kind: EdgeKind
    max_flow_lpm: float = math.inf
    min_flow_lpm: float = -math.inf
    resistance_kpa_per_lpm2: float = 0.0
    static_head_kpa: float = 0.0
    diameter_mm: float = 50.0
    length_m: float = 10.0
    roughness_mm: float = 0.045
    minor_loss_coefficient: float = 0.0
    head_kpa: float = 0.0
    curve_model: Literal["constant_head", "quadratic"] = "constant_head"
    rated_flow_lpm: float = math.inf
    fixed_flow_lpm: float = 0.0


@dataclass(frozen=True)
class HydraulicSolution:
    pressures_kpa: dict[str, float]
    flows_lpm: dict[str, float]
    iterations: int
    residual: float


class HydraulicSolveError(ValueError):
    """Raised when the network is invalid, underdetermined, or does not converge."""


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve a dense system using partial-pivot Gaussian elimination."""
    size = len(rhs)
    augmented = [row[:] + [value] for row, value in zip(matrix, rhs)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-14:
            raise HydraulicSolveError("hydraulic network equations are singular")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        for index in range(column, size + 1):
            augmented[column][index] /= divisor
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            for index in range(column, size + 1):
                augmented[row][index] -= factor * augmented[column][index]
    return [augmented[row][size] for row in range(size)]


def _darcy_pressure_drop_kpa(edge: HydraulicEdge, flow_lpm: float) -> float:
    """Signed Darcy-Weisbach friction plus equivalent local loss for water."""
    flow_m3_s = abs(flow_lpm) / 60000.0
    if flow_m3_s == 0.0:
        return 0.0
    diameter_m = edge.diameter_mm / 1000.0
    roughness_m = edge.roughness_mm / 1000.0
    area_m2 = math.pi * diameter_m * diameter_m / 4.0
    velocity_m_s = flow_m3_s / area_m2
    density_kg_m3 = 998.2
    viscosity_pa_s = 1.002e-3
    reynolds = density_kg_m3 * velocity_m_s * diameter_m / viscosity_pa_s
    relative_roughness = roughness_m / diameter_m
    inverse_sqrt = -1.8 * math.log10(
        (relative_roughness / 3.7) ** 1.11 + 6.9 / reynolds
    )
    turbulent_factor = 1.0 / (inverse_sqrt * inverse_sqrt)
    laminar_factor = 64.0 / reynolds
    if reynolds <= 2300.0:
        friction_factor = laminar_factor
    elif reynolds >= 4000.0:
        friction_factor = turbulent_factor
    else:
        blend = (reynolds - 2300.0) / (4000.0 - 2300.0)
        friction_factor = laminar_factor * (1.0 - blend) + turbulent_factor * blend
    major_pa = (friction_factor * edge.length_m / diameter_m
                * density_kg_m3 * velocity_m_s * velocity_m_s / 2.0)
    minor_pa = (edge.minor_loss_coefficient * density_kg_m3
                * velocity_m_s * velocity_m_s / 2.0)
    return math.copysign((major_pa + minor_pa) / 1000.0, flow_lpm)


def _darcy_flow_for_pressure_drop(edge: HydraulicEdge, pressure_drop_kpa: float) -> float:
    """Invert the monotone Darcy law to provide a stable Newton starting point."""
    target = abs(pressure_drop_kpa)
    if target == 0.0:
        return 0.0
    upper = (edge.max_flow_lpm if math.isfinite(edge.max_flow_lpm)
             else max(1.0, abs(edge.min_flow_lpm) if math.isfinite(edge.min_flow_lpm) else 1.0))
    upper = max(upper, 1e-6)
    while _darcy_pressure_drop_kpa(edge, upper) < target and upper < 1e7:
        upper *= 2.0
    low = 0.0
    for _ in range(64):
        middle = (low + upper) / 2.0
        if _darcy_pressure_drop_kpa(edge, middle) < target:
            low = middle
        else:
            upper = middle
    return math.copysign((low + upper) / 2.0, pressure_drop_kpa)


def _validate_edge(edge: HydraulicEdge) -> None:
    if not edge.edge_id or not edge.start or not edge.end or edge.start == edge.end:
        raise HydraulicSolveError("each edge needs an ID and two distinct pressure nodes")
    numeric = (edge.max_flow_lpm, edge.min_flow_lpm,
               edge.resistance_kpa_per_lpm2, edge.static_head_kpa,
               edge.head_kpa, edge.rated_flow_lpm, edge.fixed_flow_lpm)
    darcy_geometry = (edge.diameter_mm, edge.length_m, edge.roughness_mm,
                      edge.minor_loss_coefficient)
    if any(not math.isfinite(value) for value in darcy_geometry):
        raise HydraulicSolveError(f"edge '{edge.edge_id}' contains invalid geometry")
    if any(math.isnan(value) for value in numeric):
        raise HydraulicSolveError(f"edge '{edge.edge_id}' contains a NaN parameter")
    empty_interval = edge.max_flow_lpm < edge.min_flow_lpm
    zero_capacity = (edge.max_flow_lpm == edge.min_flow_lpm
                     and edge.kind not in {"closed", "fixed_flow"})
    if (empty_interval or zero_capacity
            or edge.resistance_kpa_per_lpm2 < 0.0
            or edge.rated_flow_lpm <= 0.0
            or edge.head_kpa < 0.0):
        raise HydraulicSolveError(f"edge '{edge.edge_id}' has invalid bounds or parameters")
    if edge.kind == "resistance" and edge.resistance_kpa_per_lpm2 <= 0.0:
        raise HydraulicSolveError(f"resistance edge '{edge.edge_id}' needs positive resistance")
    if edge.kind == "darcy" and (
            edge.diameter_mm <= 0.0 or edge.length_m <= 0.0
            or edge.roughness_mm < 0.0 or edge.minor_loss_coefficient < 0.0):
        raise HydraulicSolveError(f"Darcy edge '{edge.edge_id}' has invalid geometry or loss coefficient")
    if edge.kind == "pump" and edge.max_flow_lpm <= 0.0:
        raise HydraulicSolveError(f"pump edge '{edge.edge_id}' needs positive capacity")
    if edge.kind == "fixed_flow" and not edge.min_flow_lpm <= edge.fixed_flow_lpm <= edge.max_flow_lpm:
        raise HydraulicSolveError(f"fixed flow for edge '{edge.edge_id}' exceeds its limits")


def _edge_pressure_law_residual(edge: HydraulicEdge, start_pressure: float,
                                end_pressure: float, flow: float) -> float:
    """Return the signed constitutive residual before applying flow bounds."""
    if edge.kind == "ideal":
        return start_pressure - end_pressure
    if edge.kind == "resistance":
        return (start_pressure - end_pressure - edge.static_head_kpa
                - edge.resistance_kpa_per_lpm2 * flow * abs(flow))
    if edge.kind == "darcy":
        return (start_pressure - end_pressure - edge.static_head_kpa
                - _darcy_pressure_drop_kpa(edge, flow))
    if edge.kind == "pump":
        if edge.curve_model == "quadratic":
            curve = edge.head_kpa * max(0.0, 1.0 - (flow / edge.rated_flow_lpm) ** 2)
        else:
            curve = edge.head_kpa
        return end_pressure - start_pressure - curve
    if edge.kind == "fixed_flow":
        return flow - edge.fixed_flow_lpm
    return flow


def solve_hydraulic_network(
    edges: list[HydraulicEdge] | tuple[HydraulicEdge, ...],
    fixed_pressures_kpa: dict[str, float],
    *,
    initial_pressures_kpa: dict[str, float] | None = None,
    tolerance: float = 1e-7,
    max_iterations: int = 60,
) -> HydraulicSolution:
    """Solve arbitrary connected pressure networks with monotone element laws.

    Passive resistance follows `static_head + K*q*abs(q)`. Darcy edges calculate
    flow-dependent friction with `64/Re` in laminar flow, Haaland in turbulent
    flow, and continuous interpolation through the transition range. Optional
    local-loss K uses the same velocity. Pump edges satisfy a constant-head or
    quadratic curve.
    Flow limits are active constraints rather than post-solve clipping.
    """
    if not edges:
        raise HydraulicSolveError("hydraulic network must contain at least one edge")
    if not fixed_pressures_kpa:
        raise HydraulicSolveError("hydraulic network needs at least one fixed-pressure boundary")
    if len({edge.edge_id for edge in edges}) != len(edges):
        raise HydraulicSolveError("hydraulic edge IDs must be unique")
    for edge in edges:
        _validate_edge(edge)
    if any(not math.isfinite(value) for value in fixed_pressures_kpa.values()):
        raise HydraulicSolveError("fixed pressures must be finite")

    nodes = {node for edge in edges for node in (edge.start, edge.end)}
    if not set(fixed_pressures_kpa) <= nodes:
        raise HydraulicSolveError("fixed-pressure boundary references an unknown node")
    free_nodes = sorted(nodes - set(fixed_pressures_kpa))
    pressure_index = {node: index for index, node in enumerate(free_nodes)}
    edge_index = {edge.edge_id: len(free_nodes) + index for index, edge in enumerate(edges)}
    dimension = len(free_nodes) + len(edges)
    if dimension == 0:
        raise HydraulicSolveError("hydraulic network has no solvable variables")

    max_head = max((edge.head_kpa for edge in edges if edge.kind == "pump"), default=0.0)
    boundary_mean = sum(fixed_pressures_kpa.values()) / len(fixed_pressures_kpa)
    guess_head = max((abs(value - boundary_mean) for value in fixed_pressures_kpa.values()), default=0.0)
    pressure_guess = (initial_pressures_kpa or {})
    values = [pressure_guess.get(node, boundary_mean + max_head * 0.5 + guess_head * 0.25)
              for node in free_nodes]

    # A high downstream reservoir can bias the mean far above the pump's
    # shut-off head. Seed the discharge from its actual suction boundary so
    # unreachable branches start closed and reachable ones remain solvable.
    for edge in edges:
        if (edge.kind == "pump" and edge.start in fixed_pressures_kpa
                and edge.end in pressure_index and edge.end not in pressure_guess):
            index = pressure_index[edge.end]
            values[index] = min(values[index], fixed_pressures_kpa[edge.start] + edge.head_kpa)

    def pressure(node: str, state: list[float]) -> float:
        return fixed_pressures_kpa[node] if node in fixed_pressures_kpa else state[pressure_index[node]]

    def flow_value(edge: HydraulicEdge, state: list[float]) -> float:
        return state[edge_index[edge.edge_id]]

    def edge_residual(edge: HydraulicEdge, state: list[float]) -> float:
        flow = flow_value(edge, state)
        start_pressure, end_pressure = pressure(edge.start, state), pressure(edge.end, state)
        if edge.kind == "closed":
            return flow
        if edge.kind == "fixed_flow":
            return flow - edge.fixed_flow_lpm
        law_residual = _edge_pressure_law_residual(
            edge, start_pressure, end_pressure, flow
        )
        bound_tolerance = max(1e-8, tolerance * 10.0) * max(1.0, abs(flow))
        pump = edge.kind == "pump"
        pushes_above_maximum = law_residual < 0.0 if pump else law_residual > 0.0
        pushes_below_minimum = law_residual > 0.0 if pump else law_residual < 0.0
        if math.isfinite(edge.max_flow_lpm):
            if flow > edge.max_flow_lpm + bound_tolerance:
                return flow - edge.max_flow_lpm
            if flow >= edge.max_flow_lpm - bound_tolerance and pushes_above_maximum:
                return flow - edge.max_flow_lpm
        if math.isfinite(edge.min_flow_lpm):
            if flow < edge.min_flow_lpm - bound_tolerance:
                return flow - edge.min_flow_lpm
            if flow <= edge.min_flow_lpm + bound_tolerance and pushes_below_minimum:
                return flow - edge.min_flow_lpm
        return law_residual

    def validate_active_flow_bounds(state: list[float]) -> None:
        """Reject bound solutions whose pressure residual pushes back inside the limit."""
        for edge in edges:
            if edge.kind in {"closed", "fixed_flow"} or edge.min_flow_lpm == edge.max_flow_lpm:
                continue
            flow = flow_value(edge, state)
            start_pressure, end_pressure = pressure(edge.start, state), pressure(edge.end, state)
            law_residual = _edge_pressure_law_residual(
                edge, start_pressure, end_pressure, flow
            )
            bound_scale = max(1.0, abs(flow),
                              abs(edge.max_flow_lpm) if math.isfinite(edge.max_flow_lpm) else 0.0,
                              abs(edge.min_flow_lpm) if math.isfinite(edge.min_flow_lpm) else 0.0)
            bound_tolerance = max(1e-7, tolerance * 10.0) * bound_scale
            pressure_tolerance = max(1e-6, tolerance * 10.0) * max(
                1.0, edge.head_kpa, abs(edge.static_head_kpa), abs(law_residual)
            )
            at_upper = math.isfinite(edge.max_flow_lpm) and (
                flow >= edge.max_flow_lpm - bound_tolerance
            )
            at_lower = math.isfinite(edge.min_flow_lpm) and (
                flow <= edge.min_flow_lpm + bound_tolerance
            )
            if edge.kind == "pump":
                invalid_upper = at_upper and law_residual > pressure_tolerance
                invalid_lower = at_lower and law_residual < -pressure_tolerance
            else:
                invalid_upper = at_upper and law_residual < -pressure_tolerance
                invalid_lower = at_lower and law_residual > pressure_tolerance
            if invalid_upper or invalid_lower:
                bound = edge.max_flow_lpm if invalid_upper else edge.min_flow_lpm
                side = "maximum" if invalid_upper else "minimum"
                raise HydraulicSolveError(
                    f"edge '{edge.edge_id}' violates {side} flow complementarity "
                    f"at {bound:g} L/min"
                )

    flow_scale = {
        node: max(1.0, sum(
            edge.max_flow_lpm if math.isfinite(edge.max_flow_lpm) else 1000.0
            for edge in edges if edge.start == node or edge.end == node
        ))
        for node in free_nodes
    }
    pressure_scale = {
        edge.edge_id: max(1.0, abs(edge.static_head_kpa), edge.head_kpa)
        for edge in edges
    }

    def residual(state: list[float]) -> list[float]:
        result = [0.0] * dimension
        for node in free_nodes:
            result[pressure_index[node]] = 0.0
        for edge in edges:
            flow = flow_value(edge, state)
            if edge.start in pressure_index:
                result[pressure_index[edge.start]] += flow
            if edge.end in pressure_index:
                result[pressure_index[edge.end]] -= flow
            edge_value = edge_residual(edge, state)
            flow_limited = (flow > edge.max_flow_lpm or flow < edge.min_flow_lpm
                            or edge.kind in {"closed", "fixed_flow"})
            edge_scale = (max(1.0, abs(edge.max_flow_lpm)
                              if math.isfinite(edge.max_flow_lpm) else 1.0)
                          if flow_limited else pressure_scale[edge.edge_id])
            result[edge_index[edge.edge_id]] = edge_value / edge_scale
        for node in free_nodes:
            result[pressure_index[node]] /= flow_scale[node]
        return result

    # Initialize branch flows from the current pressure guess when possible.
    for edge in edges:
        index = edge_index[edge.edge_id]
        delta = pressure(edge.start, values) - pressure(edge.end, values) - edge.static_head_kpa
        if edge.kind == "resistance":
            estimate = math.copysign(math.sqrt(abs(delta) / edge.resistance_kpa_per_lpm2), delta)
        elif edge.kind == "darcy":
            estimate = _darcy_flow_for_pressure_drop(edge, delta)
        elif edge.kind == "pump":
            estimate = max(0.0, edge.max_flow_lpm * 0.25)
        elif edge.kind == "fixed_flow":
            estimate = edge.fixed_flow_lpm
        else:
            estimate = 0.0
        values.append(min(edge.max_flow_lpm, max(edge.min_flow_lpm, estimate)))

    def norm(items: list[float]) -> float:
        return max((abs(value) for value in items), default=0.0)

    for iteration in range(1, max_iterations + 1):
        current = residual(values)
        current_norm = norm(current)
        if current_norm <= tolerance:
            validate_active_flow_bounds(values)
            return HydraulicSolution(
                pressures_kpa={**fixed_pressures_kpa,
                               **{node: values[index] for node, index in pressure_index.items()}},
                flows_lpm={
                    edge.edge_id: (0.0 if abs(flow_value(edge, values)) < 1e-7
                                   else flow_value(edge, values))
                    for edge in edges
                },
                iterations=iteration - 1,
                residual=current_norm,
            )

        jacobian = [[0.0] * dimension for _ in range(dimension)]
        for column in range(dimension):
            step = 1e-6 * max(1.0, abs(values[column]))
            shifted = values[:]
            shifted[column] += step
            shifted_residual = residual(shifted)
            for row in range(dimension):
                jacobian[row][column] = (shifted_residual[row] - current[row]) / step
        try:
            delta = _solve_linear(jacobian, [-value for value in current])
        except HydraulicSolveError:
            raise

        accepted = False
        multiplier = 1.0
        for _ in range(24):
            candidate = [value + multiplier * change for value, change in zip(values, delta)]
            candidate_norm = norm(residual(candidate))
            if candidate_norm < current_norm:
                values = candidate
                accepted = True
                break
            multiplier *= 0.5
        if not accepted:
            raise HydraulicSolveError(
                f"hydraulic network did not converge (residual {current_norm:.6g})"
            )

    final_residual = norm(residual(values))
    raise HydraulicSolveError(
        f"hydraulic network exceeded {max_iterations} iterations (residual {final_residual:.6g})"
    )
