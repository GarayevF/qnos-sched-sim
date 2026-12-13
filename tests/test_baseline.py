"""Hand-checked cases for the baseline scheduler. Entanglement times are fixed
per test so every timestamp can be worked out on paper."""

import pytest
import simpy

from qsched.config import SimConfig
from qsched.metrics import network_starts, utilization
from qsched.model import Node, Subroutine
from qsched.run import simulate
from qsched.schedulers import SCHEDULERS


def make_node(entanglement_ms=(1.0,), **cfg):
    env = simpy.Environment()
    times = iter(entanglement_ms)
    config = SimConfig(**cfg)
    node = Node(env, config, SCHEDULERS[config.scheduler](), lambda: next(times))
    return env, node


def submit_at(env, node, proc, t, sub):
    def arrive():
        yield env.timeout(t)
        node.submit(proc, sub)

    env.process(arrive())


def intervals(node, kind, process=None):
    return [
        (r.start_ms, pytest.approx(r.end_ms))
        for r in node.log
        if r.kind == kind and process in (None, r.process)
    ]


def test_request_made_mid_bin_is_served_at_next_bin_start():
    env, node = make_node()
    client = node.add_process("client")
    submit_at(env, node, client, 3.0, Subroutine(0.66, entangle=True))
    env.run(until=30)

    assert intervals(node, "request") == [(3.0, 3.0)]
    assert intervals(node, "entangle") == [(10.0, 11.0)]
    assert intervals(node, "block") == [(11.0, 11.66)]


def test_local_block_is_not_preempted_by_bin_start():
    env, node = make_node()
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 5.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 8.0, Subroutine(2.4))
    env.run(until=30)

    assert intervals(node, "block", "local") == [(8.0, 10.4)]
    [(entangle_start, _)] = intervals(node, "entangle")
    assert entangle_start == pytest.approx(10.4)


def test_equal_priority_processes_run_in_fcfs_order():
    env, node = make_node()
    a, b, c = (node.add_process(name) for name in "abc")
    submit_at(env, node, a, 0.0, Subroutine(2.4))
    submit_at(env, node, c, 0.5, Subroutine(2.4))
    submit_at(env, node, b, 1.0, Subroutine(2.4))
    env.run(until=9)

    assert [r.process for r in node.log if r.kind == "block"] == ["a", "c", "b"]


def test_late_start_case_from_the_paper():
    # The client is waiting for entanglement and the next bin starts at 10 ms.
    # A local block starting at 9 ms runs past the bin start and delays the
    # network process by 1.4 ms.
    env, node = make_node()
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 9.0, Subroutine(2.4))
    env.run(until=30)

    starts = network_starts(node.log)
    assert starts["late"] == 1
    assert starts["mean_late_ms"] == pytest.approx(1.4)


def test_late_start_skip_gives_up_the_bin():
    env, node = make_node(late_start="skip")
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 9.0, Subroutine(2.4))
    env.run(until=30)

    assert intervals(node, "bin_skipped") == [(pytest.approx(11.4), 11.4)]
    assert intervals(node, "entangle") == [(20.0, 21.0)]


def test_failed_attempt_is_retried_in_the_next_bin():
    env, node = make_node(entanglement_ms=(15.0, 1.0))
    client = node.add_process("client")
    submit_at(env, node, client, 3.0, Subroutine(0.66, entangle=True))
    env.run(until=40)

    assert intervals(node, "entangle") == [(10.0, 20.0), (20.0, 21.0)]
    assert [r.success for r in node.log if r.kind == "entangle"] == [False, True]


def test_block_without_free_qubit_is_skipped():
    # With one qubit, the delivered entangled qubit blocks the local process,
    # even though the local process became ready first (A8).
    env, node = make_node()
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 1.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 10.5, Subroutine(2.4))
    env.run(until=30)

    assert [r.process for r in node.log if r.kind == "block"] == ["client", "local"]
    assert intervals(node, "block", "local") == [(pytest.approx(11.66), 14.06)]


def test_utilization_leaves_out_entanglement_windows():
    env, node = make_node()
    client = node.add_process("client")
    submit_at(env, node, client, 1.0, Subroutine(0.66, entangle=True))
    env.run(until=30)

    # Busy 0.66 ms; total 11.66 ms minus 1 ms of attempts.
    assert utilization(node.log) == pytest.approx(0.66 / 10.66)


def test_scenario_a_runs_every_iteration():
    cfg = SimConfig(seed=7)
    log = simulate(cfg, n_local=1, n_client=1)

    blocks = [r for r in log if r.kind == "block"]
    assert sum(r.process == "local0" for r in blocks) == cfg.local_iterations
    assert sum(r.process == "client0" for r in blocks) == cfg.client_iterations
    assert 0 < utilization(log) < 1


def test_same_seed_gives_same_log():
    assert simulate(SimConfig(seed=3)) == simulate(SimConfig(seed=3))


def test_without_multitasking_programs_do_not_interleave():
    log = simulate(SimConfig(seed=5), n_local=1, n_client=1, multitasking=False)

    blocks = [r for r in log if r.kind == "block"]
    last_local = max(r.end_ms for r in blocks if r.process == "local0")
    first_client = min(r.start_ms for r in blocks if r.process == "client0")
    assert last_local < first_client
