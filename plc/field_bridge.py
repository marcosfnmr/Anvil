"""Asynchronous internal signal wiring, applied on the device's local cycle."""
import json
import logging
import threading
import time
import uuid
import urllib.request
import os
from timing import FixedRateCycle


LOGGER = logging.getLogger("anvil.field_bridge")


def quality_for(address):
    try:
        with open('/tmp/anvil-field-links.json') as source:
            data = json.load(source).get(address)
    except (OSError, ValueError):
        return None
    if data is None:
        return None
    last = data.pop('last_success', None)
    age = (time.time() - last) * 1000 if last is not None else None
    timeout_ms = data.get('stale_timeout_ms', 2000)
    return {**data, 'age_ms': round(age) if age is not None else None,
            'quality': 'waiting' if last is None else 'stale' if age > timeout_ms else 'good'}


class FieldBridge:
    def __init__(self, config, stop_event, monotonic=None):
        self.config = config
        self.stop = stop_event
        self.interval = max(0.01, config.get("scan_cycle_ms", 100) / 1000)
        self.clock = monotonic or time.monotonic
        self.lock = threading.Lock()
        self.outputs = {}
        self.inputs = {}
        self.input_quality = {}
        self.local_quality_path = config.get('local_quality_path', '/tmp/anvil-field-links.json')
        self.output_scan_sequence = 0
        self.bridge_request_sequence = 0
        self.bridge_session_id = uuid.uuid4().hex
        self.stale_timeout_ms = config.get("stale_timeout_ms", 2000)
        self.input_generation = None
        self.acknowledged_output_scan_sequence = None
        self.acknowledged_generation = None
        self.last_consumed_generation = None
        self.last_success = None
        self.process_clock = None
        self.consumed_step = (0, 0)
        self.logic_time = 0.0
        self.thread = threading.Thread(target=self.run, daemon=True)

    def scan_duration(self, elapsed):
        """Keep transport polling in real time while the simulated PLC is paused."""
        with self.lock:
            state = self.process_clock
            if state is not None:
                marker = (state["epoch"], state["steps"])
                if state["paused"]:
                    if marker[1] == 0 or marker == self.consumed_step:
                        self.consumed_step = marker
                        return None
                    elapsed = state["step_ms"] / 1000
                else:
                    elapsed *= state["speed"]
                self.consumed_step = marker
            self.logic_time += elapsed
            return elapsed

    def start(self):
        self.publish_quality()
        self.thread.start()

    def publish_quality(self):
        with self.lock:
            metadata = {'last_success': self.last_success,
                        'input_generation': self.input_generation,
                        'consumed_generation': self.last_consumed_generation,
                        'output_scan_sequence': self.output_scan_sequence,
                        'acknowledged_output_scan_sequence': self.acknowledged_output_scan_sequence,
                        'acknowledged_generation': self.acknowledged_generation,
                        'bridge_request_sequence': self.bridge_request_sequence,
                        'bridge_session_id': self.bridge_session_id}
        data = {binding['address']: {**metadata,
                'source_node_id': binding.get('field_id'), 'source_address': binding.get('field_port'),
                'stale_timeout_ms': self.stale_timeout_ms,
                **({'process_quality': self.input_quality.get(binding['connection_id'], 'unknown')}
                   if binding.get('direction') == 'input' and binding.get('connection_id') else {})}
                for binding in self.config['bindings']}
        paths = {self.local_quality_path}
        if self.config.get('quality_path'):
            paths.add(self.config['quality_path'])
        for path in paths:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            temporary = path + '.tmp'
            with open(temporary, 'w') as target:
                json.dump(data, target)
            os.replace(temporary, path)

    def exchange(self, outputs, scan_sequence=None):
        with self.lock:
            self.outputs = dict(outputs)
            if scan_sequence is None:
                self.output_scan_sequence += 1
            else:
                self.output_scan_sequence = scan_sequence
            # Keep last input values if the field runtime disappears.
            self.last_consumed_generation = self.input_generation
            return dict(self.inputs)

    def run(self):
        scheduler = FixedRateCycle(self.interval, self.clock)
        while not self.stop.is_set():
            with self.lock:
                self.bridge_request_sequence += 1
                request_sequence = self.bridge_request_sequence
                output_sequence = self.output_scan_sequence
                payload = {"node_id": self.config["node_id"], "outputs": dict(self.outputs),
                           "output_scan_sequence": output_sequence,
                           "bridge_request_sequence": request_sequence,
                           "bridge_session_id": self.bridge_session_id}
            try:
                req = urllib.request.Request(self.config["url"], data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=.5) as response:
                    result = json.load(response)
                values = result["inputs"]
                for key, expected in (("bridge_request_sequence", request_sequence),
                                      ("output_scan_sequence", output_sequence)):
                    echoed = result.get(key)
                    if echoed is not None and (type(echoed) is not int or echoed != expected):
                        raise ValueError(f"field runtime returned an invalid {key}")
                echoed_session = result.get("bridge_session_id")
                if echoed_session is not None and echoed_session != self.bridge_session_id:
                    raise ValueError("field runtime returned a different bridge session")
                generation = result.get("generation")
                if generation is not None and (type(generation) is not int or generation < 0):
                    raise ValueError("field runtime returned an invalid generation")
                acknowledged_output = result.get("acknowledged_output_scan_sequence")
                if acknowledged_output is not None and (
                        type(acknowledged_output) is not int or acknowledged_output < 0
                        or acknowledged_output > output_sequence):
                    raise ValueError("field runtime returned an invalid acknowledged output scan")
                acknowledged_generation = result.get("acknowledged_generation")
                if acknowledged_generation is not None and (
                        type(acknowledged_generation) is not int or acknowledged_generation < 0
                        or (generation is not None and acknowledged_generation > generation)):
                    raise ValueError("field runtime returned an invalid acknowledged generation")
                qualities = result.get('input_quality', {})
                if not isinstance(qualities, dict) or any(
                        not isinstance(key, str) or value not in {'good', 'fault'}
                        for key, value in qualities.items()):
                    raise ValueError("field runtime returned invalid input quality")
                clock = result.get("simulation_clock")
                if clock is not None and not (
                    isinstance(clock, dict) and type(clock.get("paused")) is bool
                    and type(clock.get("speed")) in (float, int) and clock["speed"] in (0.1, 0.5, 1, 2, 5, 10)
                    and all(type(clock.get(k)) is int and clock[k] >= 0 for k in ("epoch", "steps", "step_ms"))
                    and 10 <= clock["step_ms"] <= 5000
                ):
                    raise ValueError("Invalid process clock")
                with self.lock:
                    self.process_clock = clock
                    self.inputs = values
                    self.input_quality = qualities
                    self.input_generation = generation
                    self.acknowledged_output_scan_sequence = acknowledged_output
                    self.acknowledged_generation = acknowledged_generation
                    self.last_success = time.time()
            except (OSError, ValueError, KeyError):
                pass
            self.publish_quality()
            skipped = scheduler.wait_next(self.stop)
            if skipped:
                LOGGER.warning("Field bridge overrun; skipped %d nominal cycle(s)", skipped)
