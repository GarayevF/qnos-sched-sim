"""Scheduling policies. A policy is asked only when the processor is free, so
none of them preempts a running block. `pick` returns the process to run next,
or None to leave the processor idle until something changes."""

from qsched.model import Node, ProcState, UserProcess


def fcfs(node: Node) -> list[UserProcess]:
    return sorted(node.ready_processes(), key=lambda p: p.ready_since)


def earliest_deadline_first(node: Node) -> list[UserProcess]:
    """Processes holding a live qubit first, by deadline; the rest FCFS behind them."""
    ready = fcfs(node)
    holders = [p for p in ready if p.qubit_since is not None]
    others = [p for p in ready if p.qubit_since is None]
    return sorted(holders, key=node.deadline) + others


def fits_before_bin(node: Node, proc: UserProcess) -> bool:
    """Time-bin admission: with a request pending, a block may start only if it
    ends before the next bin does. A block on a live qubit is always let through,
    because holding it back would only age the qubit."""
    sub = proc.subroutine
    if not node.network.requests or sub.is_request or proc.qubit_since is not None:
        return True
    return node.env.now + sub.duration_ms <= node.next_bin_ms - node.cfg.guard_ms


class BaselineScheduler:
    """P0, the scheduler in the paper: network process first, then user
    processes first-come-first-served."""

    order = staticmethod(fcfs)

    def pick(self, node: Node):
        if node.network.state is ProcState.READY:
            return node.network
        for proc in self.order(node):
            if node.can_run(proc):
                return proc
        return None


class TimeBinHoldScheduler(BaselineScheduler):
    """P1a: if the next block in line would run into the bin, stay idle."""

    def pick(self, node: Node):
        if node.network.state is ProcState.READY:
            return node.network
        for proc in self.order(node):
            if node.can_run(proc):
                return proc if fits_before_bin(node, proc) else None
        return None


class TimeBinFitScheduler(BaselineScheduler):
    """P1b: like P1a, but a later block that does fit may run instead."""

    def pick(self, node: Node):
        if node.network.state is ProcState.READY:
            return node.network
        for proc in self.order(node):
            if node.can_run(proc) and fits_before_bin(node, proc):
                return proc
        return None


class EdfScheduler(BaselineScheduler):
    """P2: network process first, then earliest qubit deadline first."""

    order = staticmethod(earliest_deadline_first)


class HybridScheduler(TimeBinFitScheduler):
    """P3: EDF order with time-bin admission."""

    order = staticmethod(earliest_deadline_first)


class HybridProtectScheduler(HybridScheduler):
    """P3 with the network process held back while a live qubit could expire
    during its entanglement window. This gives up "network process first"."""

    def pick(self, node: Node):
        net = node.network
        if net.state is ProcState.READY and not self._qubit_at_risk(node):
            return net
        for proc in self.order(node):
            if node.can_run(proc) and fits_before_bin(node, proc):
                return proc
        return None

    def _qubit_at_risk(self, node: Node) -> bool:
        # A window can last until the end of its bin. A qubit that is already
        # past its deadline is lost either way and is not worth waiting for.
        bin_end = node.network.bin_start_ms + node.cfg.time_bin_ms
        deadlines = [node.deadline(p) for p in node.processes if p.qubit_since is not None]
        return any(node.env.now < d < bin_end for d in deadlines)


SCHEDULERS = {
    "baseline": BaselineScheduler,
    "timebin_hold": TimeBinHoldScheduler,
    "timebin_fit": TimeBinFitScheduler,
    "edf": EdfScheduler,
    "hybrid": HybridScheduler,
    "hybrid_protect": HybridProtectScheduler,
}
