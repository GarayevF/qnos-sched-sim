"""Hand-checked cases for the time-bin, EDF and hybrid policies."""

import pytest

from qsched.config import SimConfig
from qsched.metrics import network_starts, summarize
from qsched.model import Subroutine
from qsched.run import simulate
from test_baseline import intervals, make_node, submit_at


@pytest.mark.parametrize("scheduler", ["timebin_hold", "timebin_fit", "hybrid"])
def test_admission_removes_the_late_start(scheduler):
    # Same setup as the late-start test for the baseline. The local block
    # would end at 11.4 ms, so it has to wait for the bin at 10 ms.
    env, node = make_node(scheduler=scheduler)
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 9.0, Subroutine(2.4))
    env.run(until=30)

    assert network_starts(node.log)["late"] == 0
    assert intervals(node, "entangle") == [(10.0, 11.0)]
    assert intervals(node, "block", "local") == [(pytest.approx(11.66), 14.06)]


def test_admission_does_nothing_without_a_pending_request():
    env, node = make_node(scheduler="timebin_fit")
    local = node.add_process("local")
    submit_at(env, node, local, 9.0, Subroutine(2.4))
    env.run(until=30)

    assert intervals(node, "block") == [(9.0, 11.4)]


def test_block_that_ends_exactly_at_the_bin_start_is_admitted():
    env, node = make_node(scheduler="timebin_hold")
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 7.5, Subroutine(2.5))
    env.run(until=30)

    assert intervals(node, "block", "local") == [(7.5, 10.0)]
    assert network_starts(node.log)["late"] == 0


def test_guard_keeps_a_margin_before_the_bin():
    env, node = make_node(scheduler="timebin_hold", guard_ms=0.5)
    client = node.add_process("client")
    local = node.add_process("local")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, local, 7.5, Subroutine(2.5))
    env.run(until=30)

    [(local_start, _)] = intervals(node, "block", "local")
    assert local_start > 10.0


def blocked_long_and_short(scheduler):
    """A request is pending. A 2.4 ms block arrives at 8.0 and a 1 ms block at 8.5."""
    env, node = make_node(scheduler=scheduler)
    client = node.add_process("client")
    long, short = node.add_process("long"), node.add_process("short")
    submit_at(env, node, client, 2.0, Subroutine(0.66, entangle=True))
    submit_at(env, node, long, 8.0, Subroutine(2.4))
    submit_at(env, node, short, 8.5, Subroutine(1.0))
    env.run(until=30)
    return node


def test_hold_stays_idle_behind_a_block_that_does_not_fit():
    node = blocked_long_and_short("timebin_hold")

    assert intervals(node, "block", "long") == [(pytest.approx(11.66), 14.06)]
    assert intervals(node, "block", "short") == [(pytest.approx(14.06), 15.06)]


def test_fit_runs_a_later_block_that_fits():
    node = blocked_long_and_short("timebin_fit")

    assert intervals(node, "block", "short") == [(8.5, 9.5)]
    assert intervals(node, "block", "long") == [(pytest.approx(11.66), 14.06)]


def live_qubit_behind_a_local_block(scheduler):
    """The server's qubit is delivered at 11 ms. Its S2 arrives at 13.0, after
    local block b became ready (12.0), while local block a is still running."""
    env, node = make_node(scheduler=scheduler, qubits=2)
    server = node.add_process("server")
    a, b = node.add_process("a"), node.add_process("b")
    submit_at(env, node, server, 1.0, Subroutine(0.44, entangle=True, keep_qubit=True))
    submit_at(env, node, a, 11.5, Subroutine(2.4))
    submit_at(env, node, b, 12.0, Subroutine(2.4))
    submit_at(env, node, server, 13.0, Subroutine(0.53))
    env.run(until=30)
    return node


def test_baseline_runs_the_older_local_block_before_s2():
    node = live_qubit_behind_a_local_block("baseline")

    s1, s2 = (r for r in node.log if r.kind == "block" and r.process == "server")
    assert s1.live_ms is None
    assert (s2.start_ms, s2.live_ms) == (pytest.approx(16.3), pytest.approx(5.83))


@pytest.mark.parametrize("scheduler", ["edf", "hybrid"])
def test_edf_runs_s2_first(scheduler):
    node = live_qubit_behind_a_local_block(scheduler)

    s2 = [r for r in node.log if r.kind == "block" and r.process == "server"][1]
    assert (s2.start_ms, s2.live_ms) == (pytest.approx(13.9), pytest.approx(3.43))
    assert intervals(node, "block", "b") == [(pytest.approx(14.43), pytest.approx(16.83))]


def two_servers(scheduler):
    """Server one gets its qubit at 18 ms (deadline 26.95). Server two's request
    is pending when the bin at 20 ms starts, and its window would take 5 ms.
    S2 of server one arrives at 21 ms."""
    env, node = make_node(entanglement_ms=(8.0, 5.0), scheduler=scheduler, qubits=2)
    one, two = node.add_process("server1"), node.add_process("server2")
    submit_at(env, node, one, 1.0, Subroutine(0.44, entangle=True, keep_qubit=True))
    submit_at(env, node, two, 2.0, Subroutine(0.44, entangle=True, keep_qubit=True))
    submit_at(env, node, one, 21.0, Subroutine(0.53))
    env.run(until=40)
    return node


def test_network_process_first_makes_the_live_qubit_wait():
    node = two_servers("hybrid")

    assert intervals(node, "entangle") == [(10.0, 18.0), (20.0, 25.0)]
    s2 = [r for r in node.log if r.kind == "block" and r.process == "server1"][1]
    assert s2.live_ms == pytest.approx(7.53)


def test_protect_holds_the_network_process_until_s2_is_done():
    node = two_servers("hybrid_protect")

    s2 = [r for r in node.log if r.kind == "block" and r.process == "server1"][1]
    assert s2.live_ms == pytest.approx(3.53)
    assert intervals(node, "entangle") == [(10.0, 18.0), (pytest.approx(21.53), pytest.approx(26.53))]


def test_scenario_b_runs_every_iteration():
    cfg = SimConfig(seed=4, qubits=3, scheduler="hybrid")
    log = simulate(cfg, n_local=2, n_client=0, n_server=2)

    summary = summarize(log, cfg.live_budget_ms)
    released = [r for r in log if r.live_ms is not None]
    assert len(released) == 2 * cfg.server_iterations
    assert 0 <= summary["miss_rate"] <= 1
    assert summary["live_mean_ms"] > cfg.server_s1_ms + cfg.server_s2_ms
