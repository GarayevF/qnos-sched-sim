"""The QNPU of one node: processes, the network process and the dispatcher loop."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

import simpy

from qsched.config import SimConfig


class ProcState(Enum):
    IDLE = "idle"
    READY = "ready"
    RUNNING = "running"
    WAITING = "waiting"


@dataclass
class Subroutine:
    """A quantum block. With `entangle`, it starts with an entanglement request
    and `duration_ms` is the local part that runs after the qubit is delivered."""

    duration_ms: float
    entangle: bool = False
    qubits: int = 1
    requested: bool = False
    done: simpy.Event | None = None

    @property
    def qubits_needed(self) -> int:
        # An entangling block works on the qubit the network process hands over.
        return 0 if self.entangle else self.qubits


class UserProcess:
    def __init__(self, name: str):
        self.name = name
        self.state = ProcState.IDLE
        self.subroutine: Subroutine | None = None
        self.ready_since = 0.0
        self.holds_entangled_qubit = False


class NetworkProcess:
    name = "network"

    def __init__(self):
        self.state = ProcState.WAITING
        self.requests: deque[UserProcess] = deque()
        self.bin_start_ms = 0.0  # bin it was last made ready for
        self.latest_bin_ms = 0.0

    def on_bin_start(self, now: float) -> bool:
        """Become ready for this bin if a request is pending (A10)."""
        self.latest_bin_ms = now
        if not self.requests or self.state is ProcState.RUNNING:
            return False
        self.state = ProcState.READY
        self.bin_start_ms = now
        return True


@dataclass
class Record:
    start_ms: float
    end_ms: float
    process: str
    kind: str  # block, request, entangle or bin_skipped
    bin_start_ms: float | None = None
    success: bool | None = None


class Node:
    def __init__(
        self,
        env: simpy.Environment,
        cfg: SimConfig,
        scheduler,
        sample_entanglement_ms: Callable[[], float],
    ):
        self.env = env
        self.cfg = cfg
        self.scheduler = scheduler
        self.sample_entanglement_ms = sample_entanglement_ms
        self.free_qubits = cfg.qubits
        self.network = NetworkProcess()
        self.processes: list[UserProcess] = []
        self.log: list[Record] = []
        self._wakeup = env.event()
        env.process(self._bin_clock())
        env.process(self._dispatch())

    def add_process(self, name: str) -> UserProcess:
        proc = UserProcess(name)
        self.processes.append(proc)
        return proc

    def submit(self, proc: UserProcess, sub: Subroutine) -> simpy.Event:
        """Hand a subroutine to the QNPU. The returned event fires when it finishes."""
        assert proc.state is ProcState.IDLE, f"{proc.name} already has a subroutine (A13)"
        sub.done = self.env.event()
        proc.subroutine = sub
        self._make_ready(proc)
        return sub.done

    def ready_processes(self) -> list[UserProcess]:
        return [p for p in self.processes if p.state is ProcState.READY]

    def can_run(self, proc: UserProcess) -> bool:
        return proc.subroutine.qubits_needed <= self.free_qubits

    def _make_ready(self, proc: UserProcess):
        proc.state = ProcState.READY
        proc.ready_since = self.env.now
        self._wake()

    def _wake(self):
        if not self._wakeup.triggered:
            self._wakeup.succeed()

    def _bin_clock(self):
        while True:
            if self.network.on_bin_start(self.env.now):
                self._wake()
            yield self.env.timeout(self.cfg.time_bin_ms)

    def _dispatch(self):
        while True:
            proc = self.scheduler.pick(self)
            if proc is None:
                self._wakeup = self.env.event()
                yield self._wakeup
            elif proc is self.network:
                yield from self._run_network()
            else:
                yield from self._run_user(proc)

    def _run_user(self, proc: UserProcess):
        sub = proc.subroutine
        start = self.env.now
        if sub.entangle and not sub.requested:
            sub.requested = True
            proc.state = ProcState.WAITING
            self.network.requests.append(proc)
            self.log.append(Record(start, start, proc.name, "request"))
            return

        proc.state = ProcState.RUNNING
        self.free_qubits -= sub.qubits_needed
        yield self.env.timeout(sub.duration_ms)
        self.free_qubits += sub.qubits_needed
        if proc.holds_entangled_qubit:
            self.free_qubits += 1
            proc.holds_entangled_qubit = False
        self.log.append(Record(start, self.env.now, proc.name, "block"))
        proc.state = ProcState.IDLE
        proc.subroutine = None
        sub.done.succeed()

    def _run_network(self):
        net = self.network
        start = self.env.now
        bin_start = net.bin_start_ms
        bin_end = bin_start + self.cfg.time_bin_ms
        late = start > bin_start
        if (late and self.cfg.late_start == "skip") or start >= bin_end or self.free_qubits == 0:
            self.log.append(Record(start, start, net.name, "bin_skipped", bin_start))
        else:
            net.state = ProcState.RUNNING
            requester = net.requests[0]
            success_at = start + self.sample_entanglement_ms()
            end = min(success_at, bin_end)
            yield self.env.timeout(end - start)
            success = success_at < bin_end
            if success:
                net.requests.popleft()
                self.free_qubits -= 1
                requester.holds_entangled_qubit = True
                self._make_ready(requester)
            self.log.append(Record(start, end, net.name, "entangle", bin_start, success))

        net.state = ProcState.WAITING
        # A failed attempt ends exactly when the next bin starts, and the bin
        # clock may have fired first while we were still running.
        if net.latest_bin_ms > bin_start:
            net.on_bin_start(net.latest_bin_ms)
