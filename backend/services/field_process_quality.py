"""Read process-quality diagnostics from a managed protocol server container."""

from __future__ import annotations

import json
from typing import Any

from docker.errors import DockerException

from services.docker_manager import DockerManagerError
from services.plc_operations import _managed_container


_FIELD_QUALITY_SCRIPT = '''import json,sys
from field_bridge import quality_for
addresses=json.loads(sys.argv[1])
result={}
for address in addresses:
 item=quality_for(address)
 if item is None: result[address]='waiting'
 elif item.get('quality') in {'waiting','stale'}: result[address]=item['quality']
 elif item.get('process_quality') in {'fault','good'}: result[address]=item['process_quality']
 else: result[address]='unknown'
print(json.dumps(result))
'''


def read_field_process_quality(
    manager: Any, scenario_id: str, device: dict[str, Any],
) -> dict[str, str]:
    """Return field-fault quality keyed by protocol address; never reads process values."""
    bindings = device.get("config", {}).get("field_bridge", {}).get("bindings", [])
    addresses = sorted({
        binding["address"] for binding in bindings
        if binding.get("direction") == "input" and isinstance(binding.get("address"), str)
    })
    if not addresses:
        return {}
    container = _managed_container(manager, scenario_id, device["node_id"])
    try:
        result = container.exec_run(["python", "-c", _FIELD_QUALITY_SCRIPT, json.dumps(addresses)],
                                    stdout=True, stderr=True, demux=False)
    except DockerException as error:
        raise DockerManagerError(f"Unable to read field process quality: {error}") from error
    output = result.output.decode("utf-8", errors="replace") if isinstance(result.output, bytes) else str(result.output)
    if result.exit_code:
        raise DockerManagerError("Unable to read field process quality from protocol server")
    try:
        quality = json.loads(output.strip().splitlines()[-1])
    except (ValueError, IndexError) as error:
        raise DockerManagerError("Protocol server returned invalid field process quality") from error
    allowed = {"good", "fault", "waiting", "stale", "unknown"}
    if not isinstance(quality, dict) or set(quality) != set(addresses) or any(
            value not in allowed for value in quality.values()):
        raise DockerManagerError("Protocol server returned invalid field process quality")
    return quality
