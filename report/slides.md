---
title: "Coherence- and Time-Bin-Aware Process Scheduling for Quantum Network Operating Systems"
author: "Farid Garayev"
date: "Operating Systems Principles, SNHU, December 2026"
---

# The system: a QNodeOS node

- CNPU: a PC running the classical part of each program (Python threads)
- QNPU: single-core real-time system with the processes and the scheduler
- QDevice: the quantum hardware, one qubit per node in the paper
- Entanglement with another node is only possible in fixed 10 ms time bins
- A qubit keeps its state for a few milliseconds (T_coh = 13 ms)

Source: Delle Donne et al., *Nature* 639 (2025)

# The baseline scheduler and its problem

- Non-preemptive, network process first, user processes first-come-first-served
- It ignores when the next time bin starts
- It ignores which qubits are alive and for how long
- Result in the paper: idle time, entanglement that starts late, runs discarded because a qubit waited too long

# Question and hypotheses

Can deadline-aware scheduling keep or raise utilization while reducing coherence-deadline misses and delayed entanglement?

- H1: time-bin-aware admission reduces late entanglement, at a small cost in utilization
- H2: EDF on qubit deadlines reduces deadline misses
- H3: a hybrid does both and keeps the utilization gain of multitasking

# Method

- Discrete-event simulator of one node (Python, SimPy); remote node assumed ready
- Durations taken from the paper; everything else is a named assumption
- Scenario A: client-like node, one qubit (the paper's experiment)
- Scenario B: server-like node, several qubits (beyond the paper's hardware)
- 30 seeds per configuration, 95% confidence intervals
- 25 unit tests on hand-checked cases

# Validation against the paper

![](../results/fig_validation.png)

# The late-start case in the trace

![](../results/gantt_baseline.png)

A local block starts 1.8 ms before the bin and delays the network process.

# The policies

- P0 baseline
- P1 time-bin-aware admission: do not start a block that would run into a bin with a pending request
- P2 EDF: blocks on live qubits first, earliest deadline first
- P3 hybrid: P2 order with P1 admission
- P3 + protect: the network process waits while a live qubit could expire during its window

All of them stay non-preemptive.

# Result 1: time-bin awareness

![](../results/fig_timebin.png)

# Result 1 in words

- Late starts of the network process: 12–39% down to under 2%
- Utilization does not drop; from 6 programs on it is 2–4 points higher
- Local blocks pay: 95th-percentile wait up by 33–72%
- "Hold" and "fit" are identical here, because all blockable blocks have the same length

# Result 2: coherence deadlines

![](../results/fig_coherence.png)

# Result 2 in words

- With the CNPU as slow as in the paper, the qubit waits for the CNPU, not for the QNPU
- No scheduler gets the miss rate under 60% from 6 programs on
- EDF is worse than the baseline under overload
- With a second CNPU worker at 6 programs: baseline 50%, EDF 19%, hybrid 10%, hybrid + protect 5%
- Protection costs late network starts; all new policies make local blocks wait longer

# Hypotheses

- H1: holds for late starts; the cost is local waiting time, not utilization
- H2: holds at light load or with enough CNPU capacity; fails under overload
- H3: holds with two CNPU workers; with one, only up to 4 programs

Main lesson: the classical side decides whether scheduling on the quantum side matters.

# Limitations

- A simulation; not run on QNodeOS or hardware
- The CNPU model is inferred from one figure of the paper; two parameters are fitted
- The baseline matches utilization, not the detailed block order at low load
- Scenario B goes beyond single-qubit nodes
- The remote node is abstracted

# Future work

- Fit the CNPU model to the paper's public dataset
- Coherence-aware scheduling on the CNPU side
- EDF variant that puts already-missed qubits last
- Two nodes, with both schedulers simulated

# Backup: one run, baseline and hybrid

![](../results/demo_run.png)
