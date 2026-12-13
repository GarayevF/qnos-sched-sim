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
    and `duration_ms` is the local part that runs after the qubit is delivered.
    With `keep_qubit`, that qubit stays alive after the block for a later one."""

    duration_ms: float
    entangle: bool = False
    keep_qubit: bool = False
    requested: bool = False
    done: simpy.Event | None = None

    @property
    def is_request(self) -> bool:
        """True while the block's first dispatch, which only issues the request, is still due."""
        return self.entangle and not self.requested


class UserProcess:
    def __init__(self, name: str):
        self.name = name
        self.state = ProcState.IDLE
        self.subroutine: Subroutine | None = None
        self.ready_since = 0.0
        self.qubit_since: float | None = None  # delivery time of the entangled qubit it holds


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
    ready_ms: float | None = None  # blocks: when the process became ready
    live_ms: float | None = None  # blocks that release an entangled qubit: how long it lived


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
        return not self._needs_free_qubit(proc) or self.free_qubits > 0

    def deadline(self, proc: UserProcess) -> float | None:
        """When the qubit held by `proc` runs out of its live budget (A9)."""
        if proc.qubit_since is None:
            return None
        return proc.qubit_since + self.cfg.live_budget_ms

    @property
    def next_bin_ms(self) -> float:
        return self.network.latest_bin_ms + self.cfg.time_bin_ms

    def _needs_free_qubit(self, proc: UserProcess) -> bool:
        # An entangling block gets its qubit from the network process, and a
        # process that holds one works on that.
        return proc.qubit_since is None and not proc.subroutine.entangle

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
        if sub.is_request:
            sub.requested = True
            proc.state = ProcState.WAITING
            self.network.requests.append(proc)
            self.log.append(Record(start, start, proc.name, "request"))
            return

        proc.state = ProcState.RUNNING
        borrows_qubit = self._needs_free_qubit(proc)
        if borrows_qubit:
            self.free_qubits -= 1
        yield self.env.timeout(sub.duration_ms)
        live_ms = None
        if borrows_qubit:
            self.free_qubits += 1
        elif not sub.keep_qubit:
            live_ms = self.env.now - proc.qubit_since
            proc.qubit_since = None
            self.free_qubits += 1
        self.log.append(
            Record(start, self.env.now, proc.name, "block", ready_ms=proc.ready_since, live_ms=live_ms)
        )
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
                requester.qubit_since = self.env.now
                self._make_ready(requester)
            self.log.append(Record(start, end, net.name, "entangle", bin_start, success))

        net.state = ProcState.WAITING
        # A failed attempt ends exactly when the next bin starts, and the bin
        # clock may have fired first while we were still running.
        if net.latest_bin_ms > bin_start:
            net.on_bin_start(net.latest_bin_ms)
