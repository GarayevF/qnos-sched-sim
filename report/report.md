---
title: "Coherence- and Time-Bin-Aware Process Scheduling for Quantum Network Operating Systems"
author: "Farid Garayev"
date: "Operating Systems Principles, Southern New Hampshire University, December 2026"
geometry: margin=1in
fontsize: 11pt
---

# 1. Introduction and problem statement

QNodeOS is the first operating system shown to run applications on quantum network nodes [1]. Its scheduler is deliberately simple: priority-based, non-preemptive, first-come-first-served among user processes. It knows nothing about the two timing constraints that set a quantum network node apart from a classical machine. A qubit loses its state within milliseconds, and entanglement with another node can only be attempted in time slots agreed in advance. The authors report idle time and delayed entanglement that follow from this, and list real-time scheduling for such nodes as future work.

This project asks: can deadline-aware scheduling on a quantum network node keep or raise device utilization while reducing coherence-deadline misses and delayed entanglement? I built a discrete-event simulator of one QNodeOS node, checked its baseline scheduler against the paper's measurements, and compared three policies with it: time-bin-aware admission, earliest deadline first (EDF) on qubit coherence deadlines, and a hybrid of the two. The hypotheses were that admission reduces late entanglement at a small cost in utilization (H1), that EDF reduces deadline misses (H2), and that the hybrid does both while keeping the utilization gained from multitasking (H3).

The abstract for this project named a two-node network. With the professor's agreement the scope is one node simulated in detail, with the remote node assumed ready whenever a time slot starts. The paper's own protocol supports this simplification: a request from one node is enough for the network stack to serve it in the next matching slot.

# 2. Background

A QNodeOS node has three parts. The CNPU is an ordinary PC that runs the classical part of each program in a Python thread and prepares blocks of quantum instructions. The QNPU is a small single-core real-time system that holds the processes and the scheduler. The QDevice is the quantum hardware, one qubit per node in the experiments. A program alternates between classical blocks on the CNPU and quantum blocks on the QNPU.

Each program has a user process on the QNPU. It is ready when a quantum block is pending, waiting after it has asked for entanglement, and idle otherwise. A kernel process, the network process, becomes ready at the start of every network time bin (10 ms long in the paper) and then drives entanglement attempts. It has the highest priority, but the scheduler does not preempt: a block that is running when a bin starts is allowed to finish. The authors chose this on purpose, since pausing a block would leave a quantum state decohering in memory.

The paper reports three sources of idle time under multitasking. Both nodes wait for the next bin. A process waits for the CNPU to send its next block. And the scheduler may fill the gap before a bin with a local block of about 2.4 ms that ends after the bin has started, so that entanglement begins late. In a second experiment, delegated computation, the server keeps a qubit alive while the CNPU prepares the next block. Runs where the qubit lived longer than 8.95 ms were discarded, about 2% of them.

These are the constraints that real-time scheduling was developed for. EDF is optimal for preemptive scheduling of independent tasks on one processor [2], and the trade-offs of non-preemptive and overloaded systems are well studied [3]. Work on quantum operating systems so far has mostly dealt with scheduling circuits on quantum computers [5], not with network nodes. NetQASM [4] defines the instruction blocks that QNodeOS executes.

# 3. Simulator design and assumptions

The simulator is written in Python with SimPy and uses continuous time in milliseconds. It models the QNPU processor, a count of free qubits, the network process with a fixed schedule of 10 ms bins, and the CNPU as a source of delays. A scheduler is a class with one method that picks the next process or decides to stay idle, so policies can be swapped by a configuration value. Each run is determined by a seed and a configuration, writes an event log, and all metrics are computed from that log.

Three program types are modelled on the paper's test applications. A *local* program issues 2.4 ms single-qubit blocks. A *client* program issues a block that requests entanglement and, once the qubit is delivered, runs for 0.66 ms. A *server* program requests entanglement in a first block and leaves the qubit alive; the CNPU then waits 0.88 ms for the client's message and prepares a second block, which measures the qubit. The qubit's live time runs from delivery to the end of the second block. All durations are read from the paper's text or figures.

Two scenarios are used. Scenario A is the paper's client node: N local and N client programs on one qubit. Scenario B is a server-like node with N server and N local programs and N + 1 qubits. In the paper every node has one qubit, so two programs never hold live quantum states on the same node, and scheduling cannot make one qubit wait behind another program. Coherence-aware scheduling only matters with several qubits. Scenario B is therefore a what-if extension beyond the paper's hardware.

The paper leaves several things open, and each became a named assumption with a configuration parameter. The ones that matter most are these.

- *Entanglement* takes an exponentially distributed time (mean 5 ms, a placeholder) and occupies the processor exclusively. If it has not succeeded when the bin ends, it is retried in the next bin. One request is served per bin.
- *The CNPU* runs all program threads in one Python process, so classical work is modelled as a single shared worker, with lognormal work times (30% variation, as measured) and a 2% chance of a 10 ms spike.
- *Idle restart.* A program that starts a new iteration while the CNPU is otherwise idle first waits a random time. This rule is not in the paper. It was added because nothing simpler reproduces the paper's observation that waits for the next block shrink from up to 150 ms to up to 8 ms as more programs run.

Two numbers were fitted: the mean time to prepare a block (4.0 ms) and the mean idle restart delay (15 ms).

# 4. Baseline validation

The validation target is the paper's scaling experiment (Fig. 5d): N LGT and N delegated-computation client programs on the client node, N = 1 to 5, with and without multitasking. Utilization is defined as in the paper, the share of time the QDevice executes instructions, with entanglement windows removed from the total. "Multitasking disabled" is taken to mean that programs run one after another.

![Device utilization of the baseline scheduler, simulator against the values read off Fig. 5d of the paper. Error bars are 95% confidence intervals over 30 seeds.](../results/fig_validation.png){width=62%}

Figure 1 shows the result. The two fitted parameters were chosen on a coarse grid to minimize the error against the ten bars; the root-mean-square error is 0.015. Without multitasking utilization is flat at 0.074 (paper: 0.071 to 0.086). With multitasking it rises from 0.155 to 0.509 at six programs and levels off (paper: 0.14, 0.51, then 0.53). The simulator ends slightly higher, at 0.56.

The late-start case is present. Between 12% (two programs) and 39% (ten programs) of the network process's starts are late, by 1.2 ms on average. Figure 2 shows one instance.

![Event trace of the baseline, one local and one client program. The client's request is pending from 54.7 ms. A local block starts at 58.2 ms and runs past the bin start at 60 ms, so the network process starts 0.6 ms late (red triangle).](../results/gantt_baseline.png){width=88%}

The paper gives two more statistics that were not used in the fit. The share of entanglement waits during which another process runs is 56%, 81% and 99% for N = 1, 2 and above; the simulator gives 32%, 61% and 77 to 88%. The mean number of local blocks between two client blocks is 0.83 at N = 1 and 1.65 at N = 5 in the paper, and 1.50 and 1.67 in the simulator. So the simulator matches the utilization curve and the trends, but not the detailed order of blocks at low load. I did not add a third fitted parameter to repair this.

# 5. Scheduling policies

All policies keep the paper's rule that a running block is never interrupted.

- **P0 baseline.** The network process runs first if it is ready. User processes follow in the order they became ready.
- **P1 time-bin-aware admission.** While an entanglement request is pending, a block may start only if it will finish before the next bin starts. The scheduler is assumed to know block durations. P1a ("hold") stays idle if the next block in line does not fit. P1b ("fit") runs a later block that does fit. A block that works on a live qubit is always admitted, since holding it back would only age the qubit.
- **P2 EDF.** Each qubit that is being kept alive has a deadline: its delivery time plus the live budget of 8.95 ms. Ready processes that hold a live qubit run in deadline order, ahead of all others, which stay first-come-first-served.
- **P3 hybrid.** P2's order with P1b's admission.
- **P3 + protect.** A variant that gives up the rule "network process always first". The network process is held back while some live qubit's deadline falls before the end of the current bin, because an entanglement window can last that long. When that qubit's block has run, the network process starts late and uses what is left of the bin.

# 6. Evaluation

Every configuration was run with 30 seeds. The policies see the same random work times in each seed. Numbers below are means; confidence intervals are in the figures.

**Time-bin awareness (Scenario A).** Figure 3 compares P0 with P1. Admission removes late starts almost completely: from 12–39% down to at most 1.8%. What remains comes from client blocks holding a qubit, which are exempt. Utilization does not fall. At two and four programs the difference is within the confidence intervals, and from six programs on P1 is two to four points higher (0.601 against 0.561 at ten programs), because entanglement windows that start on time fail less often. The cost appears elsewhere: the 95th-percentile waiting time of local blocks rises by 33% to 72%. P1a and P1b give identical results, because every block that admission can stop in this scenario has the same length, so there is never a shorter one to run instead.

![Scenario A, baseline against time-bin-aware admission. Hold and fit coincide.](../results/fig_timebin.png){width=100%}

**Coherence awareness (Scenario B).** Figure 4 shows the deadline miss rate and the mean live time. With the calibrated CNPU (top row) the miss rate of the baseline is already 56% at four programs and 78% at ten. The mean live time grows from 6 ms to 29 ms. The cause is not the QNPU scheduler: the server's second block has to queue for the single CNPU worker behind the other programs' classical work. EDF and the hybrid still help at light load (56% to 44% and 39% at four programs), but from six programs on no policy gets below 60%. Under this overload EDF is worse than the baseline at eight and ten programs, although it shortens the mean live time. It serves the earliest deadline first, and that is a qubit which has already missed. This is the known weakness of EDF under overload [3].

![Scenario B. Top: one CNPU worker, as calibrated. Bottom: two CNPU workers.](../results/fig_coherence.png){width=100%}

To separate the scheduler's effect from the CNPU's, the same experiment was repeated with two CNPU workers (bottom row). This was not in the original plan. Here the QNPU is the contended resource, and the policies differ widely. At six programs the miss rate is 50% for the baseline, 19% for EDF, 10% for the hybrid and 5% with protection. Utilization rises as well, from 0.52 to 0.60 for the hybrid. Time-bin admission alone does not help coherence and with two workers makes it worse (57% to 75% at ten programs). The protect variant pays for its low miss rate with late network starts (35% of starts at ten programs, against 10% for the plain hybrid) and more failed entanglement windows. Local blocks wait longer under every new policy: with two workers and ten programs, 20.8 ms on average under the hybrid against 9.5 ms under the baseline.

Table 1 gives the two remaining sweeps at six programs with the calibrated CNPU. Coherence time decides how much a scheduler can do. Jitter in CNPU work times has almost no effect, because queueing for the CNPU dominates, not the variation of a single work item.

| Miss rate | T_coh 5 ms | 13 ms | 30 ms | jitter 10% | 30% | 60% |
|---|---|---|---|---|---|---|
| P0 baseline | 100% | 71% | 37% | 71% | 71% | 71% |
| P1b time-bin | 100% | 73% | 39% | 74% | 73% | 74% |
| P2 EDF | 100% | 70% | 23% | 71% | 70% | 68% |
| P3 hybrid | 100% | 69% | 18% | 71% | 69% | 67% |
| P3 + protect | 100% | 64% | 11% | 65% | 64% | 61% |

Table: Deadline miss rate at six programs, one CNPU worker. The live budget is scaled in proportion to T_coh.

# 7. Discussion and limitations

H1 holds for late starts, and the expected cost in utilization did not appear. The cost is waiting time for local work. H2 holds at light load and whenever the CNPU is not the bottleneck; it fails under overload. H3 holds with two CNPU workers. With the calibrated CNPU the hybrid still removes late starts and keeps utilization, but it reduces deadline misses only up to four programs.

The result I did not expect is that the classical side decides whether quantum-side scheduling matters. In the paper more than half of the server qubit's live time was already CNPU processing with a single program. With several programs sharing one Python process, that share grows until no ordering of blocks on the QNPU can save the qubit. A coherence-aware scheduler on the QNPU needs a CNPU that gives priority to work a live qubit is waiting for, or enough CNPU capacity.

The limitations are these.

- This is a simulation. Nothing was run on QNodeOS or on hardware.
- The CNPU model is inferred from ten bars of one figure and two sentences of the paper. The idle restart rule in particular is a guess at a mechanism the paper does not describe. Two parameters are fitted, and the entanglement time, the spike length and the qubit count of Scenario B are assumed.
- The baseline matches the paper's utilization but not the detailed block order at low load.
- Scenario B goes beyond the paper's single-qubit nodes.
- The remote node is assumed always ready.

# 8. Future work

The first step would be to replace the inferred CNPU model with one fitted to the paper's public dataset or its supplementary information. The second is scheduling on the CNPU side: giving priority to the preparation of a block whose qubit is alive. On the QNPU, EDF's behaviour under overload could be improved by putting qubits that have already missed their deadline last. Beyond that lie the two-node network of the original abstract, where the remote node's scheduler matters too, and network schedules that change over time.

# References

[1] C. Delle Donne et al., "An operating system for executing applications on quantum network nodes," *Nature* 639, 321–328 (2025). doi:10.1038/s41586-025-08704-w

[2] C. L. Liu and J. W. Layland, "Scheduling algorithms for multiprogramming in a hard-real-time environment," *Journal of the ACM* 20(1), 46–61 (1973).

[3] K. Ramamritham and J. A. Stankovic, "Scheduling algorithms and operating systems support for real-time systems," *Proceedings of the IEEE* 82(1), 55–67 (1994).

[4] A. Dahlberg et al., "NetQASM: a low-level instruction set architecture for hybrid quantum–classical programs in a quantum internet," *Quantum Science and Technology* 7, 035023 (2022).

[5] E. Giortamis, F. Romão, N. Tornow, and P. Bhatotia, "QOS: a quantum operating system," in *Proc. USENIX Symposium on Operating Systems Design and Implementation (OSDI)*, 2025.

Code, data and figures: https://github.com/GarayevF/qnos-sched-sim
