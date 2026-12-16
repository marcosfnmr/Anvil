"""Physical field simulation. Internal HTTP transport represents signal wiring."""
import hashlib
import json
import logging
import math
import os
import random
import threading
import time
from collections import deque
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from process_dynamics import (Instrument, ThermalLine, ambient_temperature, approach,
                              cycle_balance, thermal_sources)
from hydraulic_solver import HydraulicEdge, HydraulicSolveError, solve_hydraulic_network

FIELD_RUNTIME_CONTRACT_VERSION = 2
LOGGER = logging.getLogger("anvil.field")


class _HydraulicResistance:
    """Series pressure curve combining friction losses and static elevation head."""

    __slots__ = ("quadratic_k", "darcy_pipes", "static_head_kpa")

    def __init__(self, quadratic_k=0.0, darcy_pipes=(), static_head_kpa=0.0):
        self.quadratic_k = float(quadratic_k)
        self.darcy_pipes = tuple(darcy_pipes)
        self.static_head_kpa = float(static_head_kpa)

    def __add__(self, other):
        if isinstance(other, _HydraulicResistance):
            return _HydraulicResistance(
                self.quadratic_k + other.quadratic_k,
                self.darcy_pipes + other.darcy_pipes,
                self.static_head_kpa + other.static_head_kpa,
            )
        return _HydraulicResistance(self.quadratic_k + float(other), self.darcy_pipes,
                                    self.static_head_kpa)

    def __radd__(self, other):
        return self + other

    def pressure_drop(self, flow_lpm):
        flow = max(0.0, float(flow_lpm))
        return self.static_head_kpa + self.quadratic_k * flow * flow + sum(
            FieldEngine._darcy_weisbach_pressure_drop(item, flow)
            for item in self.darcy_pipes
        )

    def has_loss(self):
        return (self.quadratic_k > 0.0 or bool(self.darcy_pipes)
                or self.static_head_kpa != 0.0)


class StaleFieldFrameError(ValueError):
    """A delayed PLC frame arrived after a newer frame from the same node."""


def field_runtime_capabilities():
    """Describe the internal runtime contract used by the Anvil backend."""
    return {
        "contract": "anvil-field-runtime",
        "contract_version": FIELD_RUNTIME_CONTRACT_VERSION,
        "endpoints": ["/snapshot", "/exchange", "/control"],
    }


class FieldEngine:
    def __init__(self, config, clock=time.monotonic):
        contract_version = config.get("contract_version", FIELD_RUNTIME_CONTRACT_VERSION)
        if type(contract_version) is not int or contract_version != FIELD_RUNTIME_CONTRACT_VERSION:
            raise ValueError(f"unsupported field runtime contract version: {contract_version}")
        self.config = config
        self.clock = clock
        self.cycle_gate = threading.Lock()
        self.paused = False
        self.speed = 1.0
        self.tick_credit = 0
        self.clock_epoch = 0
        self.manual_steps = 0
        self.instruments = {}
        self.nodal_error = None
        self.started = clock()
        self.objects = {item["object_id"]: item for item in config["objects"]}
        self.connections = config.get("connections", [])
        self.process_connections = config.get("process_connections", [])
        self.hydraulic_connections = [link for link in self.process_connections
                                      if link["target"]["port"] not in {"measurement", "heat_input"}]
        self.thermal_sources = thermal_sources(self.objects, self.hydraulic_connections)
        self.supply_lines = {
            oid: ThermalLine(item["supply_line_liters"], item.get("feed_temperature_c", 20.0))
            for oid, item in self.objects.items() if item.get("supply_line_liters", 0) > 0
        }
        self.thermal_connections = [link for link in self.process_connections
                                    if link["target"]["port"] == "heat_input"]
        self._ordered_process_connections, self._process_graph_acyclic = self._order_process_connections()
        self._nodal_runtime_solution = None
        self.lock = threading.RLock()
        self.frame_condition = threading.Condition(self.lock)
        self.last_seen = {}
        self.last_output_scan_sequence = {}
        self.last_output_commands = {}
        self.last_bridge_request_sequence = {}
        self.bridge_sessions = {}
        self.retired_bridge_sessions = {}
        self.pending_frames = {}
        self.acknowledged_frames = {}
        self.states = {}
        self.generation = 0
        self.cycle_ms = config.get("cycle_ms", 100)
        if type(self.cycle_ms) is not int or not 10 <= self.cycle_ms <= 5000:
            raise ValueError("cycle_ms must be an integer between 10 and 5000")
        self.bridge_timeout_ms = config.get("bridge_timeout_ms", 2000)
        if type(self.bridge_timeout_ms) is not int or not 100 <= self.bridge_timeout_ms <= 60000:
            raise ValueError("bridge_timeout_ms must be an integer between 100 and 60000")
        self.synchronization_timeout_ms = config.get("synchronization_timeout_ms", 50)
        if type(self.synchronization_timeout_ms) is not int or not 1 <= self.synchronization_timeout_ms <= 5000:
            raise ValueError("synchronization_timeout_ms must be an integer between 1 and 5000")
        self.expected_bridge_nodes = sorted({
            (link["source"] if link["source"]["kind"] == "device" else link["target"])["node_id"]
            for link in self.connections
        })
        self.last_plc_synchronization = {
            "synchronized": not self.expected_bridge_nodes,
            "expected_nodes": len(self.expected_bridge_nodes), "received_nodes": 0,
            "wait_ms": 0,
        }
        self.last_step = self.started
        self.process_cycle_metrics = {
            "period_ms": self.cycle_ms,
            "cycles": 0, "overruns": 0, "skipped_slots": 0,
            "last_duration_ms": 0.0, "max_duration_ms": 0.0,
            "simulated_time_seconds": 0.0,
        }
        self.simulated_time = 0.0
        self._tank_outlet_flow_limits = {}
        self._source_pressure_overrides = {}
        for oid, item in self.objects.items():
            initial = item.get("initial_speed_pct", item.get("initial_opening_pct", item.get("initial_state", False)))
            self.states[oid] = {"command": initial, "state": initial, "fault": False,
                                "override": None, "changed": 0.0, "value": 0.0, "flow": 0.0,
                                "pressure_kpa": 0.0, "pressure_in_kpa": 0.0, "pressure_drop_kpa": 0.0,
                                "opening_pct": initial if item["type"] == "proportional_valve" else 0.0,
                                "speed_pct": initial if item["type"] == "variable_speed_drive" else 0.0,
                                "demand_lpm": item.get("demand_flow_lpm", 0.0),
                                "leak_rate_lpm": item.get("leak_flow_lpm", 0.0),
                                "leak_lpm": 0.0,
                                "split_ratio_pct": item.get("split_ratio_pct", 50.0),
                                "volume_liters": item.get("initial_level_liters", 0.0),
                                "overflow_liters": 0.0, "overflow_lpm": 0.0,
                                "temperature_c": item.get("initial_temperature_c", 20.0),
                                "heat_kw": 0.0,
                                "heat": 0.0,
                                "concentration_mg_l": item.get("initial_concentration_mg_l", 0.0),
                                "process_in": 0.0, "process_out": 0.0, "process_in_a": 0.0, "process_in_b": 0.0,
                                "process_out_a": 0.0, "process_out_b": 0.0,
                                "suction_flow_lpm": 0.0, "suction_pressure_kpa": 0.0,
                                "inflow_lpm": 0.0, "outflow_lpm": 0.0}
        self.sensor_random = {}
        for oid, item in self.objects.items():
            if item["type"] != "analog_sensor":
                continue
            self.instruments[oid] = Instrument()
            seed = item.get("simulation", {}).get("seed")
            if seed is not None:
                material = f"anvil-sensor-noise:{seed}:{oid}".encode("utf-8")
                seed = int.from_bytes(hashlib.sha256(material).digest()[:8], "big")
                # Seeded noise is keyed by generation below. Independent field
                # runtimes therefore reproduce a sample even if their wall
                # clocks or request arrival order differ.
                self.sensor_random[oid] = seed
            else:
                self.sensor_random[oid] = random.Random()
        self.step(fixed_dt_seconds=0.0)

    def _order_process_connections(self):
        """Order acyclic process edges and detect recirculation for fallback."""
        outgoing = {object_id: set() for object_id in self.objects}
        indegree = {object_id: 0 for object_id in self.objects}
        for link in self.hydraulic_connections:
            source_id = link["source"]["object_id"]
            target_id = link["target"]["object_id"]
            if source_id not in outgoing or target_id not in indegree:
                raise ValueError("process connection references an unknown field object")
            if target_id not in outgoing[source_id]:
                outgoing[source_id].add(target_id)
                indegree[target_id] += 1

        object_order = {object_id: index for index, object_id in enumerate(self.objects)}
        ready = [object_id for object_id in self.objects if indegree[object_id] == 0]
        result = []
        while ready:
            source_id = ready.pop(0)
            result.append(source_id)
            for target_id in sorted(outgoing[source_id], key=object_order.__getitem__):
                indegree[target_id] -= 1
                if indegree[target_id] == 0:
                    ready.append(target_id)
        if len(result) != len(self.objects):
            # Preserve supported recirculating scenarios. They use the
            # established bounded iterative propagation below; acyclic graphs
            # use the dependency order and require only one pass.
            return list(self.hydraulic_connections), False
        rank = {object_id: index for index, object_id in enumerate(result)}
        return sorted(self.hydraulic_connections, key=lambda link: (
            rank[link["source"]["object_id"]],
            rank[link["target"]["object_id"]],
        )), True

    def _solve_nodal_process_graph(self, outgoing):
        """Solve supported branched/cyclic pressure networks as one nodal system.

        The adapter deliberately declines unsupported elements/topologies so
        established compatibility behavior remains available while the field
        catalog is migrated to explicit constitutive laws.
        """
        source_link_counts = {}
        for link in self.hydraulic_connections:
            endpoint = (link["source"]["object_id"], link["source"]["port"])
            source_link_counts[endpoint] = source_link_counts.get(endpoint, 0) + 1
        branching = (any(len(links) > 1 for links in outgoing.values())
                     or any(count > 1 for count in source_link_counts.values())
                     or any(item["type"] == "flow_splitter"
                            and item.get("split_mode", "ratio") == "pressure_balanced"
                            for item in self.objects.values()))
        # Keep the established pass for ordinary series graphs. The nodal
        # model now handles branches and cycles when all participating elements
        # have explicit laws below.
        if self._process_graph_acyclic and not branching:
            return None
        if not self.hydraulic_connections:
            return None

        connected_ids = {
            endpoint["object_id"]
            for link in self.hydraulic_connections
            for endpoint in (link["source"], link["target"])
        }
        supported = {
            "pump", "variable_speed_drive", "tank", "pipe", "valve",
            "proportional_valve", "flow_splitter", "flow_mixer", "reactor",
        }
        if any(self.objects[oid]["type"] not in supported for oid in connected_ids):
            return None
        if any(self.objects[oid]["type"] == "flow_splitter"
               and self.objects[oid].get("split_mode", "ratio") != "pressure_balanced"
               for oid in connected_ids):
            return None
        if not any(self.objects[oid]["type"] in {"pump", "variable_speed_drive"}
                   for oid in connected_ids):
            return None
        if not any(self.objects[oid]["type"] == "tank" for oid in connected_ids):
            return None
        if any(self.objects[link["source"]["object_id"]]["type"] == "tank"
               and link["source"]["port"] == "outlet"
               and self.objects[link["target"]["object_id"]]["type"] == "flow_splitter"
               and self.objects[link["target"]["object_id"]].get("split_mode", "ratio") != "pressure_balanced"
               for link in self.hydraulic_connections):
            return None

        class PressureNodes:
            def __init__(self):
                self.parent = {}

            def find(self, node):
                self.parent.setdefault(node, node)
                if self.parent[node] != node:
                    self.parent[node] = self.find(self.parent[node])
                return self.parent[node]

            def union(self, left, right):
                left_root, right_root = self.find(left), self.find(right)
                if left_root != right_root:
                    self.parent[right_root] = left_root

        nodes = PressureNodes()

        def port(object_id, name):
            return f"{object_id}/{name}"

        incoming = {}
        for link in self.hydraulic_connections:
            source, target = link["source"], link["target"]
            if source["port"] == "pressure":
                return None
            source_node = port(source["object_id"], source["port"])
            target_node = port(target["object_id"], target["port"])
            nodes.union(source_node, target_node)
            incoming.setdefault((target["object_id"], target["port"]), []).append(link)

        edge_specs = []
        edge_by_object = {}
        mixer_header_nodes = {}
        for object_id in connected_ids:
            item, state = self.objects[object_id], self.states[object_id]
            kind = item["type"]
            if kind == "flow_mixer":
                header = f"@mixer/{object_id}/header"
                mixer_header_nodes[object_id] = header
                nodes.union(header, port(object_id, "process_in_a"))
                nodes.union(header, port(object_id, "process_in_b"))
                resistance = self._mixer_resistance(item)
                edge_kind = "resistance" if resistance > 0.0 else "ideal"
                edge = HydraulicEdge(
                    f"field:{object_id}", header, port(object_id, "process_out"), edge_kind,
                    resistance_kpa_per_lpm2=resistance,
                )
                edge_specs.append(edge)
                edge_by_object[object_id] = edge
            elif kind == "flow_splitter":
                nodes.union(port(object_id, "process_in"), port(object_id, "process_out_a"))
                nodes.union(port(object_id, "process_in"), port(object_id, "process_out_b"))
            elif kind == "reactor":
                edge = HydraulicEdge(
                    f"field:{object_id}", port(object_id, "process_in"),
                    port(object_id, "process_out"), "ideal",
                )
                edge_specs.append(edge)
                edge_by_object[object_id] = edge
            elif kind == "pipe":
                resistance = (self._pipe_resistance(item)
                              + self._pipe_minor_loss_resistance(item))
                if item.get("loss_model", "nominal") == "darcy_weisbach":
                    edge_kind = "darcy"
                else:
                    edge_kind = "resistance" if resistance > 0.0 else "ideal"
                edge = HydraulicEdge(
                    f"field:{object_id}", port(object_id, "process_in"),
                    port(object_id, "process_out"), edge_kind,
                    max_flow_lpm=item["max_flow_lpm"],
                    resistance_kpa_per_lpm2=resistance,
                    static_head_kpa=self._pipe_elevation_head_kpa(item),
                    diameter_mm=item.get("diameter_mm", 50.0),
                    length_m=item.get("length_m", 10.0),
                    roughness_mm=item.get("roughness_mm", 0.045),
                    minor_loss_coefficient=item.get("minor_loss_coefficient", 0.0),
                )
                edge_specs.append(edge)
                edge_by_object[object_id] = edge
            elif kind in {"valve", "proportional_valve"}:
                rated_flow = item.get("flow_rate_lpm", 0.0)
                resistance = (item.get("pressure_drop_kpa", 0.0) / (rated_flow * rated_flow)
                              if rated_flow > 0.0 else 0.0)
                capacity = max(0.0, self._valve_flow_capacity(object_id))
                edge = HydraulicEdge(
                    f"field:{object_id}", port(object_id, "process_in"),
                    port(object_id, "process_out"), "closed" if capacity == 0 else
                    "resistance" if resistance > 0.0 else "ideal",
                    max_flow_lpm=capacity, min_flow_lpm=0.0,
                    resistance_kpa_per_lpm2=resistance,
                )
                edge_specs.append(edge)
                edge_by_object[object_id] = edge
            elif kind == "pump":
                suction_links = incoming.get((object_id, "suction"), [])
                if len(suction_links) > 1:
                    return None
                suction_node = (port(object_id, "suction") if suction_links
                                else f"@source/{object_id}/ambient")
                nodes.find(suction_node)
                active = bool(state["state"] and not state["fault"])
                if active:
                    has_darcy_pipe = any(
                        self.objects[oid]["type"] == "pipe"
                        and self.objects[oid].get("loss_model") == "darcy_weisbach"
                        for oid in connected_ids
                    )
                    capacity = max(0.0, item.get("flow_max", state["flow"])) \
                        if has_darcy_pipe or suction_links or item.get("curve_model") == "quadratic" \
                        else max(0.0, state["flow"])
                else:
                    capacity = 0.0
                edge = HydraulicEdge(
                    f"field:{object_id}", suction_node, port(object_id, "flow"),
                    "pump" if active else "closed",
                    max_flow_lpm=capacity, min_flow_lpm=0.0,
                    head_kpa=max(0.0, item.get("max_head_kpa", 100.0)) if active else 0.0,
                    curve_model=item.get("curve_model", "constant_head"),
                    rated_flow_lpm=max(1e-12, item.get("flow_max", capacity or 1.0)),
                )
                edge_specs.append(edge)
                edge_by_object[object_id] = edge
            elif kind == "variable_speed_drive":
                speed = max(0.0, min(100.0, state["speed_pct"])) / 100.0
                active = not state["fault"] and speed > 0.0
                capacity = max(0.0, state["flow"]) if active else 0.0
                edge = HydraulicEdge(
                    f"field:{object_id}", f"@source/{object_id}/ambient",
                    port(object_id, "flow"), "pump" if active else "closed",
                    max_flow_lpm=capacity, min_flow_lpm=0.0,
                    head_kpa=item.get("max_head_kpa", 100.0) * speed * speed if active else 0.0,
                    rated_flow_lpm=max(1e-12, capacity or 1.0),
                )
                nodes.find(edge.start)
                edge_specs.append(edge)
                edge_by_object[object_id] = edge

        fixed_pressures = {}

        def bind_pressure(node, value):
            root = nodes.find(node)
            previous = fixed_pressures.get(root)
            if previous is not None and not math.isclose(previous, value, abs_tol=1e-7):
                raise HydraulicSolveError("conflicting fixed-pressure boundaries share a junction")
            fixed_pressures[root] = value

        tank_ports = {}
        tank_outlet_edges = {}
        for object_id in connected_ids:
            item = self.objects[object_id]
            if item["type"] != "tank":
                continue
            state = self.states[object_id]
            head = max(0.0, state["pressure_kpa"])
            present_ports = {
                link["target"]["port"] for link in self.hydraulic_connections
                if link["target"]["object_id"] == object_id
            } | {
                link["source"]["port"] for link in self.hydraulic_connections
                if link["source"]["object_id"] == object_id
            }
            if any(name not in {"inlet", "outlet"} for name in present_ports):
                return None
            tank_ports[object_id] = {}
            for name in present_ports:
                node = nodes.find(port(object_id, name))
                tank_ports[object_id][name] = node
                if name == "outlet" and source_link_counts.get((object_id, "outlet"), 0) > 1:
                    reservoir = f"@tank/{object_id}/outlet-source"
                    nodes.find(reservoir)
                    bind_pressure(reservoir, head)
                    outlet_limit = max(0.0, self._tank_outlet_flow_limits.get(
                        object_id, item.get("outlet_flow_lpm", 0.0)
                    ))
                    edge = HydraulicEdge(
                        f"field:{object_id}:outlet-capacity", reservoir, node,
                        "closed" if outlet_limit <= 0.0 else "ideal",
                        max_flow_lpm=outlet_limit, min_flow_lpm=0.0,
                    )
                    edge_specs.append(edge)
                    tank_outlet_edges[object_id] = edge.edge_id
                else:
                    bind_pressure(node, head)

        nonnegative_edges = set()
        for link in self.hydraulic_connections:
            source, target = link["source"], link["target"]
            if (self.objects[target["object_id"]]["type"] == "tank"
                    and target["port"] == "inlet"):
                edge = edge_by_object.get(source["object_id"])
                if edge is not None:
                    nonnegative_edges.add(edge.edge_id)
            if (self.objects[source["object_id"]]["type"] == "tank"
                    and source["port"] == "outlet"):
                edge = edge_by_object.get(target["object_id"])
                if edge is not None:
                    nonnegative_edges.add(edge.edge_id)
        edge_specs = [replace(
            edge,
            start=nodes.find(edge.start),
            end=nodes.find(edge.end),
            min_flow_lpm=max(0.0, edge.min_flow_lpm)
            if edge.edge_id in nonnegative_edges else edge.min_flow_lpm,
        ) for edge in edge_specs]
        edge_by_object = {object_id: next(
            edge for edge in edge_specs if edge.edge_id == original.edge_id
        ) for object_id, original in edge_by_object.items()}
        if any(edge.start == edge.end and edge.kind not in {"ideal", "closed"}
               for edge in edge_specs):
            return None
        for edge in edge_specs:
            if edge.start == edge.end and edge.kind == "ideal":
                return None

        for edge in edge_specs:
            if edge.start.startswith("@source/"):
                fixed_pressures[nodes.find(edge.start)] = 0.0

        try:
            solution = solve_hydraulic_network(
                edge_specs,
                fixed_pressures,
                tolerance=1e-8 if self._process_graph_acyclic else 1e-7,
                max_iterations=160 if self._process_graph_acyclic else 60,
            )
        except HydraulicSolveError as exc:
            self.nodal_error = str(exc)
            LOGGER.debug("nodal process solve declined: %s", exc)
            return None
        def node_net_out(node):
            return sum(
                solution.flows_lpm[edge.edge_id]
                * (1.0 if edge.start == node else -1.0 if edge.end == node else 0.0)
                for edge in edge_specs
            )

        for object_id, ports in tank_ports.items():
            outlet_edge_id = tank_outlet_edges.get(object_id)
            tank_out = (max(0.0, solution.flows_lpm[outlet_edge_id])
                        if outlet_edge_id else
                        max(0.0, node_net_out(ports["outlet"]))
                        if "outlet" in ports else 0.0)
            if tank_out > self._tank_outlet_flow_limits.get(
                    object_id, self.objects[object_id].get("outlet_flow_lpm", 0.0)
            ) + 1e-6:
                return None

        def edge_for_port(object_id, endpoint_port, *, target):
            edge = edge_by_object.get(object_id)
            if edge is None:
                return None
            item_type = self.objects[object_id]["type"]
            if item_type == "pump":
                if target and endpoint_port == "suction":
                    return edge
                if not target and endpoint_port == "flow":
                    return edge
            elif item_type == "variable_speed_drive":
                if not target and endpoint_port == "flow":
                    return edge
            elif item_type in {"pipe", "valve", "proportional_valve", "reactor"}:
                if (target and endpoint_port == "process_in") or (
                        not target and endpoint_port == "process_out"):
                    return edge
            elif item_type == "flow_mixer":
                if not target and endpoint_port == "process_out":
                    return edge
            return None

        connection_flows = {}
        for link in self.hydraulic_connections:
            target = link["target"]
            source = link["source"]
            target_edge = edge_for_port(target["object_id"], target["port"], target=True)
            source_edge = edge_for_port(source["object_id"], source["port"], target=False)
            if target_edge is not None:
                link_flow = solution.flows_lpm[target_edge.edge_id]
            elif source_edge is not None:
                link_flow = solution.flows_lpm[source_edge.edge_id]
            elif self.objects[target["object_id"]]["type"] == "tank" and target["port"] == "inlet":
                link_flow = -node_net_out(nodes.find(port(target["object_id"], "inlet")))
            elif self.objects[target["object_id"]]["type"] == "flow_splitter":
                link_flow = solution.flows_lpm[source_edge.edge_id] if source_edge else 0.0
            else:
                return None
            connection_flows[link["connection_id"]] = link_flow

        return {
            "solution": solution,
            "edges": edge_specs,
            "edge_by_object": edge_by_object,
            "tank_ports": tank_ports,
            "tank_outlet_edges": tank_outlet_edges,
            "connection_flows": connection_flows,
            "fixed_pressures": fixed_pressures,
            "nodes": nodes,
            "mixer_headers": mixer_header_nodes,
        }

    def _apply_nodal_solution_states(self, incoming, drained, mixer_inputs):
        """Copy a successful nodal solve into the public physical runtime state."""
        result = self._nodal_runtime_solution
        if result is None:
            return
        solution = result["solution"]
        for object_id, edge in result["edge_by_object"].items():
            state, kind = self.states[object_id], self.objects[object_id]["type"]
            flow = solution.flows_lpm[edge.edge_id]
            pressure_in = solution.pressures_kpa[edge.start]
            pressure_out = solution.pressures_kpa[edge.end]
            if kind in {"pump", "variable_speed_drive"}:
                state["flow"] = flow
                state["pressure_kpa"] = pressure_out - pressure_in
                if kind == "pump":
                    state["suction_flow_lpm"] = flow
                    state["suction_pressure_kpa"] = pressure_in
            elif kind in {"pipe", "valve", "proportional_valve"}:
                state["process_in"] = state["process_out"] = state["flow"] = flow
                state["pressure_in_kpa"] = pressure_in
                state["pressure_drop_kpa"] = pressure_in - pressure_out
                state["pressure_kpa"] = pressure_out
            elif kind == "reactor":
                state["process_in"] = state["process_out"] = state["flow"] = flow
                state["pressure_kpa"] = pressure_out
            elif kind == "flow_mixer":
                state["flow"] = state["process_out"] = flow
                state["pressure_drop_kpa"] = pressure_in - pressure_out
                state["pressure_kpa"] = pressure_out

        for link in self.hydraulic_connections:
            target = link["target"]
            source = link["source"]
            value = result["connection_flows"][link["connection_id"]]
            target_state = self.states[target["object_id"]]
            target_type = self.objects[target["object_id"]]["type"]
            source_type = self.objects[source["object_id"]]["type"]
            if source_type == "flow_splitter" and source["port"] in {
                    "process_out_a", "process_out_b"}:
                self.states[source["object_id"]][source["port"]] = value
            if target_type == "flow_mixer" and target["port"] in {"process_in_a", "process_in_b"}:
                target_state[target["port"]] = value
                mixer_inputs[target["object_id"]][target["port"]] = value
            elif target_type == "flow_splitter" and target["port"] == "process_in":
                target_state["process_in"] = value
            elif target_type == "flow_splitter" and target["port"] in {"process_out_a", "process_out_b"}:
                target_state[target["port"]] = value
            elif target_type == "tank" and target["port"] == "inlet":
                incoming[target["object_id"]] = {link["connection_id"]: max(0.0, value)}

        tank_inflows = {}
        for object_id in result["tank_ports"]:
            drained[object_id] = 0.0
        for object_id, ports in result["tank_ports"].items():
            state = self.states[object_id]
            if "inlet" in ports:
                net = sum(
                    result["solution"].flows_lpm[edge.edge_id]
                    * (1.0 if edge.start == ports["inlet"] else -1.0 if edge.end == ports["inlet"] else 0.0)
                    for edge in result["edges"]
                )
                inflow = max(0.0, -net)
                drained[object_id] += max(0.0, net)
                tank_inflows[object_id] = inflow
            if "outlet" in ports:
                outlet_edge_id = result["tank_outlet_edges"].get(object_id)
                if outlet_edge_id:
                    net = solution.flows_lpm[outlet_edge_id]
                else:
                    net = sum(
                        solution.flows_lpm[edge.edge_id]
                        * (1.0 if edge.start == ports["outlet"]
                           else -1.0 if edge.end == ports["outlet"] else 0.0)
                        for edge in result["edges"]
                    )
                outlet_flow = max(0.0, net)
                reverse_inflow = max(0.0, -net) if not outlet_edge_id else 0.0
                state["outflow_lpm"] = outlet_flow
                drained[object_id] += outlet_flow
                tank_inflows[object_id] = tank_inflows.get(object_id, 0.0) + reverse_inflow

        for object_id, inflow in tank_inflows.items():
            self.states[object_id]["inflow_lpm"] = inflow
            incoming[object_id] = {"__nodal_inflow__": inflow}

        for object_id, header in result["mixer_headers"].items():
            state = self.states[object_id]
            state["flow"] = state["process_out"] = sum(
                state.get(port_name, 0.0) for port_name in ("process_in_a", "process_in_b")
            )
            edge = result["edge_by_object"][object_id]
            state["pressure_kpa"] = solution.pressures_kpa[edge.end]
        for object_id, item in self.objects.items():
            if item["type"] == "flow_splitter":
                node = result["nodes"].find(f"{object_id}/process_in")
                if node in solution.pressures_kpa:
                    self.states[object_id]["pressure_kpa"] = solution.pressures_kpa[node]
        self._last_process_iterations = max(1, solution.iterations)
        self._process_converged = True

    @staticmethod
    def _pipe_resistance(item):
        """Return nominal-model or maximum-flow reference resistance."""
        reference_flow = item["max_flow_lpm"]
        if item.get("loss_model", "nominal") != "darcy_weisbach":
            return item.get("pressure_drop_kpa", 0.0) / (reference_flow * reference_flow)
        return FieldEngine._darcy_weisbach_pressure_drop(item, reference_flow) / (reference_flow * reference_flow)

    @staticmethod
    def _pipe_minor_loss_resistance(item):
        """Return the K-factor loss as kPa/(L/min)^2 for this pipe diameter."""
        coefficient = max(0.0, float(item.get("minor_loss_coefficient", 0.0)))
        if coefficient == 0.0:
            return 0.0
        diameter_m = float(item.get("diameter_mm", 50.0)) / 1000.0
        area_m2 = math.pi * diameter_m * diameter_m / 4.0
        flow_velocity_per_lpm = 1.0 / (60000.0 * area_m2)
        return coefficient * 998.2 * flow_velocity_per_lpm**2 / 2.0 / 1000.0

    @classmethod
    def _pipe_minor_loss_drop(cls, item, flow_lpm):
        return cls._pipe_minor_loss_resistance(item) * max(0.0, flow_lpm) ** 2

    @staticmethod
    def _darcy_weisbach_pressure_drop(item, flow_lpm):
        """Calculate steady water loss using a flow-dependent Darcy friction factor."""
        flow_m3_s = max(0.0, flow_lpm) / 60000.0
        if flow_m3_s == 0.0:
            return 0.0
        diameter_m = item.get("diameter_mm", 50.0) / 1000.0
        length_m = item.get("length_m", 10.0)
        roughness_m = item.get("roughness_mm", 0.045) / 1000.0
        area_m2 = math.pi * diameter_m * diameter_m / 4.0
        velocity_m_s = flow_m3_s / area_m2
        density_kg_m3 = 998.2
        viscosity_pa_s = 1.002e-3
        reynolds = density_kg_m3 * velocity_m_s * diameter_m / viscosity_pa_s
        if reynolds <= 0.0:
            return 0.0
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
            # Blend across transition to avoid a nonphysical jump in head loss.
            blend = (reynolds - 2300.0) / (4000.0 - 2300.0)
            friction_factor = laminar_factor * (1.0 - blend) + turbulent_factor * blend
        drop_kpa = (friction_factor * length_m / diameter_m
                    * density_kg_m3 * velocity_m_s * velocity_m_s / 2.0 / 1000.0)
        return drop_kpa

    @staticmethod
    def _pipe_elevation_head_kpa(item):
        """Return static pressure consumed by a positive pipe elevation change."""
        return (float(item.get("elevation_change_m", 0.0))
                * 998.2 * 9.80665 / 1000.0)

    @staticmethod
    def _pipe_loss(item):
        elevation_head = FieldEngine._pipe_elevation_head_kpa(item)
        minor_loss = FieldEngine._pipe_minor_loss_resistance(item)
        if item.get("loss_model", "nominal") == "darcy_weisbach":
            return _HydraulicResistance(quadratic_k=minor_loss, darcy_pipes=(item,),
                                        static_head_kpa=elevation_head)
        nominal = FieldEngine._pipe_resistance(item)
        if elevation_head == 0.0:
            return nominal + minor_loss
        return _HydraulicResistance(quadratic_k=nominal + minor_loss,
                                    static_head_kpa=elevation_head)

    @staticmethod
    def _pressure_drop(resistance, flow_lpm):
        if isinstance(resistance, _HydraulicResistance):
            return resistance.pressure_drop(flow_lpm)
        return max(0.0, float(resistance)) * max(0.0, flow_lpm) ** 2

    @staticmethod
    def _mixer_resistance(item):
        """Quadratic collector resistance referenced to configured flow."""
        reference = max(1e-12, item.get("reference_flow_lpm", 100.0))
        return max(0.0, item.get("pressure_drop_kpa", 0.0)) / (reference * reference)

    @classmethod
    def _flow_for_pressure_drop(cls, pressure_kpa, resistance, max_flow_lpm):
        """Invert monotonic friction plus static head on a series flow path."""
        pressure = float(pressure_kpa)
        maximum = max(0.0, float(max_flow_lpm))
        if maximum == 0.0:
            return 0.0
        if not isinstance(resistance, _HydraulicResistance):
            pressure = max(0.0, pressure)
            if pressure == 0.0:
                return 0.0
            coefficient = max(0.0, float(resistance))
            return maximum if coefficient == 0.0 else min(maximum, math.sqrt(pressure / coefficient))
        pressure_at_zero_flow = cls._pressure_drop(resistance, 0.0)
        if pressure < pressure_at_zero_flow:
            return 0.0
        if not resistance.has_loss():
            return maximum
        if cls._pressure_drop(resistance, maximum) <= pressure:
            return maximum
        low, high = 0.0, maximum
        for _ in range(64):
            candidate = (low + high) / 2.0
            if cls._pressure_drop(resistance, candidate) <= pressure:
                low = candidate
            else:
                high = candidate
        return (low + high) / 2.0

    @staticmethod
    def _has_resistance(resistance):
        return resistance.has_loss() if isinstance(resistance, _HydraulicResistance) else resistance > 0.0

    def _tank_outlet_limit(self, object_id, dt_seconds):
        """Limit withdrawal to configured flow and liquid available this tick."""
        item = self.objects[object_id]
        state = self.states[object_id]
        volume = max(0.0, state["volume_liters"])
        if volume <= 0.0:
            return 0.0
        configured_flow = max(0.0, item["outlet_flow_lpm"])
        if dt_seconds <= 0.0:
            return configured_flow
        sink_reservation = max(0.0, state["leak_rate_lpm"]) + max(0.0, state["demand_lpm"])
        available_flow = max(0.0, volume * 60.0 / dt_seconds - sink_reservation)
        return min(configured_flow, available_flow)

    def _path_flow_capacity(self, endpoint, outgoing, head_kpa, flow_budget, visited=None):
        """Return a series path's flow capacity and recursively size splitters."""
        seen = set() if visited is None else set(visited)
        current = endpoint
        if current in seen:
            return 0.0
        resistance, capacity, terminal_pressure = 0.0, max(0.0, flow_budget), 0.0
        while current not in seen:
            seen.add(current)
            target_id, input_port = current
            target = self.objects[target_id]
            if target["type"] == "pipe":
                maximum = target["max_flow_lpm"]
                capacity = min(capacity, maximum)
                resistance += self._pipe_loss(target)
                source = (target_id, "process_out")
            elif target["type"] in {"valve", "proportional_valve"}:
                capacity = min(capacity, self._valve_flow_capacity(target_id))
                rated_flow = target.get("flow_rate_lpm", 0.0)
                if rated_flow > 0.0:
                    resistance += target.get("pressure_drop_kpa", 0.0) / (rated_flow * rated_flow)
                source = (target_id, "process_out")
            elif target["type"] == "reactor":
                source = (target_id, "process_out")
            elif target["type"] == "flow_splitter":
                branch_head = max(0.0, head_kpa - self._pressure_drop(resistance, flow_budget))
                branch_caps = []
                for port in ("process_out_a", "process_out_b"):
                    links = outgoing.get((target_id, port), [])
                    branch_cap = (self._path_flow_capacity(
                        links[0][1], outgoing, branch_head, flow_budget, seen
                    ) if len(links) == 1 else 0.0)
                    branch_caps.append(branch_cap)
                self._splitter_capacities[target_id] = tuple(branch_caps)
                capacity = min(capacity, sum(branch_caps))
                common_mixers = self._common_downstream_mixers(
                    [outgoing.get((target_id, port), []) for port in ("process_out_a", "process_out_b")],
                    outgoing,
                )
                for mixer_id in common_mixers:
                    capacity = min(capacity, self._mixer_tail_capacity(
                        mixer_id, outgoing, branch_head, flow_budget, seen
                    ))
                break
            elif target["type"] == "tank" and input_port == "inlet":
                terminal_pressure = self.states[target_id]["pressure_kpa"]
                break
            else:
                break

            links = outgoing.get(source, [])
            if len(links) != 1:
                break
            current = links[0][1]

        available_head = head_kpa - terminal_pressure
        if self._has_resistance(resistance):
            capacity = min(capacity, self._flow_for_pressure_drop(available_head, resistance, capacity))
        elif available_head <= 0.0:
            capacity = 0.0
        return max(0.0, capacity)

    def _reachable_mixers(self, first_links, outgoing, visited=None):
        """Find collectors reachable from one process route without revisiting nodes."""
        seen = set() if visited is None else set(visited)
        mixers = set()
        pending = [target for _, target in first_links]
        while pending:
            target_id, _ = pending.pop()
            if target_id in seen:
                continue
            seen.add(target_id)
            item = self.objects[target_id]
            if item["type"] == "flow_mixer":
                mixers.add(target_id)
                pending.extend(target for _, target in outgoing.get((target_id, "process_out"), []))
            elif item["type"] == "flow_splitter":
                for port in ("process_out_a", "process_out_b"):
                    pending.extend(target for _, target in outgoing.get((target_id, port), []))
            elif item["type"] in {"pipe", "valve", "proportional_valve", "reactor"}:
                pending.extend(target for _, target in outgoing.get((target_id, "process_out"), []))
        return mixers

    def _common_downstream_mixers(self, branch_links, outgoing=None):
        """Return collectors reached by every outlet of a splitter/source."""
        if outgoing is None:
            outgoing = {}
            for link in self.hydraulic_connections:
                source = (link["source"]["object_id"], link["source"]["port"])
                target = (link["target"]["object_id"], link["target"]["port"])
                if target[1] in {"process_in", "process_in_a", "process_in_b", "inlet"}:
                    outgoing.setdefault(source, []).append((link, target))
        if len(branch_links) < 2 or any(len(links) != 1 for links in branch_links):
            return set()
        reachable = [self._reachable_mixers(links, outgoing) for links in branch_links]
        return set.intersection(*reachable) if reachable else set()

    def _source_common_mixer(self, branches, outgoing):
        """Find the first collector that receives all modeled flow from a source."""
        if not branches:
            return None
        if len(branches) > 1:
            common = self._common_downstream_mixers([[branch] for branch in branches], outgoing)
            return min(common) if common else None

        current = branches[0][1]
        visited = set()
        while current[0] not in visited:
            target_id, _ = current
            visited.add(target_id)
            target = self.objects[target_id]
            if target["type"] == "flow_mixer":
                return target_id
            if target["type"] == "flow_splitter":
                common = self._common_downstream_mixers(
                    [outgoing.get((target_id, port), []) for port in ("process_out_a", "process_out_b")],
                    outgoing,
                )
                return min(common) if common else None
            if target["type"] not in {"pipe", "valve", "proportional_valve", "reactor"}:
                return None
            links = outgoing.get((target_id, "process_out"), [])
            if len(links) != 1:
                return None
            current = links[0][1]
        return None

    def _mixer_tail_capacity(self, mixer_id, outgoing, head_kpa, flow_budget, visited):
        """Limit upstream converging flow by collector and downstream losses."""
        tail = outgoing.get((mixer_id, "process_out"), [])
        if len(tail) != 1:
            return flow_budget
        resistance = self._mixer_resistance(self.objects[mixer_id])
        if resistance <= 0.0:
            return self._path_flow_capacity(
                tail[0][1], outgoing, head_kpa, flow_budget, set(visited) | {mixer_id}
            )
        low, high = 0.0, max(0.0, flow_budget)
        for _ in range(64):
            candidate = (low + high) / 2.0
            available_head = max(0.0, head_kpa - self._pressure_drop(resistance, candidate))
            tail_capacity = self._path_flow_capacity(
                tail[0][1], outgoing, available_head, candidate,
                set(visited) | {mixer_id},
            )
            if candidate <= tail_capacity:
                low = candidate
            else:
                high = candidate
        return low

    def _flow_limit_through_single_mixer(self, item, endpoint, mixer_id, outgoing,
                                         flow_limit, flow_budget, fixed_head_kpa):
        """Solve one source's operating flow through a simple path and one collector."""
        branch = self._pressure_path_parameters(
            endpoint, outgoing, "flow_mixer", mixer_id
        )
        if branch is None:
            return None
        branch_resistance, branch_capacity, _ = branch
        high = min(max(0.0, flow_limit), branch_capacity, max(0.0, flow_budget))

        def can_pass(flow):
            head = (self._pump_head_at_flow(item, flow)
                    if item["type"] == "pump" else fixed_head_kpa)
            pressure_at_mixer = head - self._pressure_drop(branch_resistance, flow)
            tail_capacity = self._mixer_tail_capacity(
                mixer_id, outgoing, pressure_at_mixer, max(flow_budget, flow), set()
            )
            return flow <= tail_capacity + 1e-9

        if high <= 0.0 or not can_pass(0.0):
            return 0.0
        low = 0.0
        for _ in range(64):
            candidate = (low + high) / 2.0
            if can_pass(candidate):
                low = candidate
            else:
                high = candidate
        return low

    def _pressure_path_parameters(self, endpoint, outgoing, terminal_type, terminal_id=None):
        """Return resistance, hard flow capacity and terminal static pressure."""
        resistance, capacity = 0.0, math.inf
        current = endpoint
        visited = set()
        while current[0] not in visited:
            object_id, input_port = current
            item = self.objects[object_id]
            if item["type"] == terminal_type and (terminal_id is None or object_id == terminal_id):
                valid_port = input_port in ({"process_in_a", "process_in_b"}
                                            if terminal_type == "flow_mixer" else {"inlet"})
                static_pressure = (self.states[object_id]["pressure_kpa"]
                                   if terminal_type == "tank" else 0.0)
                return (resistance, capacity, static_pressure) if valid_port else None
            visited.add(object_id)
            if item["type"] == "pipe" and input_port == "process_in":
                maximum = item["max_flow_lpm"]
                capacity = min(capacity, maximum)
                resistance += self._pipe_loss(item)
                output_port = "process_out"
            elif item["type"] in {"valve", "proportional_valve"} and input_port == "process_in":
                capacity = min(capacity, self._valve_flow_capacity(object_id))
                rated_flow = item.get("flow_rate_lpm", 0.0)
                if rated_flow > 0.0:
                    resistance += item.get("pressure_drop_kpa", 0.0) / (rated_flow * rated_flow)
                output_port = "process_out"
            elif item["type"] == "reactor" and input_port == "process_in":
                output_port = "process_out"
            else:
                return None
            links = outgoing.get((object_id, output_port), [])
            if len(links) != 1:
                return None
            current = links[0][1]
        return None

    def _pump_suction_path_parameters(self, endpoint, incoming):
        """Trace a simple tank-to-pump suction path backward from the pump inlet."""
        current = endpoint
        visited = set()
        resistance = 0.0
        capacity = math.inf
        tank_connection = None
        while current not in visited:
            visited.add(current)
            object_id, output_port = current
            item = self.objects[object_id]
            if item["type"] == "tank" and output_port == "outlet":
                capacity = min(capacity, self._tank_outlet_flow_limits.get(
                    object_id, item.get("outlet_flow_lpm", 0.0)
                ))
                return object_id, resistance, capacity, tank_connection
            if item["type"] == "pipe" and output_port == "process_out":
                resistance += self._pipe_loss(item)
                capacity = min(capacity, item["max_flow_lpm"])
                input_port = "process_in"
            elif item["type"] in {"valve", "proportional_valve"} and output_port == "process_out":
                capacity = min(capacity, self._valve_flow_capacity(object_id))
                rated_flow = item.get("flow_rate_lpm", 0.0)
                if rated_flow > 0.0:
                    resistance += item.get("pressure_drop_kpa", 0.0) / (rated_flow * rated_flow)
                input_port = "process_in"
            elif item["type"] == "reactor" and output_port == "process_out":
                input_port = "process_in"
            else:
                return None
            links = incoming.get((object_id, input_port), [])
            if len(links) != 1:
                return None
            link = links[0]
            tank_connection = link["connection_id"]
            current = (link["source"]["object_id"], link["source"]["port"])
        return None

    def _solve_simple_pump_suction_loops(self, outgoing):
        """Solve closed circuits with one pump, one tank and simple pipe paths."""
        incoming = {}
        for link in self.hydraulic_connections:
            target = (link["target"]["object_id"], link["target"]["port"])
            incoming.setdefault(target, []).append(link)
        solved = {}
        for pump_id, item in self.objects.items():
            if item["type"] != "pump":
                continue
            suction_links = incoming.get((pump_id, "suction"), [])
            discharge_links = outgoing.get((pump_id, "flow"), [])
            if len(suction_links) != 1 or len(discharge_links) != 1:
                continue
            suction = self._pump_suction_path_parameters(
                (suction_links[0]["source"]["object_id"],
                 suction_links[0]["source"]["port"]), incoming
            )
            if suction is None:
                continue
            tank_id, suction_resistance, suction_capacity, tank_connection = suction
            discharge = self._pressure_path_parameters(discharge_links[0][1], outgoing, "tank")
            if discharge is None:
                continue
            discharge_resistance, discharge_capacity, receiver_pressure = discharge
            if tank_id not in self.states or self.objects[tank_id]["type"] != "tank":
                continue
            source_pressure = self.states[tank_id]["pressure_kpa"]
            total_resistance = suction_resistance + discharge_resistance
            max_flow = min(
                max(0.0, self.states[pump_id]["flow"]),
                suction_capacity, discharge_capacity,
            )
            if item.get("curve_model") == "quadratic":
                max_flow = max(0.0, item.get("flow_max", max_flow))
            active = self.states[pump_id]["state"] and not self.states[pump_id]["fault"]
            low, high = 0.0, max_flow if active else 0.0
            for _ in range(64):
                candidate = (low + high) / 2.0
                pump_head = self._pump_head_at_flow(item, candidate) if active else 0.0
                available = source_pressure + pump_head - receiver_pressure
                required = self._pressure_drop(total_resistance, candidate)
                if available >= required:
                    low = candidate
                else:
                    high = candidate
            flow = low
            suction_pressure = source_pressure - self._pressure_drop(suction_resistance, flow)
            discharge_head = suction_pressure + (self._pump_head_at_flow(item, flow) if active else 0.0)
            solved[pump_id] = {
                "tank_id": tank_id,
                "flow": flow,
                "tank_connection": tank_connection,
                "suction_connection": suction_links[0]["connection_id"],
                "discharge_connection": discharge_links[0][0]["connection_id"],
                "discharge_pressure_kpa": max(0.0, discharge_head),
            }
        return solved

    def _parallel_tank_branch_flows(self, item, branches, outgoing, head_kpa, flow_limit):
        """Solve supported parallel source-to-tank paths at one shared pressure.

        Capacity-proportional allocation is only valid for homogeneous loss
        curves. Darcy-Weisbach paths are flow-dependent and need a common
        branch pressure to produce a physically consistent split.
        """
        paths = {}
        for link, endpoint in branches:
            path = self._pressure_path_parameters(endpoint, outgoing, "tank")
            if path is None:
                return None
            resistance, capacity, static_pressure = path
            if not self._has_resistance(resistance):
                return None
            paths[link["connection_id"]] = (resistance, capacity, static_pressure)
        if not paths:
            return None

        quadratic = item["type"] == "pump" and item.get("curve_model") == "quadratic"

        def flows_at_pressure(pressure):
            result = {}
            for connection_id, (resistance, capacity, static) in paths.items():
                available = pressure - static
                branch_limit = min(flow_limit, capacity)
                result[connection_id] = self._flow_for_pressure_drop(
                    available, resistance, branch_limit
                )
            return result

        low_pressure = min(
            static + self._pressure_drop(resistance, 0.0)
            for resistance, _, static in paths.values()
        )
        high_pressure = head_kpa
        if high_pressure <= low_pressure:
            return {connection_id: 0.0 for connection_id in paths}, low_pressure

        if quadratic:
            low, high = low_pressure, high_pressure
            for _ in range(70):
                candidate = (low + high) / 2.0
                flow = sum(flows_at_pressure(candidate).values())
                source_head = self._pump_head_at_flow(item, flow)
                if source_head > candidate:
                    low = candidate
                else:
                    high = candidate
            pressure = (low + high) / 2.0
            return flows_at_pressure(pressure), pressure

        at_max_head = flows_at_pressure(high_pressure)
        if sum(at_max_head.values()) <= flow_limit + 1e-9:
            return at_max_head, high_pressure

        low, high = low_pressure, high_pressure
        for _ in range(70):
            candidate = (low + high) / 2.0
            if sum(flows_at_pressure(candidate).values()) > flow_limit:
                high = candidate
            else:
                low = candidate
        pressure = (low + high) / 2.0
        return flows_at_pressure(pressure), pressure

    def _parallel_recombined_branch_flows(self, source_id, item, branches, outgoing, head_kpa, flow_limit):
        """Balance passive branches from a fixed-head or quadratic source.

        This handles a source that splits into independent lossy paths, which
        recombine at one collector and continue through one simple tail to a
        tank. For a quadratic pump curve it solves the source operating flow
        inside the shared-pressure search. Other multi-source topologies fall
        through to their existing solver paths.
        """
        if item["type"] not in {"pump", "variable_speed_drive"}:
            return None
        mixer_id = self._source_common_mixer(branches, outgoing)
        if mixer_id is None:
            return None
        incoming = [link for link in self.hydraulic_connections
                    if link["target"]["object_id"] == mixer_id
                    and link["target"]["port"] in {"process_in_a", "process_in_b"}]
        if len(incoming) != len(branches):
            return None

        paths = {}
        for link, endpoint in branches:
            path = self._pressure_path_parameters(endpoint, outgoing, "flow_mixer", mixer_id)
            if path is None:
                return None
            resistance, capacity, _static_pressure = path
            if not self._has_resistance(resistance):
                return None
            paths[link["connection_id"]] = (endpoint, resistance, capacity)
        if len(paths) < 2:
            return None

        tails = outgoing.get((mixer_id, "process_out"), [])
        if len(tails) != 1:
            return None
        _, tail_endpoint = tails[0]
        tail = self._pressure_path_parameters(tail_endpoint, outgoing, "tank")
        splitter_id, splitter_paths = None, None
        if tail is None:
            splitter_id = tail_endpoint[0]
            splitter = self.objects.get(splitter_id, {})
            if splitter.get("type") != "flow_splitter" or splitter.get("split_mode", "ratio") != "pressure_balanced":
                return None
            splitter_paths = []
            for port in ("process_out_a", "process_out_b"):
                links = outgoing.get((splitter_id, port), [])
                if len(links) != 1:
                    return None
                path = self._pressure_path_parameters(links[0][1], outgoing, "tank")
                if path is None or not self._has_resistance(path[0]):
                    return None
                endpoint, resistance, capacity, static_pressure = links[0][1], *path
                splitter_paths.append((port, endpoint, resistance, capacity, static_pressure))
        else:
            tail_resistance, tail_capacity, tank_pressure = tail
        if not math.isfinite(flow_limit) or flow_limit <= 0.0:
            return None
        mixer = self.objects[mixer_id]
        mixer_resistance = self._mixer_resistance(mixer)

        quadratic = item["type"] == "pump" and item.get("curve_model") == "quadratic"
        source_state = self.states[source_id]
        source_active = ((source_state["state"] and not source_state["fault"])
                         if item["type"] == "pump" else not source_state["fault"])

        def branch_flows_at_pressure(pressure, source_head):
            return {
                connection_id: self._flow_for_pressure_drop(
                    source_head - pressure, resistance, min(flow_limit, capacity)
                )
                for connection_id, (_endpoint, resistance, capacity) in paths.items()
            }

        def at_header_pressure(pressure):
            if quadratic:
                def pump_balance(candidate_flow):
                    source_head = (self._pump_head_at_flow(item, candidate_flow)
                                   if source_active else 0.0)
                    branch_flows = branch_flows_at_pressure(pressure, source_head)
                    return sum(branch_flows.values()) - candidate_flow, branch_flows, source_head

                low, high = 0.0, flow_limit
                low_result, high_result = pump_balance(low), pump_balance(high)
                if low_result[0] <= 0.0:
                    branch_flows, total, source_head = {
                        connection_id: 0.0 for connection_id in paths
                    }, 0.0, 0.0
                elif high_result[0] >= 0.0:
                    _residual, branch_flows, source_head = high_result
                    total = high
                else:
                    for _ in range(64):
                        candidate = (low + high) / 2.0
                        result = pump_balance(candidate)
                        if result[0] > 0.0:
                            low = candidate
                        else:
                            high = candidate
                    total = (low + high) / 2.0
                    _residual, branch_flows, source_head = pump_balance(total)
            else:
                source_head = head_kpa
                branch_flows = branch_flows_at_pressure(pressure, source_head)
                total = sum(branch_flows.values())
            mixer_output_pressure = pressure - self._pressure_drop(mixer_resistance, total)
            if splitter_paths is not None:
                splitter_flows = {
                    port: self._flow_for_pressure_drop(
                        mixer_output_pressure - static_pressure, resistance,
                        min(flow_limit, capacity),
                    )
                    for port, _endpoint, resistance, capacity, static_pressure in splitter_paths
                }
                tail_flow = sum(splitter_flows.values())
            else:
                splitter_flows = None
                tail_flow = self._flow_for_pressure_drop(
                    mixer_output_pressure - tank_pressure, tail_resistance,
                    min(flow_limit, tail_capacity),
                )
            return total - tail_flow, branch_flows, total, mixer_output_pressure, source_head, splitter_flows

        if splitter_paths is not None:
            lower = min(0.0, *(static_pressure + self._pressure_drop(resistance, 0.0)
                                for _port, _endpoint, resistance, _capacity, static_pressure
                                in splitter_paths))
        else:
            lower = min(0.0, tank_pressure + self._pressure_drop(tail_resistance, 0.0))
        upper = max(0.0, head_kpa)
        low_result, high_result = at_header_pressure(lower), at_header_pressure(upper)
        if low_result[0] <= 0.0:
            if high_result[2] <= 0.0:
                self._quadratic_mixer_pressures[mixer_id] = 0.0
                return {connection_id: 0.0 for connection_id in paths}, 0.0, head_kpa
            return None
        if high_result[0] >= 0.0:
            return None
        for _ in range(70):
            candidate = (lower + upper) / 2.0
            result = at_header_pressure(candidate)
            if result[0] > 0.0:
                lower = candidate
            else:
                upper = candidate
        _residual, branch_flows, total, mixer_output_pressure, operating_head, splitter_flows = at_header_pressure(
            (lower + upper) / 2.0
        )

        for connection_id, (endpoint, resistance, capacity) in paths.items():
            flow = branch_flows[connection_id]
            if (math.isfinite(capacity)
                    and flow >= capacity - 1e-7 * max(1.0, capacity)):
                override = self._capacity_pressure_override(
                    endpoint, outgoing, "flow_mixer", mixer_id, capacity,
                    operating_head - ((lower + upper) / 2.0), resistance, flow,
                )
                if override is not None:
                    self._pressure_drop_overrides[override[0]] = override[1]
        if splitter_paths is not None:
            for port, endpoint, resistance, capacity, static_pressure in splitter_paths:
                flow = splitter_flows[port]
                if (math.isfinite(capacity)
                        and flow >= capacity - 1e-7 * max(1.0, capacity)):
                    override = self._capacity_pressure_override(
                        endpoint, outgoing, "tank", None, capacity,
                        mixer_output_pressure - static_pressure, resistance, flow,
                    )
                    if override is not None:
                        self._pressure_drop_overrides[override[0]] = override[1]
            self._splitter_flows[splitter_id] = (
                splitter_flows.get("process_out_a", 0.0),
                splitter_flows.get("process_out_b", 0.0),
            )
        elif (math.isfinite(tail_capacity)
              and total >= tail_capacity - 1e-7 * max(1.0, tail_capacity)):
            override = self._capacity_pressure_override(
                tail_endpoint, outgoing, "tank", None, tail_capacity,
                mixer_output_pressure - tank_pressure, tail_resistance, total,
            )
            if override is not None:
                self._pressure_drop_overrides[override[0]] = override[1]
        self._quadratic_mixer_pressures[mixer_id] = max(0.0, mixer_output_pressure)
        return branch_flows, total, operating_head

    def _pressure_path_loss_objects(self, endpoint, outgoing, terminal_type, terminal_id=None):
        """Return the lossy elements on a supported simple pressure path."""
        current, visited, loss_objects = endpoint, set(), []
        while current[0] not in visited:
            object_id, input_port = current
            item = self.objects[object_id]
            if item["type"] == terminal_type and (terminal_id is None or object_id == terminal_id):
                valid_port = (input_port in {"process_in_a", "process_in_b"}
                              if terminal_type == "flow_mixer" else input_port == "inlet")
                return loss_objects if valid_port else None
            visited.add(object_id)
            if item["type"] == "pipe" and input_port == "process_in":
                output_port = "process_out"
                loss_objects.append((object_id, item["max_flow_lpm"]))
            elif item["type"] in {"valve", "proportional_valve"} and input_port == "process_in":
                output_port = "process_out"
                loss_objects.append((object_id, self._valve_flow_capacity(object_id)))
            elif item["type"] == "reactor" and input_port == "process_in":
                output_port = "process_out"
            else:
                return None
            links = outgoing.get((object_id, output_port), [])
            if len(links) != 1:
                return None
            current = links[0][1]
        return None

    def _capacity_pressure_override(self, endpoint, outgoing, terminal_type, terminal_id,
                                    capacity, available_drop, resistance, flow):
        """Return the limiting element and its residual loss for a saturated path."""
        loss_objects = self._pressure_path_loss_objects(
            endpoint, outgoing, terminal_type, terminal_id
        )
        if not loss_objects or not math.isfinite(capacity):
            return None
        tolerance = 1e-7 * max(1.0, capacity)
        limiters = [object_id for object_id, object_capacity in loss_objects
                    if abs(object_capacity - capacity) <= tolerance]
        if not limiters:
            return None
        extra_drop = available_drop - self._pressure_drop(resistance, flow)
        if extra_drop < -1e-6:
            return None
        return limiters[-1], max(0.0, extra_drop)

    def _solve_mixer_sources_shared_head(self, mixer_id, source_ids, outgoing):
        """Solve supported pump, VFD, and tank branches at one collector head."""
        if (len(source_ids) < 2
                or any(self.objects[oid]["type"] not in {
                    "pump", "variable_speed_drive", "tank",
                }
                       for oid in source_ids)):
            return None
        branches = {}
        for oid in source_ids:
            source_port = "outlet" if self.objects[oid]["type"] == "tank" else "flow"
            links = outgoing.get((oid, source_port), [])
            if len(links) != 1:
                return None
            parameters = self._pressure_path_parameters(
                links[0][1], outgoing, "flow_mixer", mixer_id
            )
            if parameters is None:
                return None
            branches[oid] = parameters
        tails = outgoing.get((mixer_id, "process_out"), [])
        if len(tails) != 1:
            return None
        _, tail_endpoint = tails[0]
        tail = self._pressure_path_parameters(tail_endpoint, outgoing, "tank")
        splitter_id, splitter_paths = None, None
        if tail is None:
            splitter_id = tail_endpoint[0]
            splitter = self.objects.get(splitter_id, {})
            if (splitter.get("type") != "flow_splitter"
                    or splitter.get("split_mode", "ratio") != "pressure_balanced"):
                return None
            splitter_paths = []
            for port in ("process_out_a", "process_out_b"):
                links = outgoing.get((splitter_id, port), [])
                if len(links) != 1:
                    return None
                path = self._pressure_path_parameters(links[0][1], outgoing, "tank")
                if path is None or not self._has_resistance(path[0]):
                    return None
                endpoint, resistance, capacity, static_pressure = links[0][1], *path
                splitter_paths.append((port, endpoint, resistance, capacity, static_pressure))
        else:
            tail_resistance, tail_capacity, tail_static_pressure = tail

        def available_head_and_flow(oid):
            item, state = self.objects[oid], self.states[oid]
            if item["type"] == "variable_speed_drive":
                speed = max(0.0, min(100.0, state["speed_pct"])) / 100.0
                return (item.get("max_head_kpa", 100.0) * speed * speed,
                        item.get("max_flow_lpm", 100.0) * speed)
            if item["type"] == "tank":
                rated_flow = self._tank_outlet_flow_limits.get(
                    oid, item["outlet_flow_lpm"]
                )
                return max(0.0, state["pressure_kpa"]), rated_flow
            return max(0.0, item.get("max_head_kpa", 100.0)), max(0.0, item["flow_max"])

        mixer_resistance = self._mixer_resistance(self.objects[mixer_id])

        def flows_at_header_pressure(header_pressure):
            def branch_flows_at_inlet(inlet_pressure):
                flows = {}
                for oid in source_ids:
                    item, state = self.objects[oid], self.states[oid]
                    if (item["type"] == "tank" and state["volume_liters"] <= 0.0) or (
                            item["type"] != "tank" and (not state["state"] or state["fault"])):
                        flows[oid] = 0.0
                        continue
                    source_head, rated_flow = available_head_and_flow(oid)
                    resistance, branch_capacity, _branch_static_pressure = branches[oid]
                    if (item["type"] == "pump"
                            and item.get("curve_model", "constant_head") == "quadratic"):
                        if inlet_pressure >= source_head:
                            flow = 0.0
                        else:
                            combined = resistance + source_head / (rated_flow * rated_flow)
                            flow = self._flow_for_pressure_drop(
                                source_head - inlet_pressure, combined,
                                min(rated_flow, branch_capacity),
                            )
                    else:
                        pressure_for_flow = source_head - inlet_pressure
                        if pressure_for_flow <= 0.0:
                            flow = 0.0
                        elif self._has_resistance(resistance):
                            flow = self._flow_for_pressure_drop(
                                pressure_for_flow, resistance, min(rated_flow, branch_capacity),
                            )
                        else:
                            flow = rated_flow
                    flows[oid] = min(rated_flow, branch_capacity, flow)
                return flows

            if mixer_resistance <= 0.0:
                return branch_flows_at_inlet(header_pressure)
            maximum = sum(available_head_and_flow(oid)[1] for oid in source_ids)
            low, high = 0.0, maximum
            for _ in range(64):
                candidate = (low + high) / 2.0
                inlet_pressure = header_pressure + self._pressure_drop(mixer_resistance, candidate)
                if sum(branch_flows_at_inlet(inlet_pressure).values()) > candidate:
                    low = candidate
                else:
                    high = candidate
            return branch_flows_at_inlet(
                header_pressure + self._pressure_drop(mixer_resistance, (low + high) / 2.0)
            )

        max_head = max(available_head_and_flow(oid)[0] for oid in source_ids)
        tail_pressure_overrides = {}
        splitter_flows = None
        if splitter_paths is not None:
            lower = min(0.0, *(static + self._pressure_drop(resistance, 0.0)
                               for _port, _endpoint, resistance, _capacity, static
                               in splitter_paths))

            def split_balance(header_pressure):
                source_flows = flows_at_header_pressure(header_pressure)
                receiver_flows = {
                    port: self._flow_for_pressure_drop(
                        header_pressure - static, resistance,
                        min(max(available_head_and_flow(oid)[1] for oid in source_ids), capacity),
                    )
                    for port, _endpoint, resistance, capacity, static in splitter_paths
                }
                return sum(source_flows.values()) - sum(receiver_flows.values()), source_flows, receiver_flows

            upper = max_head
            low_result, high_result = split_balance(lower), split_balance(upper)
            if low_result[0] <= 0.0 or high_result[0] >= 0.0:
                return None
            for _ in range(70):
                candidate = (lower + upper) / 2.0
                result = split_balance(candidate)
                if result[0] > 0.0:
                    lower = candidate
                else:
                    upper = candidate
            header_pressure = (lower + upper) / 2.0
            _residual, flows, splitter_flows = split_balance(header_pressure)
            total_flow = sum(flows.values())
            if abs(total_flow - sum(splitter_flows.values())) > 1e-6 * max(1.0, total_flow):
                return None
            for port, endpoint, resistance, capacity, static in splitter_paths:
                flow = splitter_flows[port]
                if (not math.isfinite(capacity)
                        or flow < capacity - 1e-7 * max(1.0, capacity)):
                    continue
                override = self._capacity_pressure_override(
                    endpoint, outgoing, "tank", None, capacity,
                    header_pressure - static, resistance, flow,
                )
                if override is None:
                    return None
                tail_pressure_overrides[override[0]] = override[1]
            self._splitter_flows[splitter_id] = (
                splitter_flows.get("process_out_a", 0.0),
                splitter_flows.get("process_out_b", 0.0),
            )
        else:
            if not self._has_resistance(tail_resistance):
                header_pressure = tail_static_pressure
            else:
                low, high = 0.0, max_head
                for _ in range(70):
                    candidate = (low + high) / 2.0
                    flows = flows_at_header_pressure(candidate)
                    pressure_balance = (tail_static_pressure
                                        + self._pressure_drop(tail_resistance, sum(flows.values())) - candidate)
                    if pressure_balance > 0.0:
                        low = candidate
                    else:
                        high = candidate
                header_pressure = (low + high) / 2.0

            flows = flows_at_header_pressure(header_pressure)
            total_flow = sum(flows.values())
            if self._has_resistance(tail_resistance):
                pressure_residual = (tail_static_pressure + self._pressure_drop(tail_resistance, total_flow)
                                     - header_pressure)
                if abs(pressure_residual) > 1e-6 * max(1.0, abs(header_pressure)):
                    # Ideal constant-head sources with no branch resistance can
                    # have a discontinuous flow step and no pressure-balanced
                    # operating point. Leave that case to the compatibility
                    # allocator instead of claiming a false zero-flow solution.
                    return None
            if total_flow > tail_capacity + 1e-7:
                if not math.isfinite(tail_capacity):
                    return None
                low, high = 0.0, max_head
                for _ in range(70):
                    candidate = (low + high) / 2.0
                    if sum(flows_at_header_pressure(candidate).values()) > tail_capacity:
                        low = candidate
                    else:
                        high = candidate
                header_pressure = (low + high) / 2.0
                flows = flows_at_header_pressure(header_pressure)
                total_flow = sum(flows.values())
                if abs(total_flow - tail_capacity) > 1e-6 * max(1.0, tail_capacity):
                    return None
                residual = header_pressure - tail_static_pressure - self._pressure_drop(tail_resistance, total_flow)
                if residual < -1e-6:
                    return None
                tail_override = self._capacity_pressure_override(
                    tail_endpoint, outgoing, "tank", None, tail_capacity,
                    header_pressure - tail_static_pressure, tail_resistance, total_flow,
                )
                if tail_override is None:
                    return None
                tail_pressure_overrides[tail_override[0]] = tail_override[1]
        branch_pressure_overrides = {}
        for oid, flow in flows.items():
            resistance, capacity, _static = branches[oid]
            if not math.isfinite(capacity) or flow < capacity - 1e-7:
                continue
            item = self.objects[oid]
            head = (self._pump_head_at_flow(item, flow) if item["type"] == "pump"
                    else available_head_and_flow(oid)[0])
            source_port = "outlet" if item["type"] == "tank" else "flow"
            override = self._capacity_pressure_override(
                outgoing[(oid, source_port)][0][1], outgoing, "flow_mixer", mixer_id,
                capacity, head - header_pressure
                - self._pressure_drop(mixer_resistance, total_flow), resistance, flow,
            )
            if override is None:
                return None
            branch_pressure_overrides[override[0]] = override[1]
        branch_pressure_overrides.update(tail_pressure_overrides)
        self._quadratic_mixer_pressures[mixer_id] = header_pressure
        for oid, flow in flows.items():
            self.states[oid]["flow"] = flow
            item = self.objects[oid]
            if item["type"] == "pump":
                self.states[oid]["pressure_kpa"] = self._pump_head_at_flow(item, flow)
        self._pressure_drop_overrides.update(branch_pressure_overrides)
        return flows

    def _solve_pressure_coupled_mixer_chain(self, mixer_sources, outgoing):
        """Solve a serial chain of common-pressure collectors as one network.

        Each collector can have one incoming stream from the preceding collector
        and one or two local pump/VFD/tank branches. Connections between collectors
        and from the last collector to a receiver must be simple series paths.
        This couples pressures across the complete chain instead of treating
        each collector as an independent capacity constraint.
        """
        mixer_ids = {oid for oid, item in self.objects.items()
                     if item["type"] == "flow_mixer"}
        if len(mixer_ids) < 2:
            return set(), set()

        next_mixer, segment_paths = {}, {}
        for mixer_id in mixer_ids:
            tails = outgoing.get((mixer_id, "process_out"), [])
            if len(tails) != 1:
                continue
            endpoint = tails[0][1]
            downstream = [candidate for candidate in mixer_ids - {mixer_id}
                          if self._pressure_path_parameters(
                              endpoint, outgoing, "flow_mixer", candidate) is not None]
            if len(downstream) == 1:
                target = downstream[0]
                next_mixer[mixer_id] = target
                segment_paths[mixer_id] = self._pressure_path_parameters(
                    endpoint, outgoing, "flow_mixer", target)

        indegree = {mixer_id: 0 for mixer_id in mixer_ids}
        for target in next_mixer.values():
            indegree[target] += 1
        resolved_sources, resolved_mixers = set(), set()
        for first in mixer_ids:
            if indegree[first] != 0:
                continue
            chain, seen = [], set()
            current = first
            while current not in seen:
                seen.add(current)
                chain.append(current)
                if current not in next_mixer:
                    break
                current = next_mixer[current]
            if len(chain) < 2 or current in next_mixer or len(seen) != len(chain):
                continue

            local_branches, valid = {}, True
            source_ids = []
            for index, mixer_id in enumerate(chain):
                sources = list(mixer_sources.get(mixer_id, []))
                incoming_count = 1 if index else 0
                if len(sources) + incoming_count != 2 or not sources:
                    valid = False
                    break
                local_branches[mixer_id] = {}
                for source_id in sources:
                    item = self.objects[source_id]
                    source_port = "outlet" if item["type"] == "tank" else "flow"
                    links = outgoing.get((source_id, source_port), [])
                    if (item["type"] not in {"pump", "variable_speed_drive", "tank"}
                            or len(links) != 1):
                        valid = False
                        break
                    path = self._pressure_path_parameters(
                        links[0][1], outgoing, "flow_mixer", mixer_id
                    )
                    if path is None:
                        valid = False
                        break
                    local_branches[mixer_id][source_id] = path
                    source_ids.append(source_id)
                if not valid:
                    break
            if not valid or len(source_ids) < 2:
                continue

            tail_links = outgoing.get((chain[-1], "process_out"), [])
            if len(tail_links) != 1:
                continue
            tail = self._pressure_path_parameters(tail_links[0][1], outgoing, "tank")
            if tail is None:
                continue
            tail_resistance, tail_capacity, tail_static = tail
            if not self._has_resistance(tail_resistance):
                continue

            def source_head_and_rating(source_id):
                item, state = self.objects[source_id], self.states[source_id]
                if item["type"] == "tank":
                    rating = self._tank_outlet_flow_limits.get(
                        source_id, item["outlet_flow_lpm"]
                    )
                    return max(0.0, state["pressure_kpa"]), max(0.0, rating)
                if item["type"] == "variable_speed_drive":
                    speed = max(0.0, min(100.0, state["speed_pct"])) / 100.0
                    return (item.get("max_head_kpa", 100.0) * speed * speed,
                            max(0.0, state["flow"]))
                return max(0.0, item.get("max_head_kpa", 100.0)), max(0.0, item["flow_max"])

            def branch_flow(source_id, pressure):
                item, state = self.objects[source_id], self.states[source_id]
                if (item["type"] == "tank" and state["volume_liters"] <= 0.0) or (
                        item["type"] != "tank" and (not state["state"] or state["fault"])):
                    return 0.0
                head, rated = source_head_and_rating(source_id)
                resistance, capacity, _ = local_branches[next(
                    mixer for mixer in chain if source_id in local_branches[mixer]
                )][source_id]
                if head <= pressure or rated <= 0.0:
                    flow = 0.0
                elif item["type"] == "pump" and item.get("curve_model") == "quadratic":
                    combined = resistance + head / (rated * rated)
                    flow = self._flow_for_pressure_drop(
                        head - pressure, combined, min(rated, capacity),
                    )
                else:
                    flow = (self._flow_for_pressure_drop(head - pressure, resistance,
                                                         min(rated, capacity))
                            if self._has_resistance(resistance) else rated)
                return min(rated, capacity, flow)

            def local_mixer_flows(mixer_id, inlet_pressure, _upstream_flow):
                """Compute local branch flows at the collector's shared inlet pressure."""
                return {oid: branch_flow(oid, inlet_pressure)
                        for oid in local_branches[mixer_id]}

            def mixer_loss(mixer_id, total_flow):
                return self._pressure_drop(
                    self._mixer_resistance(self.objects[mixer_id]), total_flow
                )

            max_head = max(source_head_and_rating(oid)[0] for oid in source_ids)

            def evaluate(first_pressure):
                pressure, upstream_flow = first_pressure, 0.0
                mixer_pressures, source_flows, segment_flows = {}, {}, {}
                for index, mixer_id in enumerate(chain):
                    local = local_mixer_flows(mixer_id, pressure, upstream_flow)
                    source_flows.update(local)
                    local_flow = sum(local.values())
                    total = upstream_flow + local_flow
                    pressure -= mixer_loss(mixer_id, total)
                    mixer_pressures[mixer_id] = pressure
                    if index < len(chain) - 1:
                        resistance, capacity, _ = segment_paths[mixer_id]
                        segment_flows[mixer_id] = total
                        pressure -= self._pressure_drop(resistance, total)
                        upstream_flow = total
                total_flow = upstream_flow + sum(
                    source_flows[oid] for oid in local_branches[chain[-1]]
                )
                residual = pressure - tail_static - self._pressure_drop(tail_resistance, total_flow)
                return residual, mixer_pressures, source_flows, segment_flows, total_flow

            low_result = evaluate(0.0)
            high_result = evaluate(max_head)
            if low_result[0] >= 0.0 or high_result[0] <= 0.0:
                # No positive, pressure-balanced operating point in this model.
                continue
            low, high = 0.0, max_head
            for _ in range(70):
                candidate = (low + high) / 2.0
                if evaluate(candidate)[0] < 0.0:
                    low = candidate
                else:
                    high = candidate
            _, pressures, flows, segment_flows, total_flow = evaluate((low + high) / 2.0)
            active_tail = total_flow > tail_capacity + 1e-7
            if active_tail:
                low, high = 0.0, max_head
                for _ in range(70):
                    candidate = (low + high) / 2.0
                    if evaluate(candidate)[4] > tail_capacity:
                        low = candidate
                    else:
                        high = candidate
                _, pressures, flows, segment_flows, total_flow = evaluate((low + high) / 2.0)

            active_segments = {mixer_id for mixer_id, flow in segment_flows.items()
                               if flow > segment_paths[mixer_id][1] + 1e-7}

            def solve_segment_block(start_index, end_index, incoming_flow,
                                    target_outflow=None, solve_tail=False):
                """Solve one pressure-coupled block bounded by a hard-flow segment."""
                def at_pressure(first_pressure):
                    pressure, upstream = first_pressure, incoming_flow
                    block_pressures, block_flows, block_segments = {}, {}, {}
                    final_flow = incoming_flow
                    for index in range(start_index, end_index + 1):
                        mixer_id = chain[index]
                        local = local_mixer_flows(mixer_id, pressure, upstream)
                        block_flows.update(local)
                        local_flow = sum(local.values())
                        total = upstream + local_flow
                        final_flow = total
                        pressure -= mixer_loss(mixer_id, total)
                        block_pressures[mixer_id] = pressure
                        if index < end_index:
                            resistance, _capacity, _ = segment_paths[mixer_id]
                            block_segments[mixer_id] = total
                            pressure -= self._pressure_drop(resistance, total)
                            upstream = total
                    if solve_tail:
                        residual = (block_pressures[chain[end_index]] - tail_static
                                    - self._pressure_drop(tail_resistance, final_flow))
                    else:
                        residual = final_flow - target_outflow
                    return residual, block_pressures, block_flows, block_segments, final_flow

                lower, upper = 0.0, max_head
                low_value = at_pressure(lower)[0]
                high_value = at_pressure(upper)[0]
                if solve_tail:
                    if low_value >= 0.0 or high_value <= 0.0:
                        return None
                elif low_value < -1e-7 or high_value > 1e-7:
                    return None
                for _ in range(70):
                    candidate = (lower + upper) / 2.0
                    residual = at_pressure(candidate)[0]
                    if (residual > 0.0) == solve_tail:
                        upper = candidate
                    else:
                        lower = candidate
                return at_pressure((lower + upper) / 2.0)

            if active_segments:
                for _ in range(len(chain) * 2 + 2):
                    # Serial flow cannot decrease downstream. If a later
                    # segment has a smaller hard capacity, an upstream
                    # segment with a larger capacity cannot also be active.
                    ordered_active = sorted(chain.index(mixer_id)
                                            for mixer_id in active_segments)
                    for active_index in ordered_active:
                        active_capacity = segment_paths[chain[active_index]][1]
                        if any(segment_paths[chain[later_index]][1] < active_capacity - 1e-7
                               for later_index in range(active_index + 1, len(chain) - 1)):
                            active_segments.discard(chain[active_index])
                    next_pressures, next_flows, next_segment_flows = {}, {}, {}
                    start_index, incoming_flow = 0, 0.0
                    failed = False
                    for segment_index in sorted(chain.index(mixer_id)
                                                for mixer_id in active_segments):
                        capacity = segment_paths[chain[segment_index]][1]
                        block = solve_segment_block(start_index, segment_index, incoming_flow,
                                                    target_outflow=capacity)
                        if block is None:
                            failed = True
                            break
                        _residual, block_pressures, block_flows, block_segments, block_flow = block
                        next_pressures.update(block_pressures)
                        next_flows.update(block_flows)
                        next_segment_flows.update(block_segments)
                        next_segment_flows[chain[segment_index]] = block_flow
                        start_index, incoming_flow = segment_index + 1, capacity
                    if failed:
                        break
                    block = solve_segment_block(
                        start_index, len(chain) - 1, incoming_flow,
                        target_outflow=tail_capacity if active_tail else None,
                        solve_tail=not active_tail,
                    )
                    if block is None:
                        failed = True
                        break
                    _residual, block_pressures, block_flows, block_segments, total_flow = block
                    next_pressures.update(block_pressures)
                    next_flows.update(block_flows)
                    next_segment_flows.update(block_segments)
                    pressures, flows, segment_flows = (
                        next_pressures, next_flows, next_segment_flows
                    )

                    add_segments = {mixer_id for mixer_id, flow in segment_flows.items()
                                    if mixer_id not in active_segments
                                    and flow > segment_paths[mixer_id][1] + 1e-7}
                    release_segments = set()
                    for mixer_id in active_segments:
                        index = chain.index(mixer_id)
                        flow = segment_flows[mixer_id]
                        downstream = chain[index + 1]
                        downstream_inlet = pressures[downstream] + mixer_loss(
                            downstream,
                            segment_flows.get(mixer_id, 0.0)
                            + sum(flows[source] for source in local_branches[downstream]),
                        )
                        pressure_drop = pressures[mixer_id] - downstream_inlet
                        resistance, capacity, _ = segment_paths[mixer_id]
                        if pressure_drop < self._pressure_drop(resistance, flow) - 1e-6:
                            release_segments.add(mixer_id)
                    if not add_segments and not release_segments:
                        break
                    active_segments.update(add_segments)
                    active_segments.difference_update(release_segments)
                else:
                    failed = True
                if failed:
                    continue

            tail_pressure_override = None
            if active_tail:
                residual = (pressures[chain[-1]] - tail_static
                            - self._pressure_drop(tail_resistance, total_flow))
                if residual < -1e-6:
                    continue
                tail_links = outgoing.get((chain[-1], "process_out"), [])
                tail_pressure_override = self._capacity_pressure_override(
                    tail_links[0][1], outgoing, "tank", None, tail_capacity,
                    pressures[chain[-1]] - tail_static, tail_resistance, total_flow,
                )
                if tail_pressure_override is None:
                    continue
            if any(segment_flows[mixer_id] > segment_paths[mixer_id][1] + 1e-7
                   for mixer_id in segment_flows if mixer_id not in active_segments):
                continue
            segment_pressure_overrides = {}
            for mixer_id in active_segments:
                index = chain.index(mixer_id)
                resistance, capacity, _ = segment_paths[mixer_id]
                flow = segment_flows[mixer_id]
                downstream = chain[index + 1]
                downstream_inlet = pressures[downstream] + mixer_loss(
                    downstream,
                    segment_flows.get(mixer_id, 0.0)
                    + sum(flows[source] for source in local_branches[downstream]),
                )
                pressure_drop = pressures[mixer_id] - downstream_inlet
                if flow < capacity - 1e-6 or pressure_drop < self._pressure_drop(resistance, flow) - 1e-6:
                    valid = False
                    break
                segment_endpoint = outgoing[(mixer_id, "process_out")][0][1]
                override = self._capacity_pressure_override(
                    segment_endpoint, outgoing, "flow_mixer", chain[index + 1], capacity,
                    pressure_drop, resistance, flow,
                )
                if override is None:
                    valid = False
                    break
                segment_pressure_overrides[override[0]] = override[1]
            if not valid:
                continue
            branch_pressure_overrides = {}
            for mixer_id in chain:
                mixer_index = chain.index(mixer_id)
                upstream = segment_flows.get(chain[mixer_index - 1], 0.0) if mixer_index else 0.0
                mixer_total_flow = upstream + sum(
                    flows[source] for source in local_branches[mixer_id]
                )
                for source_id, (resistance, capacity, _static) in local_branches[mixer_id].items():
                    flow = flows[source_id]
                    if not math.isfinite(capacity) or flow < capacity - 1e-7:
                        continue
                    source_item = self.objects[source_id]
                    source_port = "outlet" if source_item["type"] == "tank" else "flow"
                    head = (self._pump_head_at_flow(source_item, flow)
                            if source_item["type"] == "pump"
                            else source_head_and_rating(source_id)[0])
                    override = self._capacity_pressure_override(
                        outgoing[(source_id, source_port)][0][1], outgoing,
                        "flow_mixer", mixer_id, capacity,
                        head - pressures[mixer_id] - self._pressure_drop(
                            self._mixer_resistance(self.objects[mixer_id]),
                            mixer_total_flow,
                        ), resistance, flow,
                    )
                    if override is None:
                        valid = False
                        break
                    branch_pressure_overrides[override[0]] = override[1]
                if not valid:
                    break
            if not valid:
                continue
            if tail_pressure_override is not None:
                branch_pressure_overrides[tail_pressure_override[0]] = tail_pressure_override[1]
            branch_pressure_overrides.update(segment_pressure_overrides)

            for source_id, flow in flows.items():
                self.states[source_id]["flow"] = flow
                source_item = self.objects[source_id]
                if source_item["type"] == "pump":
                    self.states[source_id]["pressure_kpa"] = self._pump_head_at_flow(
                        source_item, flow
                    )
                elif source_item["type"] != "tank":
                    self.states[source_id]["pressure_kpa"] = source_head_and_rating(source_id)[0]
                resolved_sources.add(source_id)
            self._pressure_drop_overrides.update(branch_pressure_overrides)
            self._quadratic_mixer_pressures.update(pressures)
            resolved_mixers.update(chain)
        return resolved_sources, resolved_mixers

    def _valve_flow_capacity(self, object_id):
        """Maximum flow an actuator valve can pass at its current position."""
        item, state = self.objects[object_id], self.states[object_id]
        if item["type"] == "valve":
            return item["flow_rate_lpm"] if state["state"] else 0.0
        return item["flow_rate_lpm"] * max(0.0, min(100.0, state["opening_pct"])) / 100.0

    @staticmethod
    def _pump_head_at_flow(item, flow_lpm):
        """Return configured constant head or a quadratic shutoff-to-zero curve."""
        shutoff_head = max(0.0, item.get("max_head_kpa", 100.0))
        if item.get("curve_model", "constant_head") != "quadratic":
            return shutoff_head
        rated_flow = max(0.0, item.get("flow_max", 0.0))
        if rated_flow <= 0.0:
            return 0.0
        ratio = max(0.0, flow_lpm) / rated_flow
        return shutoff_head * max(0.0, 1.0 - ratio * ratio)

    def _flow_limit_for_pump_curve(self, item, first_target, outgoing, flow_limit):
        """Solve the simple pump/system intersection for a quadratic pump curve."""
        if item.get("curve_model", "constant_head") != "quadratic":
            return flow_limit
        path = self._pressure_path_parameters(first_target, outgoing, "tank")
        if path is not None:
            resistance, capacity, static_pressure = path
            low, high = 0.0, min(max(0.0, flow_limit), capacity)
            for _ in range(60):
                candidate = (low + high) / 2.0
                available_pressure = (self._pump_head_at_flow(item, candidate)
                                      - static_pressure - self._pressure_drop(resistance, candidate))
                if available_pressure >= 0.0:
                    low = candidate
                else:
                    high = candidate
            return low
        low, high = 0.0, max(0.0, flow_limit)
        budget = self._flow_capacity_budget()
        for _ in range(40):
            candidate = (low + high) / 2.0
            head = self._pump_head_at_flow(item, candidate)
            capacity = self._path_flow_capacity(first_target, outgoing, head, budget)
            if candidate <= capacity:
                low = candidate
            else:
                high = candidate
        return low

    @staticmethod
    def _split_flow(total, ratio_pct, capacities):
        """Apply the configured split and move unmet flow to available capacity."""
        cap_a, cap_b = capacities
        total = min(max(0.0, total), cap_a + cap_b)
        flow_a = min(total * ratio_pct / 100.0, cap_a)
        flow_b = min(total - total * ratio_pct / 100.0, cap_b)
        remainder = max(0.0, total - flow_a - flow_b)
        extra_a = min(max(0.0, cap_a - flow_a), remainder)
        flow_a += extra_a
        remainder -= extra_a
        flow_b += min(max(0.0, cap_b - flow_b), remainder)
        return flow_a, flow_b

    def _apply_series_pressure_limits(self):
        """Limit series flow and conserve flow across pump/drive branches."""
        self._nodal_runtime_solution = None
        outgoing = {}
        for link in self.hydraulic_connections:
            source = (link["source"]["object_id"], link["source"]["port"])
            target = (link["target"]["object_id"], link["target"]["port"])
            if target[1] in {"process_in", "process_in_a", "process_in_b", "inlet"}:
                outgoing.setdefault(source, []).append((link, target))

        self._branch_flows = {}
        self._splitter_capacities = {}
        self._splitter_flows = {}
        self._pressure_drop_overrides = {}
        self._source_pressure_overrides = {}
        source_heads = {}
        self._quadratic_mixer_pressures = {}
        pump_suction_loops = self._solve_simple_pump_suction_loops(outgoing)
        pump_loop_tanks = {details["tank_id"]: details
                           for details in pump_suction_loops.values()}

        mixer_source_counts = {}
        for source_id, source_item in self.objects.items():
            source_port = "outlet" if source_item["type"] == "tank" else "flow"
            if source_item["type"] not in {"pump", "variable_speed_drive", "tank"}:
                continue
            mixer_id = self._source_common_mixer(
                outgoing.get((source_id, source_port), []), outgoing
            )
            if mixer_id is not None:
                mixer_source_counts[mixer_id] = mixer_source_counts.get(mixer_id, 0) + 1

        quadratic_mixer_sources = {}
        for candidate, candidate_item in self.objects.items():
            if candidate_item["type"] != "pump" or candidate_item.get("curve_model", "constant_head") != "quadratic":
                continue
            mixer_id = self._source_common_mixer(outgoing.get((candidate, "flow"), []), outgoing)
            if mixer_id is not None:
                quadratic_mixer_sources.setdefault(mixer_id, []).append(candidate)
        coupled_quadratic_sources = {
            oid for source_ids in quadratic_mixer_sources.values() if len(source_ids) > 1 for oid in source_ids
        }

        for oid, item in self.objects.items():
            if item["type"] in {"pump", "variable_speed_drive"}:
                state = self.states[oid]
                free_flow = max(0.0, state["flow"])
                if item["type"] == "pump":
                    head_kpa = item.get("max_head_kpa", 100.0) if state["state"] and not state["fault"] else 0.0
                    if item.get("curve_model") == "quadratic" and state["state"] and not state["fault"]:
                        free_flow = max(0.0, item.get("flow_max", free_flow))
                    source_port = "flow"
                else:
                    head_kpa = item.get("max_head_kpa", 100.0) * (state["speed_pct"] / 100.0) ** 2 if not state["fault"] else 0.0
                    source_port = "flow"
            elif item["type"] == "tank":
                state = self.states[oid]
                free_flow = self._tank_outlet_flow_limits.get(
                    oid, item["outlet_flow_lpm"]
                )
                head_kpa = state["pressure_kpa"]
                source_port = "outlet"
            else:
                continue

            source = (oid, source_port)
            source_heads[oid] = head_kpa
            branches = outgoing.get(source, [])
            if oid in pump_suction_loops:
                loop = pump_suction_loops[oid]
                self.states[oid]["flow"] = loop["flow"]
                self._source_pressure_overrides[oid] = loop["discharge_pressure_kpa"]
                self._branch_flows[loop["discharge_connection"]] = loop["flow"]
                self._branch_flows[loop["suction_connection"]] = loop["flow"]
                self._branch_flows[loop["tank_connection"] or loop["suction_connection"]] = loop["flow"]
                continue
            if oid in pump_loop_tanks:
                loop = pump_loop_tanks[oid]
                self.states[oid]["flow"] = loop["flow"]
                self._branch_flows[loop["tank_connection"] or loop["suction_connection"]] = loop["flow"]
                continue
            if oid in coupled_quadratic_sources:
                continue
            if len(branches) > 1 and item["type"] in {"pump", "variable_speed_drive"}:
                recombined = self._parallel_recombined_branch_flows(
                    oid, item, branches, outgoing, head_kpa, free_flow
                )
                if recombined is not None:
                    branch_flows, total_flow, discharge_pressure = recombined
                    self._branch_flows.update(branch_flows)
                    self.states[oid]["flow"] = total_flow
                    self._source_pressure_overrides[oid] = discharge_pressure
                    continue
                shared_solution = self._parallel_tank_branch_flows(
                    item, branches, outgoing, head_kpa, free_flow
                )
                if shared_solution is not None:
                    shared_flows, operating_pressure = shared_solution
                    for connection_id, branch_flow in shared_flows.items():
                        self._branch_flows[connection_id] = branch_flow
                    total_flow = sum(shared_flows.values())
                    self.states[oid]["flow"] = total_flow
                    self._source_pressure_overrides[oid] = (
                        self._pump_head_at_flow(item, total_flow)
                        if item["type"] == "pump" and item.get("curve_model") == "quadratic"
                        else operating_pressure
                    )
                    continue

                common_mixers = self._common_downstream_mixers([[branch] for branch in branches], outgoing)

                def branch_capacities(at_flow):
                    source_head = (self._pump_head_at_flow(item, at_flow)
                                   if item["type"] == "pump" else head_kpa)
                    capacities_at_head = []
                    for first_link, first_target in branches:
                        capacity = self._path_flow_capacity(
                            first_target, outgoing, source_head, self._flow_capacity_budget()
                        )
                        capacities_at_head.append((first_link["connection_id"], max(0.0, capacity)))
                    capacity_total = sum(capacity for _, capacity in capacities_at_head)
                    for mixer_id in common_mixers:
                        capacity_total = min(capacity_total, self._mixer_tail_capacity(
                            mixer_id, outgoing, source_head, self._flow_capacity_budget(), set()
                        ))
                    return capacity_total, capacities_at_head

                if item["type"] == "pump" and item.get("curve_model") == "quadratic":
                    low, high = 0.0, free_flow
                    for _ in range(40):
                        candidate = (low + high) / 2.0
                        capacity, _ = branch_capacities(candidate)
                        if candidate <= capacity:
                            low = candidate
                        else:
                            high = candidate
                    total_flow = low
                    total_capacity, capacities = branch_capacities(total_flow)
                else:
                    total_capacity, capacities = branch_capacities(free_flow)
                    total_flow = min(free_flow, total_capacity)
                branch_capacity_total = sum(capacity for _, capacity in capacities)
                for connection_id, capacity in capacities:
                    branch_flow = total_flow * capacity / branch_capacity_total if branch_capacity_total > 0 else 0.0
                    self._branch_flows[connection_id] = branch_flow
                self.states[oid]["flow"] = total_flow
                self.states[oid]["pressure_kpa"] = self._pump_head_at_flow(item, total_flow) if item["type"] == "pump" else max(0.0, head_kpa)
                continue

            if len(branches) == 1:
                # Preserve legacy behavior for a simple series path: pipe
                # element limits apply to the pipe, while pump flow is only
                # pressure-limited. A splitter is the exception because its
                # downstream branch capacities must constrain the source.
                flow_limit = free_flow
                current = branches[0][1]
                seen = set()
                resistance = 0.0
                while current not in seen:
                    seen.add(current)
                    target_id, _ = current
                    target = self.objects[target_id]
                    if target["type"] == "pipe":
                        maximum = target["max_flow_lpm"]
                        flow_limit = min(flow_limit, maximum)
                        resistance += self._pipe_loss(target)
                        source_port = (target_id, "process_out")
                    elif target["type"] == "flow_splitter":
                        capacity = self._path_flow_capacity(current, outgoing, head_kpa, self._flow_capacity_budget())
                        flow_limit = min(flow_limit, capacity)
                        break
                    elif target["type"] in {"valve", "proportional_valve"}:
                        flow_limit = min(flow_limit, self._valve_flow_capacity(target_id))
                        rated_flow = target.get("flow_rate_lpm", 0.0)
                        if rated_flow > 0.0:
                            resistance += target.get("pressure_drop_kpa", 0.0) / (rated_flow * rated_flow)
                        source_port = (target_id, "process_out")
                    elif target["type"] == "reactor":
                        source_port = (target_id, "process_out")
                    else:
                        break
                    links = outgoing.get(source_port, [])
                    if len(links) != 1:
                        break
                    current = links[0][1]
                mixer_id = self._source_common_mixer(branches, outgoing)
                mixer_flow_limit = None
                if mixer_id is not None and mixer_source_counts.get(mixer_id) == 1:
                    mixer_flow_limit = self._flow_limit_through_single_mixer(
                        item, branches[0][1], mixer_id, outgoing, flow_limit,
                        self._flow_capacity_budget(), head_kpa,
                    )
                if mixer_flow_limit is not None:
                    flow_limit = mixer_flow_limit
                elif item["type"] == "pump" and item.get("curve_model") == "quadratic":
                    flow_limit = self._flow_limit_for_pump_curve(item, branches[0][1], outgoing, flow_limit)
                elif item["type"] in {"pump", "variable_speed_drive"}:
                    path = self._pressure_path_parameters(branches[0][1], outgoing, "tank")
                    if path is not None:
                        path_resistance, path_capacity, static_pressure = path
                        available_head = max(0.0, head_kpa - static_pressure)
                        if head_kpa <= static_pressure:
                            flow_limit = 0.0
                        elif self._has_resistance(path_resistance):
                            flow_limit = min(
                                flow_limit, self._flow_for_pressure_drop(
                                    available_head, path_resistance, flow_limit,
                                ),
                            )
                        if (math.isfinite(path_capacity)
                                and flow_limit >= path_capacity - 1e-7 * max(1.0, path_capacity)
                                and free_flow > path_capacity + 1e-7 * max(1.0, path_capacity)):
                            operating_head = (
                                self._pump_head_at_flow(item, flow_limit)
                                if item["type"] == "pump" else head_kpa
                            )
                            override = self._capacity_pressure_override(
                                branches[0][1], outgoing, "tank", None, path_capacity,
                                operating_head - static_pressure, path_resistance, flow_limit,
                            )
                            if (override is not None
                                    and self.objects[override[0]]["type"] == "pipe"):
                                self._pressure_drop_overrides[override[0]] = override[1]
                    elif self._has_resistance(resistance):
                        flow_limit = min(flow_limit, self._flow_for_pressure_drop(
                            max(0.0, head_kpa), resistance, flow_limit,
                        ))
                elif item["type"] == "tank":
                    # A gravity-fed tank path needs a pressure difference to
                    # drive flow. In particular, a return into the same tank
                    # has no available head and cannot circulate at its rated
                    # outlet flow merely because the graph contains a cycle.
                    path = self._pressure_path_parameters(branches[0][1], outgoing, "tank")
                    if path is not None:
                        path_resistance, path_capacity, receiver_pressure = path
                        flow_limit = min(flow_limit, path_capacity)
                        available_head = max(0.0, head_kpa - receiver_pressure)
                        if head_kpa <= receiver_pressure:
                            flow_limit = 0.0
                        elif self._has_resistance(path_resistance):
                            flow_limit = min(flow_limit, self._flow_for_pressure_drop(
                                available_head, path_resistance, flow_limit,
                            ))
            else:
                flow_limit = free_flow
            self.states[oid]["flow"] = max(0.0, flow_limit)
            self.states[oid]["pressure_kpa"] = (self._pump_head_at_flow(item, flow_limit)
                                                 if item["type"] == "pump" else max(0.0, head_kpa))

        # A collector outlet is one shared constraint. Solve supported parallel
        # pump curves together; retain the compatibility allocator for other
        # source and topology combinations.
        mixer_sources = {}
        for oid, item in self.objects.items():
            if item["type"] in {"pump", "variable_speed_drive"}:
                source = (oid, "flow")
            elif item["type"] == "tank":
                source = (oid, "outlet")
            else:
                continue
            mixer_id = self._source_common_mixer(outgoing.get(source, []), outgoing)
            if mixer_id is not None:
                mixer_sources.setdefault(mixer_id, []).append(oid)

        chain_sources, chain_mixers = self._solve_pressure_coupled_mixer_chain(
            mixer_sources, outgoing
        )
        for mixer_id, source_ids in mixer_sources.items():
            if mixer_id in chain_mixers or all(oid in chain_sources for oid in source_ids):
                continue
            if len(source_ids) < 2:
                continue
            resolved_flows = self._solve_mixer_sources_shared_head(mixer_id, source_ids, outgoing)
            if resolved_flows is not None:
                continue
            total_flow = sum(max(0.0, self.states[oid]["flow"]) for oid in source_ids)
            if total_flow <= 0.0:
                continue
            def shared_capacity_at(scale):
                heads = []
                for oid in source_ids:
                    item, state = self.objects[oid], self.states[oid]
                    if item["type"] == "pump" and state["state"] and not state["fault"]:
                        heads.append(self._pump_head_at_flow(item, state["flow"] * scale))
                    else:
                        heads.append(source_heads[oid])
                return self._mixer_tail_capacity(
                    mixer_id, outgoing, min(heads), self._flow_capacity_budget(), set()
                )

            if total_flow <= shared_capacity_at(1.0):
                continue
            if any(self.objects[oid]["type"] == "pump"
                   and self.objects[oid].get("curve_model") == "quadratic" for oid in source_ids):
                low_scale, high_scale = 0.0, 1.0
                for _ in range(40):
                    candidate_scale = (low_scale + high_scale) / 2.0
                    if total_flow * candidate_scale <= shared_capacity_at(candidate_scale):
                        low_scale = candidate_scale
                    else:
                        high_scale = candidate_scale
                scale = low_scale
            else:
                scale = min(1.0, shared_capacity_at(1.0) / total_flow)
            for oid in source_ids:
                self.states[oid]["flow"] *= scale
                if self.objects[oid]["type"] == "pump":
                    self.states[oid]["pressure_kpa"] = self._pump_head_at_flow(
                        self.objects[oid], self.states[oid]["flow"]
                    )
                source_port = "outlet" if self.objects[oid]["type"] == "tank" else "flow"
                for link, _ in outgoing.get((oid, source_port), []):
                    connection_id = link["connection_id"]
                    if connection_id in self._branch_flows:
                        self._branch_flows[connection_id] *= scale

        # Prefer one simultaneous pressure/flow solution for compatible
        # branched or cyclic networks. Unsupported configurations retain the
        # compatibility solver above.
        self.nodal_error = None
        self._nodal_runtime_solution = self._solve_nodal_process_graph(outgoing)

    def _flow_capacity_budget(self):
        """Use component ratings as a branch-sizing budget, not source flow."""
        ratings = [self.states[oid]["flow"] for oid, item in self.objects.items()
                   if item["type"] in {"pump", "variable_speed_drive"}]
        ratings.extend(item.get("max_flow_lpm", item.get("flow_rate_lpm", 0.0))
                       for item in self.objects.values()
                       if item["type"] in {"pipe", "valve", "proportional_valve"})
        return max(ratings, default=0.0)

    def step(self, synchronize=False, fixed_dt_seconds=None, *, hold_inputs=False):
        with self.frame_condition:
            barrier_started = time.monotonic()
            if hold_inputs:
                frames = {}
            elif synchronize and self.expected_bridge_nodes:
                barrier_deadline = barrier_started + self.synchronization_timeout_ms / 1000
                while True:
                    now = self.clock()
                    for node_id, frame in list(self.pending_frames.items()):
                        if now - frame["received_at"] > self.bridge_timeout_ms / 1000:
                            self.pending_frames.pop(node_id, None)
                    if all(node_id in self.pending_frames for node_id in self.expected_bridge_nodes):
                        break
                    remaining = barrier_deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    expirations = [frame["received_at"] + self.bridge_timeout_ms / 1000 - now
                                   for frame in self.pending_frames.values()]
                    next_expiration = min((value for value in expirations if value > 0), default=remaining)
                    self.frame_condition.wait(min(remaining, next_expiration))
                now = self.clock()
                for node_id, frame in list(self.pending_frames.items()):
                    if now - frame["received_at"] > self.bridge_timeout_ms / 1000:
                        self.pending_frames.pop(node_id, None)
                synchronized = all(node_id in self.pending_frames for node_id in self.expected_bridge_nodes)
                received_nodes = sum(node_id in self.pending_frames for node_id in self.expected_bridge_nodes)
                if synchronized:
                    frames, self.pending_frames = self.pending_frames, {}
                else:
                    # Advance physics with the last complete PLC generation.
                    # Keep arrived frames buffered until every participant is ready.
                    frames = {}
                self.last_plc_synchronization = {
                    "synchronized": synchronized,
                    "expected_nodes": len(self.expected_bridge_nodes),
                    "received_nodes": received_nodes,
                    "wait_ms": round((time.monotonic() - barrier_started) * 1000),
                }
            else:
                frames, self.pending_frames = self.pending_frames, {}
            now = self.clock()
            if fixed_dt_seconds is None:
                dt = max(0.0, now - self.last_step)
            else:
                dt = fixed_dt_seconds
                if type(dt) not in (int, float) or not math.isfinite(dt) or dt < 0:
                    raise ValueError("fixed process step must be a finite non-negative duration")
            self.last_step = now
            self._tank_outlet_flow_limits = {
                oid: self._tank_outlet_limit(oid, dt)
                for oid, item in self.objects.items() if item["type"] == "tank"
            }
            process_now = self.simulated_time + dt
            # Complete PLC generations are applied atomically in stable node order.
            applied_generation = self.generation + 1
            for node_id in sorted(frames):
                frame = frames[node_id]
                for oid, value in frame["commands"]:
                    state = self.states[oid]
                    if value != state["command"]:
                        state.update(command=value, changed=process_now)
                if frame["output_scan_sequence"] is not None:
                    self.acknowledged_frames[node_id] = {
                        "output_scan_sequence": frame["output_scan_sequence"],
                        "generation": applied_generation,
                    }
            for oid, item in self.objects.items():
                state = self.states[oid]
                if item["type"] == "analog_sensor":
                    lo, hi = item.get("min_value", 0), item.get("max_value", 100)
                    simulation = item.get("simulation", {})
                    ratio = (1 + math.sin(2 * math.pi * process_now / simulation["period_seconds"])) / 2 if simulation.get("mode") == "sine_wave" else .5
                    if not state["fault"] and simulation.get("mode") != "process":
                        self._measure(oid, lo + (hi - lo) * ratio, process_now)
                elif item["type"] in {"digital_input", "alarm"}:
                    if not state["fault"]:
                        state["state"] = state["override"] if state["override"] is not None else item.get("initial_state", False)
                elif item["type"] == "tank":
                    capacity = item["capacity_liters"]
                    state["value"] = 100.0 * state["volume_liters"] / capacity
                    state["pressure_kpa"] = 9.80665 * (state["volume_liters"] / capacity) * item.get("height_m", 2.0)
                elif item["type"] == "proportional_valve":
                    if not state["fault"] and process_now - state["changed"] >= item.get("response_seconds", 0):
                        state["opening_pct"] = state["command"]
                    state["value"] = state["opening_pct"]
                    state["flow"] = 0.0
                elif item["type"] == "variable_speed_drive":
                    if not state["fault"] and process_now - state["changed"] >= item.get("response_seconds", 0):
                        hours = state.get("operating_hours", 0.0) + (dt / 3600 if state["command"] else 0)
                        state["operating_hours"] = hours
                        state["wear_pct"] = min(100, hours * item.get("wear_pct_per_hour", 0))
                        target = min(state["command"], 100 - state["wear_pct"])
                        state["speed_pct"] = approach(state["speed_pct"], target, dt, item.get("inertia_seconds", 0))
                    state["state"] = state["speed_pct"] > 0
                    state["value"] = state["speed_pct"]
                    state["flow"] = item["max_flow_lpm"] * state["speed_pct"] / 100.0 if not state["fault"] else 0.0
                else:
                    if not state["fault"] and process_now - state["changed"] >= item.get("response_seconds", 0):
                        state["state"] = state["command"]
                    if item["type"] == "heater":
                        state["heat_kw"] = item["max_power_kw"] if state["state"] and not state["fault"] else 0.0
                        state["heat"] = state["heat_kw"]
                    elif item["type"] == "pump":
                        state["flow"] = (item.get("flow_min", 0) + item.get("flow_max", 100)) / 2 if state["state"] else 0.0

            # Limit each source against quadratic losses; pump/drive branch
            # flows are split here and conserved at each downstream tank.
            self._apply_series_pressure_limits()

            # Calculate physical flows separately from controller signal links.
            flows = {}
            for oid, item in self.objects.items():
                state = self.states[oid]
                if item["type"] in {"pump", "variable_speed_drive"}:
                    state["suction_flow_lpm"] = 0.0
                    state["suction_pressure_kpa"] = 0.0
                    flows[(oid, "flow")] = state["flow"]
                    if item["type"] == "pump":
                        state["pressure_kpa"] = (
                            self._source_pressure_overrides.get(
                                oid, self._pump_head_at_flow(item, state["flow"])
                            ) if state["state"] and not state["fault"] else 0.0
                        )
                    else:
                        state["pressure_kpa"] = (
                            self._source_pressure_overrides.get(
                                oid, item.get("max_head_kpa", 100.0) * (state["speed_pct"] / 100.0) ** 2
                            ) if not state["fault"] else 0.0
                        )
                    flows[(oid, "pressure")] = state["pressure_kpa"]
                elif item["type"] == "pipe":
                    state["flow"] = 0.0
                    state["process_in"] = 0.0
                    state["process_out"] = 0.0
                    state["pressure_in_kpa"] = 0.0
                    state["pressure_kpa"] = 0.0
                    state["pressure_drop_kpa"] = 0.0
                    flows[(oid, "process_out")] = 0.0
                    flows[(oid, "pressure")] = 0.0
                elif item["type"] == "reactor":
                    state["flow"] = 0.0
                    state["process_in"] = 0.0
                    state["process_out"] = 0.0
                    state["pressure_kpa"] = 0.0
                    flows[(oid, "process_out")] = 0.0
                    flows[(oid, "pressure")] = 0.0
                elif item["type"] == "flow_splitter":
                    state["process_in"] = state["process_out_a"] = state["process_out_b"] = 0.0
                    state["pressure_kpa"] = 0.0
                    flows[(oid, "process_out_a")] = 0.0
                    flows[(oid, "process_out_b")] = 0.0
                    flows[(oid, "pressure")] = 0.0
                elif item["type"] == "flow_mixer":
                    state["process_in_a"] = state["process_in_b"] = state["flow"] = 0.0
                    state["pressure_kpa"] = 0.0
                    state["pressure_drop_kpa"] = 0.0
                    flows[(oid, "process_out")] = 0.0
                    flows[(oid, "pressure")] = 0.0
                elif item["type"] == "proportional_valve":
                    flows[(oid, "process_out")] = 0.0
                elif item["type"] == "tank":
                    flows[(oid, "outlet")] = state["flow"] if state["volume_liters"] > 0 else 0.0
                    flows[(oid, "pressure")] = state["pressure_kpa"]

            incoming = {oid: {} for oid, item in self.objects.items() if item["type"] == "tank"}
            drained = {oid: 0.0 for oid in incoming}
            mixer_inputs = {oid: {} for oid, item in self.objects.items() if item["type"] == "flow_mixer"}
            propagation_passes = 1 if self._process_graph_acyclic else len(self._ordered_process_connections) + 1
            previous_iteration = None
            self._last_process_iterations = 0
            self._process_converged = self._process_graph_acyclic
            for iteration in range(propagation_passes):
                for link in self._ordered_process_connections:
                    source = (link["source"]["object_id"], link["source"]["port"])
                    target_id, target_port = link["target"]["object_id"], link["target"]["port"]
                    if source not in flows:
                        continue
                    value = self._branch_flows.get(link["connection_id"], flows[source])
                    source_pressure = flows.get((source[0], "pressure"), 0.0)
                    target_item = self.objects[target_id]
                    if target_item["type"] in {"valve", "proportional_valve"} and target_port == "process_in":
                        valve = self.states[target_id]
                        valve["process_in"] = value
                        if target_item["type"] == "proportional_valve":
                            passed = min(value, self._valve_flow_capacity(target_id))
                        else:
                            passed = min(value, self._valve_flow_capacity(target_id))
                        valve["process_out"] = passed
                        valve["flow"] = passed
                        rated_flow = target_item.get("flow_rate_lpm", 0.0)
                        valve["pressure_in_kpa"] = source_pressure
                        valve["pressure_drop_kpa"] = (
                            target_item.get("pressure_drop_kpa", 0.0) * (passed / rated_flow) ** 2
                            if rated_flow > 0.0 else 0.0
                        ) + self._pressure_drop_overrides.get(target_id, 0.0)
                        valve["pressure_kpa"] = max(0.0, source_pressure - valve["pressure_drop_kpa"])
                        flows[(target_id, "process_out")] = passed
                        flows[(target_id, "pressure")] = valve["pressure_kpa"]
                        source_item = self.objects[source[0]]
                        if source_item["type"] == "tank":
                            drained[source[0]] = passed
                    elif target_item["type"] == "pipe" and target_port == "process_in":
                        pipe = self.states[target_id]
                        pipe["process_in"] = value
                        passed = min(value, target_item["max_flow_lpm"])
                        pipe["process_out"] = passed
                        pipe["flow"] = passed
                        pipe["pressure_in_kpa"] = source_pressure
                        pipe["pressure_drop_kpa"] = (
                            self._darcy_weisbach_pressure_drop(target_item, passed)
                            if target_item.get("loss_model", "nominal") == "darcy_weisbach"
                            else self._pipe_resistance(target_item) * passed * passed
                        ) + self._pipe_minor_loss_drop(target_item, passed) + self._pipe_elevation_head_kpa(target_item) + self._pressure_drop_overrides.get(target_id, 0.0)
                        pipe["pressure_kpa"] = max(0.0, source_pressure - pipe["pressure_drop_kpa"])
                        flows[(target_id, "process_out")] = passed
                        flows[(target_id, "pressure")] = pipe["pressure_kpa"]
                        if self.objects[source[0]]["type"] == "tank" and source[1] == "outlet":
                            drained[source[0]] = passed
                    elif target_item["type"] == "reactor" and target_port == "process_in":
                        reactor = self.states[target_id]
                        reactor["process_in"] = value
                        reactor["process_out"] = value
                        reactor["flow"] = value
                        reactor["pressure_kpa"] = source_pressure
                        flows[(target_id, "process_out")] = value
                        flows[(target_id, "pressure")] = source_pressure
                        if self.objects[source[0]]["type"] == "tank":
                            drained[source[0]] = value
                    elif target_item["type"] in {"valve", "proportional_valve"} and target_port == "process_in" and source[1] == "pressure":
                        flows[(target_id, "pressure")] = value
                    elif target_item["type"] == "tank" and target_port == "inlet":
                        incoming[target_id][link["connection_id"]] = value
                        if self.objects[source[0]]["type"] == "tank" and source[1] == "outlet":
                            drained[source[0]] = value
                    elif target_item["type"] == "flow_splitter" and target_port == "process_in":
                        splitter = self.states[target_id]
                        splitter["process_in"] = value
                        splitter["pressure_kpa"] = source_pressure
                        if target_id in self._splitter_flows:
                            passed_a, passed_b = self._splitter_flows[target_id]
                        else:
                            capacities = self._splitter_capacities.get(target_id, (value, value))
                            passed_a, passed_b = self._split_flow(value, splitter["split_ratio_pct"], capacities)
                        splitter["process_in"] = passed_a + passed_b
                        splitter["process_out_a"], splitter["process_out_b"] = passed_a, passed_b
                        flows[(target_id, "process_out_a")] = passed_a
                        flows[(target_id, "process_out_b")] = passed_b
                        flows[(target_id, "pressure")] = source_pressure
                        if self.objects[source[0]]["type"] == "tank" and source[1] == "outlet":
                            drained[source[0]] = passed_a + passed_b
                    elif target_item["type"] == "flow_mixer" and target_port in {"process_in_a", "process_in_b"}:
                        mixer = self.states[target_id]
                        mixer_inputs[target_id][target_port] = value
                        mixer[target_port] = value
                        combined = sum(mixer_inputs[target_id].values())
                        mixer["flow"] = combined
                        pressures = [flows.get((link["source"]["object_id"], "pressure"), 0.0)
                                     for link in self.process_connections
                                     if link["target"]["object_id"] == target_id
                                     and link["target"]["port"] in mixer_inputs[target_id]
                                     and mixer_inputs[target_id][link["target"]["port"]] > 0]
                        mixer["pressure_drop_kpa"] = self._pressure_drop(
                            self._mixer_resistance(target_item), combined
                        )
                        if target_id in self._quadratic_mixer_pressures:
                            mixer["pressure_kpa"] = self._quadratic_mixer_pressures[target_id]
                        else:
                            mixer["pressure_kpa"] = max(
                                0.0, min(pressures, default=source_pressure)
                                - mixer["pressure_drop_kpa"]
                            )
                        flows[(target_id, "process_out")] = combined
                        flows[(target_id, "pressure")] = mixer["pressure_kpa"]
                    elif target_item["type"] == "pump" and target_port == "suction":
                        pump = self.states[target_id]
                        pump["suction_flow_lpm"] = value
                        pump["suction_pressure_kpa"] = max(0.0, source_pressure)
                        if self.objects[source[0]]["type"] == "tank" and source[1] == "outlet":
                            drained[source[0]] = value

                current_iteration = {
                    **{("flow", *key): value for key, value in flows.items()},
                    **{("incoming", oid, connection_id): value
                       for oid, connections in incoming.items()
                       for connection_id, value in connections.items()},
                    **{("drained", oid): value for oid, value in drained.items()},
                    **{("mixer", oid, port): value
                       for oid, ports in mixer_inputs.items()
                       for port, value in ports.items()},
                }
                self._last_process_iterations = iteration + 1
                if previous_iteration is not None and current_iteration.keys() == previous_iteration.keys():
                    if all(math.isclose(value, previous_iteration[key], rel_tol=1e-9, abs_tol=1e-9)
                           for key, value in current_iteration.items()):
                        self._process_converged = True
                        break
                previous_iteration = current_iteration

            self._apply_nodal_solution_states(incoming, drained, mixer_inputs)
            # Sample all upstream temperatures before updating any tank.
            supply = {
                oid: line.transfer(sum(incoming[oid].values()) * dt / 60,
                                   self.states[self.thermal_sources[oid]]["temperature_c"]
                                   if oid in self.thermal_sources else self.objects[oid].get("feed_temperature_c", 20.0))
                for oid, line in self.supply_lines.items()
            }

            for oid, item in self.objects.items():
                if item["type"] == "reactor":
                    state = self.states[oid]
                    turnover_per_min = max(0.0, state["process_in"]) / item["volume_liters"]
                    decay_per_min = turnover_per_min + item["reaction_rate_per_min"]
                    if dt > 0 and decay_per_min > 0:
                        equilibrium = (turnover_per_min * item["feed_concentration_mg_l"]
                                       / decay_per_min)
                        state["concentration_mg_l"] = equilibrium + (
                            state["concentration_mg_l"] - equilibrium
                        ) * math.exp(-decay_per_min * dt / 60.0)
                    continue
                if item["type"] != "tank":
                    continue
                state = self.states[oid]
                inflow = sum(incoming[oid].values())
                volume_before_step = state["volume_liters"]
                has_liquid = state["volume_liters"] > 0
                leak = state["leak_rate_lpm"] if has_liquid else 0.0
                demand = state["demand_lpm"] if has_liquid else 0.0
                if dt > 0.0 and leak + demand > 0.0:
                    available_sink_flow = volume_before_step * 60.0 / dt
                    sink_scale = min(1.0, available_sink_flow / (leak + demand))
                    leak *= sink_scale
                    demand *= sink_scale
                outflow = drained[oid] + leak + demand
                state["inflow_lpm"], state["outflow_lpm"] = inflow, outflow
                state["leak_lpm"] = leak
                state["effective_demand_lpm"] = demand
                heat_loss_per_min = item.get("heat_loss_rate_per_min", 0.0)
                heat_input_kw = sum(
                    self.states[link["source"]["object_id"]]["heat_kw"]
                    for link in self.thermal_connections
                    if link["target"]["object_id"] == oid
                )
                feed = supply.get(oid, item.get("feed_temperature_c", 20.0))
                state["inlet_temperature_c"] = feed
                if dt > 0 and oid in supply:
                    # Drain at the old temperature, mix incoming water, then
                    # apply supplied heat and ambient losses before overflow.
                    retained = max(0, volume_before_step - outflow * dt / 60)
                    added = inflow * dt / 60
                    mixed_volume = retained + added
                    if mixed_volume > 0:
                        mixed = (retained * state["temperature_c"] + added * feed) / mixed_volume
                        rise = heat_input_kw * dt / (4.186 * mixed_volume)
                        ambient = ambient_temperature(item, process_now)
                        state["temperature_c"] = approach(
                            mixed + rise, ambient, dt, 60 / heat_loss_per_min
                        ) if heat_loss_per_min else mixed + rise
                elif dt > 0 and heat_loss_per_min >= 0:
                    if volume_before_step <= 0 and inflow > 0:
                        state["temperature_c"] = item.get("feed_temperature_c", 20.0)
                    else:
                        turnover_per_min = inflow / volume_before_step if volume_before_step > 0 else 0.0
                        thermal_rate_per_min = turnover_per_min + heat_loss_per_min
                        heater_rate_c_per_min = (heat_input_kw * 60.0 / (4.186 * volume_before_step)
                                                 if volume_before_step > 0 else 0.0)
                        if thermal_rate_per_min > 0:
                            ambient = ambient_temperature(item, process_now)
                            equilibrium = ((turnover_per_min * feed + heat_loss_per_min * ambient
                                            + heater_rate_c_per_min)
                                           / thermal_rate_per_min)
                            state["temperature_c"] = equilibrium + (
                                state["temperature_c"] - equilibrium
                            ) * math.exp(-thermal_rate_per_min * dt / 60.0)
                        elif heater_rate_c_per_min > 0:
                            state["temperature_c"] += heater_rate_c_per_min * dt / 60.0
                unbounded_volume = volume_before_step + (inflow - outflow) * dt / 60.0
                overflow_this_step = max(0.0, unbounded_volume - item["capacity_liters"])
                state["overflow_liters"] += overflow_this_step
                state["overflow_lpm"] = overflow_this_step * 60.0 / dt if dt > 0 else 0.0
                state["volume_liters"] = min(item["capacity_liters"], max(0.0, unbounded_volume))
                state["balance_error_liters"] = state["volume_liters"] + overflow_this_step - unbounded_volume
                state["ambient_temperature_c"] = ambient_temperature(item, process_now)
                state["value"] = 100.0 * state["volume_liters"] / item["capacity_liters"]
                state["pressure_kpa"] = 9.80665 * (state["volume_liters"] / item["capacity_liters"]) * item.get("height_m", 2.0)

            for link in self.process_connections:
                if link["target"]["port"] != "measurement":
                    continue
                source = link["source"]
                source_state = self.states[source["object_id"]]
                source_port = source["port"]
                measured_by_port = {
                    "flow": source_state["flow"],
                    "process_out": source_state["process_out"],
                    "process_out_a": source_state["process_out_a"],
                    "process_out_b": source_state["process_out_b"],
                    "outlet": source_state["flow"],
                    "level": source_state["value"],
                    "pressure": source_state["pressure_kpa"],
                    "concentration": source_state["concentration_mg_l"],
                    "temperature": source_state["temperature_c"],
                }
                measured = measured_by_port[source_port]
                sensor, item = self.states[link["target"]["object_id"]], self.objects[link["target"]["object_id"]]
                lo, hi = item["min_value"], item["max_value"]
                mapped = (lo + min(100.0, max(0.0, measured)) * (hi - lo) / 100.0
                          if source_port == "level" else min(hi, max(lo, measured)))
                if not sensor["fault"]:
                    self._measure(item["object_id"], mapped, process_now)
            self.balance = cycle_balance(self.objects, self.states, dt)
            self.generation += 1
            self.simulated_time = process_now
            self.process_cycle_metrics["simulated_time_seconds"] = round(process_now, 9)

    def _measure(self, oid, raw, now):
        state, item = self.states[oid], self.objects[oid]
        settings = item.get("simulation", {})
        lo, hi = item.get("min_value", 0), item.get("max_value", 100)
        noise = settings.get("noise", 0)
        if noise:
            rng = self.sensor_random[oid]
            if isinstance(rng, int):
                seed = hashlib.sha256(f"{rng}:{self.generation + 1}".encode("ascii")).digest()[:8]
                rng = random.Random(int.from_bytes(seed, "big"))
            raw += rng.uniform(-1, 1) * noise * (hi - lo)
        indicated = self.instruments[oid].read(raw, settings, now, lo, hi)
        state["value"] = state["override"] if state["override"] is not None else indicated

    def clock_state(self):
        return {"paused": self.paused, "speed": self.speed, "seconds": round(self.simulated_time, 9),
                "step_ms": self.cycle_ms, "epoch": self.clock_epoch, "steps": self.manual_steps}

    def control_clock(self, payload):
        # Serialize commands across the PLC barrier, which temporarily releases self.lock.
        with self.cycle_gate, self.lock:
            action = payload["action"]
            if action == "speed":
                speed = payload["speed"]
                if type(speed) not in (int, float) or speed not in (0.1, 0.5, 1, 2, 5, 10):
                    raise ValueError("Invalid process speed")
                self.speed = speed
                self.tick_credit = 0
            elif action in ("pause", "resume"):
                self.paused = action == "pause"
            elif action == "step" and self.paused:
                self.step(synchronize=True, fixed_dt_seconds=self.cycle_ms / 1000)
                self.manual_steps += 1
            elif action == "reset" and self.paused:
                fresh = FieldEngine(self.config, self.clock)
                # Retain transport sequence guards and locks used by HTTP threads.
                for name in ("states", "sensor_random", "instruments", "supply_lines", "simulated_time",
                             "generation", "process_cycle_metrics", "last_plc_synchronization",
                             "_nodal_runtime_solution", "nodal_error", "balance", "_process_converged",
                             "_last_process_iterations", "last_step"):
                    setattr(self, name, getattr(fresh, name))
                self.pending_frames.clear()
                self.acknowledged_frames.clear()
                self.tick_credit = 0
                self.clock_epoch += 1
                self.manual_steps = 0
            else:
                raise ValueError("Pause the process before stepping or resetting")
            return self.clock_state()

    def scheduled_cycle(self, period):
        with self.cycle_gate:
            if self.paused:
                return False
            self.tick_credit += round(self.speed * 10)
            count, self.tick_credit = divmod(self.tick_credit, 10)
            # Sample real I/O once per wall tick. Keep the physical integration
            # interval constant even when advancing multiple virtual ticks.
            for index in range(count):
                if index == 0:
                    self.step(synchronize=True, fixed_dt_seconds=period)
                else:
                    self.step(fixed_dt_seconds=period, hold_inputs=True)
            return bool(count)

    def exchange(self, payload):
        node_id = payload["node_id"]
        scan_sequence = payload.get("output_scan_sequence")
        request_sequence = payload.get("bridge_request_sequence")
        session_id = payload.get("bridge_session_id")
        if session_id is not None and (
                type(session_id) is not str or len(session_id) != 32
                or any(character not in "0123456789abcdef" for character in session_id)):
            raise ValueError("bridge_session_id must be a 32-character lowercase hexadecimal string")
        for name, value in (("output_scan_sequence", scan_sequence),
                            ("bridge_request_sequence", request_sequence)):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError(f"{name} must be a non-negative integer")
        with self.lock:
            retired = self.retired_bridge_sessions.get(node_id, set())
            if session_id is not None:
                if session_id in retired:
                    raise StaleFieldFrameError("retired bridge_session_id")
            active_session = self.bridge_sessions.get(node_id)
            session_changed = session_id is not None and (
                (active_session is not None and session_id != active_session)
                or (active_session is None and node_id in self.last_output_scan_sequence))
            last_request = -1 if session_changed else self.last_bridge_request_sequence.get(node_id, -1)
            last_scan = -1 if session_changed else self.last_output_scan_sequence.get(node_id, -1)
            if (request_sequence is not None
                    and request_sequence <= last_request):
                raise StaleFieldFrameError("stale bridge_request_sequence")
            if (scan_sequence is not None
                    and scan_sequence < last_scan):
                raise StaleFieldFrameError("stale output_scan_sequence")
            # Validate the complete frame before accepting any command.
            commands = []
            for link in self.connections:
                if link["source"]["kind"] == "device" and link["source"]["node_id"] == node_id:
                    if link["connection_id"] in payload.get("outputs", {}):
                        value = payload["outputs"][link["connection_id"]]
                        target_type = self.objects[link["target"]["object_id"]]["type"] if link["target"].get("kind") == "field" else None
                        if link.get("conversion") and target_type in {"proportional_valve", "variable_speed_drive"}:
                            if type(value) is not int or not 0 <= value <= 65535:
                                raise ValueError("scaled Modbus setpoint must be a UINT16 value from 0 to 65535")
                        value = self.convert_signal_value(link, value)
                        target_item = self.objects[link["target"]["object_id"]]
                        if target_item["type"] in {"proportional_valve", "variable_speed_drive"}:
                            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
                                raise ValueError("analog actuator command must be a finite percentage from 0 to 100")
                        elif type(value) is not bool:
                            raise ValueError("actuator command must be BOOL")
                        commands.append((link["target"]["object_id"], value))
            duplicate_scan = scan_sequence is not None and (
                not session_changed and scan_sequence == self.last_output_scan_sequence.get(node_id))
            if duplicate_scan and commands != self.last_output_commands.get(node_id):
                raise StaleFieldFrameError("duplicate output_scan_sequence has different outputs")
            if session_changed:
                if active_session is not None:
                    self.retired_bridge_sessions.setdefault(node_id, deque(maxlen=32)).append(active_session)
                self.last_output_scan_sequence.pop(node_id, None)
                self.last_output_commands.pop(node_id, None)
                self.last_bridge_request_sequence.pop(node_id, None)
                self.pending_frames.pop(node_id, None)
                self.acknowledged_frames.pop(node_id, None)
            if session_id is not None:
                self.bridge_sessions[node_id] = session_id
            self.last_seen[node_id] = self.clock()
            if request_sequence is not None:
                self.last_bridge_request_sequence[node_id] = request_sequence
            if scan_sequence is None or not duplicate_scan:
                self.pending_frames[node_id] = {
                    "commands": commands,
                    "output_scan_sequence": scan_sequence,
                    "received_at": self.clock(),
                }
            if scan_sequence is not None and not duplicate_scan:
                self.last_output_scan_sequence[node_id] = scan_sequence
                self.last_output_commands[node_id] = commands
            self.frame_condition.notify_all()
            acknowledged = self.acknowledged_frames.get(node_id, {})
            return {
                "inputs": {
                    link["connection_id"]: self.signal_value(link)
                    for link in self.connections
                    if link["source"]["kind"] == "field" and link["target"]["node_id"] == node_id
                },
                "input_quality": {
                    link["connection_id"]: (
                        "fault" if self.states[link["source"]["object_id"]].get("fault", False) else "good"
                    )
                    for link in self.connections
                    if link["source"]["kind"] == "field" and link["target"]["node_id"] == node_id
                },
                "generation": self.generation,
                "simulation_clock": self.clock_state(),
                "output_scan_sequence": scan_sequence,
                "bridge_request_sequence": request_sequence,
                "bridge_session_id": session_id,
                "acknowledged_output_scan_sequence": acknowledged.get("output_scan_sequence"),
                "acknowledged_generation": acknowledged.get("generation"),
            }

    def signal_value(self, link):
        value = self.states[link["source"]["object_id"]][link["source"]["port"]]
        return self.convert_signal_value(link, value)

    def record_process_cycle(self, duration_seconds):
        """Record wall-clock work duration for one autonomous process tick."""
        duration_ms = round(max(0.0, duration_seconds) * 1000, 3)
        with self.lock:
            metrics = self.process_cycle_metrics
            metrics["cycles"] += 1
            metrics["last_duration_ms"] = duration_ms
            metrics["max_duration_ms"] = max(metrics["max_duration_ms"], duration_ms)

    def record_process_overrun(self, skipped_slots):
        """Record nominal cycle slots skipped after an overrun."""
        if skipped_slots <= 0:
            return
        with self.lock:
            metrics = self.process_cycle_metrics
            metrics["overruns"] += 1
            metrics["skipped_slots"] += skipped_slots

    def convert_signal_value(self, link, value):
        scale = link.get("conversion")
        if scale:
            ratio = min(1, max(0, (value - scale["input_min"]) / (scale["input_max"] - scale["input_min"])))
            scaled = scale["output_min"] + ratio * (scale["output_max"] - scale["output_min"])
            target = self.objects.get(link["target"].get("object_id"))
            value = float(scaled) if target and target["type"] in {"proportional_valve", "variable_speed_drive"} else round(scaled)
        return value

    def control(self, payload):
        oid = payload["object_id"]
        with self.lock:
            item, state = self.objects[oid], self.states[oid]
            override = payload.get("override")
            if "fault" in payload:
                if item["type"] not in {"valve", "proportional_valve", "variable_speed_drive", "motor", "pump", "heater", "analog_sensor", "digital_input", "alarm"} or type(payload["fault"]) is not bool:
                    raise ValueError("fault requires an actuator or sensor and a boolean")
            if "override" in payload:
                if item["type"] == "analog_sensor":
                    if override is not None and (type(override) not in (int, float) or not math.isfinite(override) or not item.get("min_value", 0) <= override <= item.get("max_value", 100)):
                        raise ValueError("sensor override is outside its range")
                elif item["type"] in {"digital_input", "alarm"}:
                    if override is not None and type(override) is not bool:
                        raise ValueError("digital override must be boolean")
                else:
                    raise ValueError("actuators receive commands through their controller")
            demand = payload.get("demand_flow_lpm")
            if "demand_flow_lpm" in payload:
                if item["type"] != "tank" or type(demand) not in (int, float) or not math.isfinite(demand) or not 0 <= demand <= 3.4e38:
                    raise ValueError("demand_flow_lpm requires a tank and a finite non-negative flow")
            leak_rate = payload.get("leak_flow_lpm")
            if "leak_flow_lpm" in payload:
                if item["type"] != "tank" or type(leak_rate) not in (int, float) or not math.isfinite(leak_rate) or not 0 <= leak_rate <= 3.4e38:
                    raise ValueError("leak_flow_lpm requires a tank and a finite non-negative flow")

            # Validate every field above before mutating state. A combined
            # request with one invalid control must not partially apply others.
            if "override" in payload:
                state["override"] = override
            if "demand_flow_lpm" in payload:
                state["demand_lpm"] = demand
            if "leak_flow_lpm" in payload:
                state["leak_rate_lpm"] = leak_rate
            if "fault" in payload:
                state["fault"] = payload["fault"]
            return self.snapshot()

    def snapshot(self):
        with self.lock:
            now = self.clock()
            iteration_limit = 1 if self._process_graph_acyclic else len(self._ordered_process_connections) + 1
            connections = []
            for link in self.connections:
                node = link["source"] if link["source"]["kind"] == "device" else link["target"]
                last = self.last_seen.get(node["node_id"])
                source_fault = (link["source"]["kind"] == "field" and
                                self.states[link["source"]["object_id"]]["fault"])
                quality = ("fault" if source_fault else "waiting" if last is None
                           else "stale" if now - last > self.bridge_timeout_ms / 1000 else "good")
                connections.append({"connection_id": link["connection_id"], "quality": quality, "age_ms": round((now-last)*1000) if last is not None else None})
            return {
                "objects": [{"object_id": oid, **{key: value for key, value in state.items() if key != "changed"}} for oid, state in self.states.items()],
                "connections": connections,
                "process_connections": [{"connection_id": item["connection_id"], "quality": "good"} for item in self.process_connections],
                "process_solver": {
                    "mode": "single_pass" if self._process_graph_acyclic else "iterative",
                    "converged": self._process_converged,
                    "iterations": self._last_process_iterations,
                    "iteration_limit": iteration_limit,
                },
                "plc_synchronization": dict(self.last_plc_synchronization),
                "process_cycle": dict(self.process_cycle_metrics),
                "simulation_clock": self.clock_state(),
                "balance": self.balance,
                "hydraulics": {
                    "method": "nodal" if self._nodal_runtime_solution else "compatibility",
                    "fallback_reason": self.nodal_error,
                    "residual": self._nodal_runtime_solution["solution"].residual if self._nodal_runtime_solution else None,
                },
            }


def create_handler(engine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/capabilities":
                self.respond(field_runtime_capabilities()); return
            if self.path != "/snapshot":
                self.send_error(404); return
            self.respond(engine.snapshot())

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 1_048_576:
                    raise ValueError("invalid frame length")
                payload = json.loads(self.rfile.read(length))
                if self.path == "/clock" and self.client_address[0] == "127.0.0.1":
                    result = engine.control_clock(payload)
                elif self.path == "/exchange": result = engine.exchange(payload)
                elif self.path == "/control": result = engine.control(payload)
                else: self.send_error(404); return
                self.respond(result)
            except StaleFieldFrameError as error:
                self.respond({"detail": str(error)}, 409)
            except (KeyError, ValueError, TypeError) as error:
                self.respond({"detail": str(error)}, 422)

        def respond(self, value, status=200):
            body = json.dumps(value, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)

    return Handler


def run_process_cycle(engine, stop_event, monotonic=time.monotonic):
    """Advance field physics at a fixed software period, independent of I/O."""
    period = engine.cycle_ms / 1000
    deadline = monotonic() + period
    while not stop_event.is_set():
        now = monotonic()
        if now > deadline:
            # Skip expired slots instead of running catch-up bursts.
            missed = int((now - deadline) / period) + 1
            deadline += missed * period
            engine.record_process_overrun(missed)
            LOGGER.warning("Field process overrun; skipped %d nominal cycle(s)", missed)
        if stop_event.wait(max(0.0, deadline - now)):
            break
        cycle_started = monotonic()
        if engine.scheduled_cycle(period):
            engine.record_process_cycle(monotonic() - cycle_started)
        deadline += period


def main():
    engine = FieldEngine(json.loads(os.environ["FIELD_CONFIG"]))
    stop = threading.Event()
    cycle_worker = threading.Thread(target=run_process_cycle, args=(engine, stop),
                                     name="field-process-cycle", daemon=True)
    cycle_worker.start()

    print(f"Independent field simulator listening on internal TCP/8765; process cycle={engine.cycle_ms}ms", flush=True)
    server = ThreadingHTTPServer(("0.0.0.0", 8765), create_handler(engine))
    try:
        server.serve_forever()
    finally:
        stop.set()
        server.server_close()
        cycle_worker.join(timeout=1)


if __name__ == "__main__":
    main()
