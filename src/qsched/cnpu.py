import math

import numpy as np
import simpy

from qsched.config import SimConfig
from qsched.model import Node, Subroutine, UserProcess


class Cnpu:
    """CNPU delay model (A5). Latencies to and from the QNPU run in parallel for
    all programs; classical work needs one of the shared workers."""

    def __init__(self, env: simpy.Environment, cfg: SimConfig):
        self.env = env
        self.cfg = cfg
        self.workers = simpy.Resource(env, capacity=cfg.cnpu_workers)

    def work(self, rng: np.random.Generator, mean_ms: float):
        with self.workers.request() as turn:
            yield turn
            yield self.env.timeout(self._work_time(rng, mean_ms))

    def send(self, node: Node, proc: UserProcess, sub: Subroutine):
        """Send a subroutine to the QNPU and wait until its result is back."""
        yield self.env.timeout(self.cfg.cnpu_to_qnpu_ms)
        yield node.submit(proc, sub)
        yield self.env.timeout(self.cfg.qnpu_to_cnpu_ms)

    def _work_time(self, rng: np.random.Generator, mean_ms: float) -> float:
        t = lognormal(rng, mean_ms, self.cfg.cnpu_cv)
        if rng.random() < self.cfg.spike_prob:
            t += self.cfg.spike_ms
        return t


def lognormal(rng: np.random.Generator, mean: float, cv: float) -> float:
    """Lognormal sample with the given mean and coefficient of variation."""
    if mean <= 0 or cv == 0:
        return mean
    sigma = math.sqrt(math.log(1 + cv * cv))
    mu = math.log(mean) - sigma * sigma / 2
    return float(rng.lognormal(mu, sigma))
