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

## 1.1 Questions and contributions

The project explores three questions.

1. Can admission that looks at the time bin remove late entanglement, and what does it cost?
2. Can EDF on the deadlines of the qubits reduce coherence-deadline misses?
3. Under which conditions does scheduling on the quantum side matter at all?

It adds four things to the paper it builds on.

- A discrete-event simulator of one QNodeOS node, published as open source with 25 unit tests (Section 3).
- A baseline scheduler that reproduces the paper's utilization measurements with a root-mean-square error of 0.015 (Section 4).
- Four scheduling policies on top of the paper's scheduler: time-bin-aware admission, EDF, a hybrid of the two, and a variant that protects live qubits (Section 5).
- The finding that the classical side of the node limits what a coherence-aware scheduler can do (Sections 6 and 7).

QNodeOS, its baseline scheduler and all hardware measurements are the work of the paper's authors [1]. Nothing in this project was run on their system.

# 2. Background

A QNodeOS node has three parts. The CNPU is an ordinary PC that runs the classical part of each program in a Python thread and prepares blocks of quantum instructions. The QNPU is a small single-core real-time system that holds the processes and the scheduler. The QDevice is the quantum hardware, one qubit per node in the experiments. A program alternates between classical blocks on the CNPU and quantum blocks on the QNPU.

Each program has a user process on the QNPU. It is ready when a quantum block is pending, waiting after it has asked for entanglement, and idle otherwise. A kernel process, the network process, becomes ready at the start of every network time bin (10 ms long in the paper) and then drives entanglement attempts. It has the highest priority, but the scheduler does not preempt: a block that is running when a bin starts is allowed to finish. The authors chose this on purpose, since pausing a block would leave a quantum state decohering in memory.

The paper reports three sources of idle time under multitasking. Both nodes wait for the next bin. A process waits for the CNPU to send its next block. And the scheduler may fill the gap before a bin with a local block of about 2.4 ms that ends after the bin has started, so that entanglement begins late. In a second experiment, delegated computation, the server keeps a qubit alive while the CNPU prepares the next block. Runs where the qubit lived longer than 8.95 ms were discarded, about 2% of them.

These are the constraints that real-time scheduling was developed for. EDF is optimal for preemptive scheduling of independent tasks on one processor [2], and the trade-offs of non-preemptive and overloaded systems are well studied [3]. Work on quantum operating systems so far has mostly dealt with scheduling circuits on quantum computers [5], not with network nodes. NetQASM [4] defines the instruction blocks that QNodeOS executes.

## 2.1 Terms

**Node.** One quantum processor together with its control computers, at one place in the network. The nodes in the paper are end nodes: they run the applications.

**Time bin.** To entangle two qubits, both nodes have to act at the same instant. The network therefore gives them a schedule of fixed slots, the time bins, and entanglement can only begin at the start of a bin. In the paper a bin is 10 ms long, bins follow one another, and all of them are assigned to the client–server pair. For the operating system this means that the network process becomes ready at every bin start.

**Coherence time.** A qubit holds a quantum state, and that state fades through contact with its surroundings. The coherence time says how long it lasts; after about that time the stored information is mostly noise. The paper measured 13 ± 2 ms on the server node.

**Live time.** How long one qubit actually stays alive in an iteration: from the moment the entangled qubit is delivered until the block that measures it has finished. With a single program the paper measured about 4.8 ms, and more than half of that is processing on the CNPU.

**Live budget.** The longest live time that still gives a useful result. The paper's authors estimated the fidelity of the result as a function of the live time. Beyond 8.95 ms it falls below 2/3, the value a classical strategy can also reach, so they discarded those runs (146 of 7,200). The budget is shorter than the coherence time because the state becomes too noisy before it is completely lost. In this report an iteration whose live time exceeds the budget is a *deadline miss*, and the *miss rate* is the share of such iterations.

## 2.2 Network setup

The paper's setup has two nodes, a client and a server. Each node has a CNPU (a general-purpose PC), a QNPU (an embedded real-time system) and a QDevice with one qubit, an NV centre in diamond. CNPU and QNPU are connected by Gigabit Ethernet, and the two nodes exchange classical messages over Ethernet as well. For entanglement, each node sends a photon through an optical fibre to a heralding station between them, a beam splitter with single-photon detectors. A detection there signals that the two qubits are entangled. When the nodes may try is fixed by a network schedule from a time-division multiple access controller: consecutive bins of 10 ms. In the multitasking experiments the paper replaced real entanglement with a mocked process that has comparable rates and latencies.

The simulator models one of these nodes in detail: its QNPU processor, its qubits and its CNPU. The partner node and the optical link are replaced by two rules. The partner is ready whenever a bin starts, and entanglement takes a random time (Section 3). Scenario A corresponds to the client node and Scenario B to a server-like node.

## 2.3 Classical analogue

Almost every part of the problem has a counterpart in classical real-time systems, which is why real-time scheduling is the natural tool for it. Table 1 lists the correspondences.

| On the quantum node | Classical counterpart |
|---|---|
| Time bin | A slot in a TDMA or time-triggered schedule: a task that misses the start waits for the next slot |
| Coherence deadline | A firm real-time deadline, or sensor data with a validity interval: a late result is worthless |
| Block that cannot be interrupted | A non-preemptive critical section |
| Late start of the network process | Blocking: a low-priority job that is already running delays a high-priority one |
| CNPU and QNPU | A general-purpose host next to a real-time controller, as in an embedded system |
| EDF on qubit deadlines | Earliest deadline first for real-time tasks, here without preemption |

Table: Table 1. Parts of the quantum-node scheduling problem and their classical counterparts.

Three things have no classical counterpart. A quantum state cannot be copied or saved, so a block cannot be checkpointed and resumed later; this is why the paper's scheduler does not preempt. The deadline is set by physics, not by a contract with a user. And entanglement succeeds only with some probability, so the length of a network job is random.

# 3. Simulator design and assumptions

The simulator is written in Python with SimPy and uses continuous time in milliseconds. It models the QNPU processor, a count of free qubits, the network process with a fixed schedule of 10 ms bins, and the CNPU as a source of delays. A scheduler is a class with one method that picks the next process or decides to stay idle, so policies can be swapped by a configuration value. Each run is determined by a seed and a configuration, writes an event log, and all metrics are computed from that log.

Three program types are modelled on the paper's test applications. A *local* program issues 2.4 ms single-qubit blocks. A *client* program issues a block that requests entanglement and, once the qubit is delivered, runs for 0.66 ms. A *server* program requests entanglement in a first block and leaves the qubit alive; the CNPU then waits 0.88 ms for the client's message and prepares a second block, which measures the qubit. The qubit's live time runs from delivery to the end of the second block. All durations are read from the paper's text or figures.

Two scenarios are used. Scenario A is the paper's client node: N local and N client programs on one qubit. Scenario B is a server-like node with N server and N local programs and N + 1 qubits. In the paper every node has one qubit, so two programs never hold live quantum states on the same node, and scheduling cannot make one qubit wait behind another program. Coherence-aware scheduling only matters with several qubits. Scenario B is therefore a what-if extension beyond the paper's hardware.

The paper leaves several things open, and each became a named assumption with a configuration parameter. The ones that matter most are these.

- *Entanglement* takes an exponentially distributed time (mean 5 ms, a placeholder) and occupies the processor exclusively. If it has not succeeded when the bin ends, it is retried in the next bin. One request is served per bin.
- *The CNPU* runs all program threads in one Python process, so classical work is modelled as a single shared worker, with lognormal work times (30% variation, as measured) and a 2% chance of a 10 ms spike.
- *Idle restart.* A program that starts a new iteration while the CNPU is otherwise idle first waits a random time. This rule is not in the paper. It was added because nothing simpler reproduces the paper's observation that waits for the next block shrink from up to 150 ms to up to 8 ms as more programs run.

Two numbers were fitted: the mean time to prepare a block (4.0 ms) and the mean idle restart delay (15 ms).

## 3.1 Data and open source

The QNodeOS source code is not open source; the paper says so and offers site visits to academic researchers. Only the development kit for writing programs is public. This is one reason why the project is a simulation.

The paper's measured data is public [6]. It is on 4TU.ResearchData under a CC BY 4.0 licence (about 155 MB) and covers four experiments: delegated computation, tomography with and without multitasking, and multitasking while scaling the number of applications. It consists of application results and event traces, with the notebooks that produce the paper's figures.

This project did not use the dataset files. The real data it rests on are the values printed in the paper and the values read from two of its figures (Fig. 4d and Fig. 5d). Fitting the CNPU model to the event traces of the dataset is the first item of future work (Section 8).

The simulator itself is open: code, results and figures are in the repository given at the end of this report. A run is determined by its seed, so every number can be reproduced.

## 3.2 Parameters

Table 2 lists the parameters of the simulation and where each value comes from. "Read" means measured off a figure of the paper, which is accurate to about ±0.02 ms. "Assumed" means the paper gives no value. "Fitted" means chosen to match Fig. 5d (Section 4).

| Parameter | Value | Source |
|---|---|---|
| Time bin | 10 ms | Paper, text |
| Coherence time of the server qubit | 13 ± 2 ms | Paper, text |
| Live budget | 8.95 ms | Paper, text |
| Local block | 2.4 ms | Paper, text |
| Variation of CNPU work times | 30% | Paper, text |
| Qubits per node, Scenario A | 1 | Paper, text |
| Iterations per program | 100 local, 60 client, 60 server | Paper, text |
| Client block after the qubit is delivered | 0.66 ms | Read from Fig. 4d |
| Server block S1 after the qubit is delivered | 0.44 ms | Read from Fig. 4d |
| Server block S2 | 0.53 ms | Read from Fig. 4d |
| Server waits for the client's message | 0.88 ms | Read from Fig. 4d |
| CNPU prepares S2 | 2.33 ms | Read from Fig. 4d |
| Client computes its message | 0.38 ms | Read from Fig. 4d |
| Latency CNPU to QNPU, and back | 0.31 ms, 0.20 ms | Read from Fig. 4d |
| Entanglement time | exponential, mean 5 ms | Assumed |
| CNPU latency spike | 2% chance per work item, 10 ms | Assumed |
| Qubits per node, Scenario B | N + 1 | Assumed |
| CNPU workers | 1 (2 in the what-if experiment) | Assumed |
| CNPU prepares any other block | 4.0 ms | Fitted |
| Idle restart delay | 15 ms | Fitted |
| Programs on the node | 2 to 10 | Experiment |
| Seeds per configuration | 30 | Experiment |

Table: Table 2. Simulation parameters and their sources.

# 4. Baseline validation

The validation target is the paper's scaling experiment (Fig. 5d): N LGT and N delegated-computation client programs on the client node, N = 1 to 5, with and without multitasking. Utilization is defined as in the paper, the share of time the QDevice executes instructions, with entanglement windows removed from the total. "Multitasking disabled" is taken to mean that programs run one after another.

![Device utilization of the baseline scheduler, simulator against the values read off Fig. 5d of the paper. Error bars are 95% confidence intervals over 30 seeds.](../results/fig_validation.png){width=62%}

Figure 1 shows the result. The two fitted parameters were chosen on a coarse grid to minimize the error against the ten bars; the root-mean-square error is 0.015 (Section 4.1). Without multitasking utilization is flat at 0.074 (paper: 0.071 to 0.086). With multitasking it rises from 0.155 to 0.509 at six programs and levels off (paper: 0.14, 0.51, then 0.53). The simulator ends slightly higher, at 0.56.

The late-start case is present. Between 12% (two programs) and 39% (ten programs) of the network process's starts are late, by 1.2 ms on average. Figure 2 shows one instance.

![Event trace of the baseline, one local and one client program. The client's request is pending from 54.7 ms. A local block starts at 58.2 ms and runs past the bin start at 60 ms, so the network process starts 0.6 ms late (red triangle).](../results/gantt_baseline.png){width=88%}

Step by step, the case in Figure 2 is this.

1. At 54.7 ms the client asks for entanglement. Entanglement can only begin when a bin starts, so the request has to wait for the next bin, at 60 ms.
2. At 58.2 ms the processor is free, and the baseline scheduler starts a local block that takes 2.4 ms. It does not look ahead to the bin.
3. At 60.0 ms the bin starts and the network process becomes ready. The local block is still running and cannot be interrupted.
4. At 60.6 ms the block ends. Only now does the network process start: 0.6 ms late, with that much less of the 10 ms bin left for entanglement attempts.

The paper gives two more statistics that were not used in the fit. The share of entanglement waits during which another process runs is 56%, 81% and 99% for N = 1, 2 and above; the simulator gives 32%, 61% and 77 to 88%. The mean number of local blocks between two client blocks is 0.83 at N = 1 and 1.65 at N = 5 in the paper, and 1.50 and 1.67 in the simulator. So the simulator matches the utilization curve and the trends, but not the detailed order of blocks at low load. I did not add a third fitted parameter to repair this.

## 4.1 The error measure

The agreement between simulator and paper is measured with the root-mean-square error over the ten utilization values of Fig. 5d, five with multitasking and five without:

$$\mathrm{RMSE} = \sqrt{\frac{1}{10}\sum_{i=1}^{10}\left(\mathrm{sim}_i - \mathrm{paper}_i\right)^2}$$

Here *paper* is a value read from the figure and *sim* is the simulator's mean over 30 seeds for the same configuration. In words: take the ten differences, square them, average them, and take the square root. The result tells the typical gap between simulator and paper, in the unit of utilization: 0.015 is about 1.5 percentage points. The measure was chosen for two reasons. Squaring stops positive and negative differences from cancelling and makes one large miss count more than several small ones. And it is a single number, so it could rank the 24 pairs of parameter values tried in the calibration; the pair with the lowest error was kept. Table 3 shows the ten values. The largest differences are at eight and ten programs, where the simulator is about three points too high.

| Multitasking | Programs | Paper | Simulator | Difference |
|---|---|---|---|---|
| on | 2 | 0.140 | 0.155 | +0.015 |
| on | 4 | 0.400 | 0.390 | −0.010 |
| on | 6 | 0.510 | 0.509 | −0.001 |
| on | 8 | 0.520 | 0.549 | +0.029 |
| on | 10 | 0.530 | 0.561 | +0.031 |
| off | 2 | 0.086 | 0.074 | −0.012 |
| off | 4 | 0.073 | 0.074 | +0.001 |
| off | 6 | 0.076 | 0.073 | −0.003 |
| off | 8 | 0.071 | 0.073 | +0.002 |
| off | 10 | 0.077 | 0.074 | −0.003 |

Table: Table 3. Utilization of the baseline: paper (read from Fig. 5d) and simulator (mean of 30 seeds).

# 5. Scheduling policies

All policies keep the paper's rule that a running block is never interrupted.

- **P0 baseline.** The network process runs first if it is ready. User processes follow in the order they became ready.
- **P1 time-bin-aware admission.** While an entanglement request is pending, a block may start only if it will finish before the next bin starts. The scheduler is assumed to know block durations. P1a ("hold") stays idle if the next block in line does not fit. P1b ("fit") runs a later block that does fit. A block that works on a live qubit is always admitted, since holding it back would only age the qubit.
- **P2 EDF.** Each qubit that is being kept alive has a deadline: its delivery time plus the live budget of 8.95 ms. Ready processes that hold a live qubit run in deadline order, ahead of all others, which stay first-come-first-served.
- **P3 hybrid.** P2's order with P1b's admission.
- **P3 + protect.** A variant that gives up the rule "network process always first". The network process is held back while some live qubit's deadline falls before the end of the current bin, because an entanglement window can last that long. When that qubit's block has run, the network process starts late and uses what is left of the bin.

## 5.1 EDF in more detail

Earliest deadline first is a classic real-time policy: among the jobs that are ready, the scheduler always runs the one whose deadline is nearest [2]. A small example shows why the order matters. Three jobs of 3 ms each are ready at time 0. Job A arrived first and has a deadline of 12 ms, B has 5 ms and C has 8 ms. Table 4 compares the two orders: the same jobs on the same processor miss two deadlines under first-come-first-served and none under EDF.

| Policy | First | Second | Third | Missed |
|---|---|---|---|---|
| First-come-first-served | A, done at 3 ms | B, done at 6 ms (deadline 5) | C, done at 9 ms (deadline 8) | 2 |
| EDF | B, done at 3 ms | C, done at 6 ms | A, done at 9 ms | 0 |

Table: Table 4. Three jobs under first-come-first-served and under EDF.

In this project a job is a block that works on a live qubit, and its deadline is the qubit's delivery time plus the live budget of 8.95 ms. Blocks without a live qubit have no deadline and stay first-come-first-served. Unlike textbook EDF, a running block is never interrupted. EDF is optimal on one processor when jobs can be preempted and the load can be met; neither holds here in general, which is why its behaviour under overload matters in Section 6.

# 6. Evaluation

Every configuration was run with 30 seeds. The policies see the same random work times in each seed. Numbers below are means; confidence intervals are in the figures.

**Time-bin awareness (Scenario A).** Figure 3 compares P0 with P1. Admission removes late starts almost completely: from 12–39% down to at most 1.8%. What remains comes from client blocks holding a qubit, which are exempt. Utilization does not fall. At two and four programs the difference is within the confidence intervals, and from six programs on P1 is two to four points higher (0.601 against 0.561 at ten programs), because entanglement windows that start on time fail less often. The cost appears elsewhere: the 95th-percentile waiting time of local blocks rises by 33% to 72%. P1a and P1b give identical results, because every block that admission can stop in this scenario has the same length, so there is never a shorter one to run instead.

![Scenario A, baseline against time-bin-aware admission. Hold and fit coincide.](../results/fig_timebin.png){width=100%}

**Coherence awareness (Scenario B).** Figure 4 shows the deadline miss rate and the mean live time. With the calibrated CNPU (top row) the miss rate of the baseline is already 56% at four programs and 78% at ten. The mean live time grows from 6 ms to 29 ms. The cause is not the QNPU scheduler: the server's second block has to queue for the single CNPU worker behind the other programs' classical work. EDF and the hybrid still help at light load (56% to 44% and 39% at four programs), but from six programs on no policy gets below 60%. This 60% level is not a threshold from the paper. It is only a way to read the figure: from six programs on, the lowest miss rate of any policy is 64% (the protect variant at six programs). Under this overload EDF is worse than the baseline at eight and ten programs, although it shortens the mean live time. It serves the earliest deadline first, and that is a qubit which has already missed. This is the known weakness of EDF under overload [3].

![Scenario B. Top: one CNPU worker, as calibrated. Bottom: two CNPU workers.](../results/fig_coherence.png){width=100%}

To separate the scheduler's effect from the CNPU's, the same experiment was repeated with two CNPU workers (bottom row). This was not in the original plan. Here the QNPU is the contended resource, and the policies differ widely. At six programs the miss rate is 50% for the baseline, 19% for EDF, 10% for the hybrid and 5% with protection. Utilization rises as well, from 0.52 to 0.60 for the hybrid. Time-bin admission alone does not help coherence and with two workers makes it worse (57% to 75% at ten programs). The protect variant pays for its low miss rate with late network starts (35% of starts at ten programs, against 10% for the plain hybrid) and more failed entanglement windows. Local blocks wait longer under every new policy: with two workers and ten programs, 20.8 ms on average under the hybrid against 9.5 ms under the baseline.

Table 5 gives the two remaining sweeps at six programs with the calibrated CNPU. Coherence time decides how much a scheduler can do. Jitter in CNPU work times has almost no effect, because queueing for the CNPU dominates, not the variation of a single work item.

| Miss rate | T_coh 5 ms | 13 ms | 30 ms | jitter 10% | 30% | 60% |
|---|---|---|---|---|---|---|
| P0 baseline | 100% | 71% | 37% | 71% | 71% | 71% |
| P1b time-bin | 100% | 73% | 39% | 74% | 73% | 74% |
| P2 EDF | 100% | 70% | 23% | 71% | 70% | 68% |
| P3 hybrid | 100% | 69% | 18% | 71% | 69% | 67% |
| P3 + protect | 100% | 64% | 11% | 65% | 64% | 61% |

Table: Table 5. Deadline miss rate at six programs, one CNPU worker. The live budget is scaled in proportion to T_coh.

# 7. Discussion and limitations

H1 holds for late starts, and the expected cost in utilization did not appear. The cost is waiting time for local work. H2 holds at light load and whenever the CNPU is not the bottleneck; it fails under overload. H3 holds with two CNPU workers. With the calibrated CNPU the hybrid still removes late starts and keeps utilization, but it reduces deadline misses only up to four programs.

The result I did not expect is that the classical side decides whether quantum-side scheduling matters. In the paper more than half of the server qubit's live time was already CNPU processing with a single program. With several programs sharing one Python process, that share grows until no ordering of blocks on the QNPU can save the qubit. A coherence-aware scheduler on the QNPU needs a CNPU that gives priority to work a live qubit is waiting for, or enough CNPU capacity.

## 7.1 Alternatives when scheduling is not enough

A qubit is only useful while it is coherent. When ordering blocks on the QNPU cannot keep it inside its budget, other options remain. Two of them were tested here, and the others are options, not results.

- *Discard and repeat.* This is what the paper does: runs beyond 8.95 ms are filtered out afterwards. It is simple, but every discarded run costs entanglement and time.
- *More CNPU capacity.* Tested here: with a second CNPU worker the miss rate at six programs falls from 50% to between 5% and 19%, depending on the policy.
- *Priority on the classical side.* The CNPU could first do the work that a live qubit is waiting for. This is future work.
- *A shorter classical path.* The paper's outlook suggests putting the CNPU and the QNPU on one board with shared memory, to avoid the millisecond delays between them.
- *Longer-lived qubits.* Tested here: at a coherence time of 30 ms the hybrid misses 18% of deadlines instead of 69% (six programs, one worker).

These options combine. The results of this project suggest an order: the classical side first, and then scheduling on the QNPU pays off.

## 7.2 Limitations

The limitations are these.

- This is a simulation. Nothing was run on QNodeOS or on hardware.
- The CNPU model is inferred from ten bars of one figure and two sentences of the paper. The idle restart rule in particular is a guess at a mechanism the paper does not describe. Two parameters are fitted, and the entanglement time, the spike length and the qubit count of Scenario B are assumed.
- The baseline matches the paper's utilization but not the detailed block order at low load.
- Scenario B goes beyond the paper's single-qubit nodes.
- The remote node is assumed always ready.

# 8. Future work

The first step would be to replace the inferred CNPU model with one fitted to the paper's public dataset [6] or its supplementary information. The second is scheduling on the CNPU side: giving priority to the preparation of a block whose qubit is alive. On the QNPU, EDF's behaviour under overload could be improved by putting qubits that have already missed their deadline last. Beyond that lie the two-node network of the original abstract, where the remote node's scheduler matters too, and network schedules that change over time.

# References

[1] C. Delle Donne et al., "An operating system for executing applications on quantum network nodes," *Nature* 639, 321–328 (2025). doi:10.1038/s41586-025-08704-w

[2] C. L. Liu and J. W. Layland, "Scheduling algorithms for multiprogramming in a hard-real-time environment," *Journal of the ACM* 20(1), 46–61 (1973).

[3] K. Ramamritham and J. A. Stankovic, "Scheduling algorithms and operating systems support for real-time systems," *Proceedings of the IEEE* 82(1), 55–67 (1994).

[4] A. Dahlberg et al., "NetQASM: a low-level instruction set architecture for hybrid quantum–classical programs in a quantum internet," *Quantum Science and Technology* 7, 035023 (2022).

[5] E. Giortamis, F. Romão, N. Tornow, and P. Bhatotia, "QOS: a quantum operating system," in *Proc. USENIX Symposium on Operating Systems Design and Implementation (OSDI)*, 2025.

[6] C. Delle Donne et al., "Data and software supporting 'Design and demonstration of an operating system for executing applications on quantum network nodes'," 4TU.ResearchData, dataset (2024). doi:10.4121/6aa42f05-6823-4848-b235-3ea19e39f4ae

Code, data and figures: https://github.com/GarayevF/qnos-sched-sim
