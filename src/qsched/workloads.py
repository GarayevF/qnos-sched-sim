"""Programs, written from the CNPU's point of view, and the scenarios built from them."""

import numpy as np
import simpy

from qsched.cnpu import Cnpu
from qsched.config import SimConfig
from qsched.model import Node, Subroutine, UserProcess


def local_program(node: Node, cnpu: Cnpu, proc: UserProcess, rng: np.random.Generator, cfg: SimConfig):
    """LGT-like: one-qubit blocks, no networking."""
    for _ in range(cfg.local_iterations):
        yield from cnpu.work(rng, cfg.prepare_ms, new_iteration=True)
        yield from cnpu.send(node, proc, Subroutine(cfg.local_block_ms))


def client_program(node: Node, cnpu: Cnpu, proc: UserProcess, rng: np.random.Generator, cfg: SimConfig):
    """DQC-client-like: each iteration is one block that starts by requesting entanglement."""
    for _ in range(cfg.client_iterations):
        yield from cnpu.work(rng, cfg.prepare_ms, new_iteration=True)
        yield from cnpu.send(node, proc, Subroutine(cfg.client_block_ms, entangle=True))
        yield from cnpu.work(rng, cfg.client_compute_ms)  # compute and send delta


def server_program(node: Node, cnpu: Cnpu, proc: UserProcess, rng: np.random.Generator, cfg: SimConfig):
    """DQC-server-like: S1 creates the entangled qubit and leaves it alive, the
    CNPU waits for the client's message and prepares S2, S2 measures the qubit."""
    for _ in range(cfg.server_iterations):
        yield from cnpu.work(rng, cfg.prepare_ms, new_iteration=True)
        yield from cnpu.send(node, proc, Subroutine(cfg.server_s1_ms, entangle=True, keep_qubit=True))
        yield node.env.timeout(cfg.await_delta_ms)
        yield from cnpu.work(rng, cfg.server_prepare_ms)
        yield from cnpu.send(node, proc, Subroutine(cfg.server_s2_ms))


PROGRAMS = {"local": local_program, "client": client_program, "server": server_program}


def one_after_another(programs):
    for program in programs:
        yield from program


def start_programs(
    env: simpy.Environment,
    node: Node,
    cnpu: Cnpu,
    cfg: SimConfig,
    counts: dict[str, int],
    seed: np.random.SeedSequence,
    multitasking: bool = True,
) -> list[simpy.Process]:
    """Create the programs of a scenario, all started at t = 0. `counts` maps a
    program kind to how many of it run: Scenario A is local + client, Scenario B
    is local + server. Without multitasking they run one after another (A6)."""
    programs = []
    # One stream per kind, always in the same order, so a program's delays do
    # not depend on which other kinds are present.
    for kind, kind_seed in zip(PROGRAMS, seed.spawn(len(PROGRAMS))):
        for i, program_seed in enumerate(kind_seed.spawn(counts.get(kind, 0))):
            proc = node.add_process(f"{kind}{i}")
            programs.append(PROGRAMS[kind](node, cnpu, proc, np.random.default_rng(program_seed), cfg))
    if multitasking:
        return [env.process(program) for program in programs]
    return [env.process(one_after_another(programs))]
