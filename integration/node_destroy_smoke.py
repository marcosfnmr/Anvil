#!/usr/bin/env python3
"""Verify per-node destruction against Docker without touching Anvil previews.

Requires an already available Python image (default: python:3.11-slim) and a
Docker daemon. The smoke creates three uniquely named, network-isolated,
read-only containers with no mounts or published ports; it destroys one node
through DockerManager, checks its peer and a foreign scenario, then cleans up.
"""
from __future__ import annotations

import os
from uuid import uuid4

import docker
from docker.errors import NotFound

from services.docker_manager import DockerManager


def main() -> None:
    image = os.environ.get("ANVIL_DESTROY_SMOKE_IMAGE", "python:3.11-slim")
    client = docker.from_env()
    client.ping()
    client.images.get(image)  # Fail closed; this smoke does not pull images.
    scenario_id = f"node-destroy-smoke-{uuid4()}"
    foreign_scenario_id = f"node-destroy-foreign-{uuid4()}"
    created = []

    def launch(scenario: str, node_id: str):
        container = client.containers.run(
            image,
            ["300"],
            entrypoint=["/bin/sleep"],
            detach=True,
            name=f"{scenario}-{node_id}",
            labels={
                "anvil.managed": "true",
                "anvil.scenario_id": scenario,
                "anvil.node_id": node_id,
            },
            network_mode="none",
            read_only=True,
            mem_limit="64m",
            nano_cpus=100_000_000,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
        )
        created.append(container)
        return container

    try:
        target = launch(scenario_id, "target-plc")
        peer = launch(scenario_id, "peer-plc")
        foreign = launch(foreign_scenario_id, "foreign-plc")
        status = DockerManager(client=client).destroy_node(
            scenario_id,
            {"node_id": "target-plc", "device_type": "plc-s7"},
        )
        try:
            target.reload()
        except NotFound:
            pass
        else:
            raise AssertionError("target container still exists after destroy")
        peer.reload()
        foreign.reload()
        if peer.status != "running":
            raise AssertionError(f"peer container changed unexpectedly: {peer.status}")
        if foreign.status != "running":
            raise AssertionError(f"foreign scenario changed unexpectedly: {foreign.status}")
        reported = {item.get("node_id") for item in status.get("containers", [])}
        if "peer-plc" not in reported or "target-plc" in reported:
            raise AssertionError(f"unexpected runtime status after destroy: {sorted(reported)}")
        print(
            f"PASS: {scenario_id} removed target-plc, preserved peer-plc and foreign-plc; "
            "no ports or mounts were created"
        )
    finally:
        for container in created:
            try:
                container.remove(force=True)
            except NotFound:
                pass


if __name__ == "__main__":
    main()
