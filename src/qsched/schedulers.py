from qsched.model import Node, ProcState


class BaselineScheduler:
    """P0, the scheduler in the paper: network process first, then user
    processes first-come-first-served. It is only asked when the processor
    is free, so a running block is never preempted."""

    def pick(self, node: Node):
        if node.network.state is ProcState.READY:
            return node.network
        for proc in sorted(node.ready_processes(), key=lambda p: p.ready_since):
            if node.can_run(proc):
                return proc
        return None


SCHEDULERS = {"baseline": BaselineScheduler}
