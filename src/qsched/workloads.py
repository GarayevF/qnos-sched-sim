"""Programs, written from the CNPU's point of view, and the scenarios built from them."""

import numpy as np
import simpy

from qsched.cnpu import Cnpu
from qsched.config import SimConfig
from qsched.model import Node, Subroutine, UserProcess


def local_program(node: Node, cnpu: Cnpu, proc: UserProcess, rng: np.random.Generator, cfg: SimConfig):
    """LGT-like: one-qubit blocks, no networking."""
    for _ in range(cfg.local_iterations):
        yield from cnpu.work(rng, cfg.prepare_ms)
        yield from cnpu.send(node, proc, Subroutine(cfg.local_block_ms))


def client_program(node: Node, cnpu: Cnpu, proc: UserProcess, rng: np.random.Generator, cfg: SimConfig):
    """DQC-client-like: each iteration is one block that starts by requesting entanglement."""
    for _ in range(cfg.client_iterations):
        yield from cnpu.work(rng, cfg.prepare_ms)
        yield from cnpu.send(node, proc, Subroutine(cfg.client_block_ms, entangle=True))
        yield from cnpu.work(rng, cfg.client_compute_ms)  # compute and send delta


def scenario_a(
    env: simpy.Environment,
    node: Node,
    cnpu: Cnpu,
    cfg: SimConfig,
    local_seeds: list[np.random.SeedSequence],
    client_seeds: list[np.random.SeedSequence],
) -> list[simpy.Process]:
    """Client-like node: local and client programs, all started at t = 0."""
    programs = []
    for i, seed in enumerate(local_seeds):
        proc = node.add_process(f"local{i}")
        programs.append(env.process(local_program(node, cnpu, proc, np.random.default_rng(seed), cfg)))
    for i, seed in enumerate(client_seeds):
        proc = node.add_process(f"client{i}")
        programs.append(env.process(client_program(node, cnpu, proc, np.random.default_rng(seed), cfg)))
    return programs
