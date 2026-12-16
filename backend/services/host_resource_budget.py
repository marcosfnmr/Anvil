"""Atomic aggregate reservations for active scenario container limits."""

from __future__ import annotations

import json

from sqlmodel import Session, select, update

from models.scenario import ScenarioNodeOperation, ScenarioRecord
from services.audit import record_audit_event
from services.docker_manager import DockerManager, host_resource_limits


ACTIVE_SCENARIO_STATES = ("deploying", "running", "partial", "error")


class HostResourceBudgetError(ValueError):
    """A host-wide resource reservation could not be safely acquired."""


def reserve_scenario_resources(
    session: Session, scenario_id: str, runtime_devices: list[dict],
) -> tuple[int, int, int]:
    """Atomically move a stopped scenario to deploying if aggregate limits allow it.

    SQLite serializes the first write. The status transition and active-plan
    accounting stay in the same transaction, so concurrent API workers cannot
    both reserve the same remaining capacity.
    """
    if session.get_bind().dialect.name != "sqlite":
        raise HostResourceBudgetError("Host-wide deployment budgeting currently requires SQLite")

    session.rollback()
    try:
        result = session.exec(
            update(ScenarioRecord)
            .where(ScenarioRecord.id == scenario_id, ScenarioRecord.status == "stopped")
            .values(status="deploying", runtime_devices_json=json.dumps(runtime_devices))
        )
        if result.rowcount != 1:
            raise HostResourceBudgetError("Scenario is no longer stopped and cannot reserve host resources")

        # A complete redeployment recreates every planned node, so it supersedes
        # any prior intentional per-node destruction tombstones.
        session.exec(
            update(ScenarioNodeOperation)
            .where(ScenarioNodeOperation.scenario_id == scenario_id,
                   ScenarioNodeOperation.action == "destroy",
                   ScenarioNodeOperation.source == "api",
                   ScenarioNodeOperation.status == "completed")
            .values(status="cancelled", last_error="Superseded by a full scenario deployment")
        )

        session.expire_all()
        active_records = session.exec(
            select(ScenarioRecord).where(ScenarioRecord.status.in_(ACTIVE_SCENARIO_STATES))
        ).all()
        total_nodes = total_memory = total_nano_cpus = 0
        for record in active_records:
            try:
                plan = json.loads(record.runtime_devices_json)
                if not isinstance(plan, list):
                    raise ValueError("runtime plan is not a list")
                nodes, memory, nano_cpus = DockerManager.scenario_resource_totals(plan)
            except (RuntimeError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise HostResourceBudgetError(
                    f"Cannot safely estimate active scenario '{record.id}' resource limits"
                ) from error
            total_nodes += nodes
            total_memory += memory
            total_nano_cpus += nano_cpus

        max_nodes, max_memory, max_nano_cpus = host_resource_limits()
        if total_nodes > max_nodes or total_memory > max_memory or total_nano_cpus > max_nano_cpus:
            raise HostResourceBudgetError(
                "Host resource budget exceeded: active scenarios would request "
                f"{total_nodes}/{max_nodes} nodes, {total_memory}/{max_memory} memory bytes, "
                f"and {total_nano_cpus}/{max_nano_cpus} nanocpus. Stop another scenario or "
                "raise ANVIL_HOST_MAX_NODES, ANVIL_HOST_MAX_MEMORY_BYTES, or "
                "ANVIL_HOST_MAX_NANO_CPUS after reviewing host capacity."
            )

        record_audit_event(session, scenario_id, "scenario.status_changed", {
            "previous": "stopped", "status": "deploying",
        }, commit=False)
        record_audit_event(session, scenario_id, "scenario.resource_budget_reserved", {
            "active_nodes": total_nodes, "active_memory_bytes": total_memory,
            "active_nano_cpus": total_nano_cpus,
            "max_nodes": max_nodes, "max_memory_bytes": max_memory,
            "max_nano_cpus": max_nano_cpus,
        }, commit=False)
        session.commit()
        return total_nodes, total_memory, total_nano_cpus
    except Exception:
        # The reservation includes its status transition and destroy-tombstone
        # cancellation. Never leave either pending in a caller-owned Session if
        # validation/audit fails; a later request on that Session may commit it.
        session.rollback()
        raise
