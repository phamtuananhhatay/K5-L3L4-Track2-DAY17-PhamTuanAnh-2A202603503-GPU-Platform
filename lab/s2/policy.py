"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """Use queue pressure to scale up, and sustained queue clearance to scale down."""
    current = obs.ready + obs.starting
    previous = mem.get("previous")
    growth = 0.0
    if previous is not None and obs.t > previous[0]:
        growth = max(0.0, (obs.waiting - previous[1]) / (obs.t - previous[0]))
    mem["previous"] = (obs.t, obs.waiting)

    if obs.waiting > 0:
        mem.pop("clear_since", None)
        # Backlog may continue to grow before new workers become Ready.
        projected = obs.waiting + growth * max(0.0, obs.cold_s)
        per_worker = max(1e-6, obs.capacity) * DECIDE_EVERY
        extra = math.ceil(projected / per_worker)
        # Return a TOTAL target. Starting workers are already included in current;
        # they can cover the extra requirement without requesting them again.
        desired = max(current, obs.ready + extra)
        return max(MIN_WORKERS, min(MAX_WORKERS, desired))

    clear_since = mem.setdefault("clear_since", obs.t)
    hold_s = max(2 * DECIDE_EVERY, obs.cold_s)
    if obs.starting or obs.t - clear_since < hold_s:
        return max(MIN_WORKERS, min(MAX_WORKERS, current))

    # Remove at most one worker per quiet window, avoiding an abrupt collapse
    # to the minimum while ongoing traffic is merely being served promptly.
    mem["clear_since"] = obs.t
    return max(MIN_WORKERS, min(MAX_WORKERS, current - 1))


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
