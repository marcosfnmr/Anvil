from __future__ import annotations

import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from sqlmodel import Session, create_engine, select

from models.db import create_db_and_tables
from models.scenario import ScenarioNodeOperation, ScenarioRecord
from services.host_resource_budget import HostResourceBudgetError, reserve_scenario_resources


class HostResourceBudgetTests(unittest.TestCase):
    def test_unexpected_audit_failure_rolls_back_reservation_and_destroy_tombstone(self) -> None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        create_db_and_tables(engine)
        plan = [{"node_id": "plc", "device_type": "plc-s7"}]
        with Session(engine) as session:
            session.add(ScenarioRecord(
                id="scenario-a", name="scenario-a", network_json="{}", devices_json="[]",
                runtime_devices_json=json.dumps(plan), status="stopped",
            ))
            session.add(ScenarioNodeOperation(
                scenario_id="scenario-a", node_id="plc", action="destroy", source="api",
                status="completed",
            ))
            session.commit()

            with patch("services.host_resource_budget.host_resource_limits",
                       return_value=(64, 4 * 1024**3, 15_000_000_000)), \
                    patch("services.host_resource_budget.record_audit_event",
                          side_effect=RuntimeError("audit store unavailable")):
                with self.assertRaisesRegex(RuntimeError, "audit store unavailable"):
                    reserve_scenario_resources(session, "scenario-a", plan)

            # The caller may continue using and eventually commit this Session.
            # Neither half of the failed reservation may leak into that commit.
            session.add(ScenarioRecord(
                id="unrelated", name="unrelated", network_json="{}", devices_json="[]",
                runtime_devices_json="[]", status="stopped",
            ))
            session.commit()
            scenario = session.get(ScenarioRecord, "scenario-a")
            operation = session.exec(select(ScenarioNodeOperation)).one()
            self.assertEqual(scenario.status, "stopped")
            self.assertEqual(operation.status, "completed")
        engine.dispose()

    def test_concurrent_workers_cannot_double_reserve_sqlite_host_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine(
                f"sqlite:///{Path(directory) / 'budget.db'}",
                connect_args={"check_same_thread": False, "timeout": 10},
            )
            create_db_and_tables(engine)
            plan = [{"node_id": "plc", "device_type": "plc-s7"}]
            with Session(engine) as session:
                for scenario_id in ("scenario-a", "scenario-b"):
                    session.add(ScenarioRecord(
                        id=scenario_id, name=scenario_id, network_json="{}", devices_json="[]",
                        runtime_devices_json=json.dumps(plan), status="stopped",
                    ))
                session.commit()

            barrier = threading.Barrier(2)

            def reserve(scenario_id: str) -> str:
                barrier.wait(timeout=5)
                with Session(engine) as session:
                    try:
                        reserve_scenario_resources(session, scenario_id, plan)
                        return "reserved"
                    except HostResourceBudgetError:
                        return "rejected"

            with patch("services.host_resource_budget.host_resource_limits",
                       return_value=(1, 128 * 1024**2, 500_000_000)):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(reserve, ("scenario-a", "scenario-b")))

            self.assertCountEqual(results, ["reserved", "rejected"])
            with Session(engine) as session:
                states = {
                    row.id: row.status
                    for row in session.exec(select(ScenarioRecord)).all()
                }
            self.assertCountEqual(states.values(), ["deploying", "stopped"])
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
