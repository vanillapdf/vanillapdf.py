#!/usr/bin/env python
"""Run the stress scenarios, each in its own process.

    python stress/run.py                       # every scenario
    python stress/run.py close_buffer_during_reads shared_signing_key
    python stress/run.py --scale 5 --timeout 900   # longer soak
    python stress/run.py --list

A scenario fails on a crash (the process dies: segfault, access violation,
abort), a hang (no result within --timeout; every thread's stack is dumped
first), a wrong result, or an exception it does not expect. Running each in a
separate process attributes a crash to its scenario and lets the others run.

Scenarios are randomised from a seed, printed with each result, so a failure
can be rerun with the same timing choices: --seed N. Races still depend on
thread scheduling, so a failing seed is a strong hint, not a guarantee.
"""
from __future__ import annotations

import argparse
import faulthandler
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_child(name: str, scale: float, seed: int, timeout: float) -> int:
    """Run one scenario in this process (the child side)."""
    sys.path.insert(0, str(HERE))
    from scenarios import SCENARIOS
    from support import Context

    # A hang dumps every thread's stack and exits, instead of running forever.
    faulthandler.dump_traceback_later(timeout, exit=True)

    scenario = SCENARIOS[name]
    with tempfile.TemporaryDirectory(prefix=f"stress-{name}-") as directory:
        ctx = Context(rounds=max(1, round(scenario.rounds * scale)),
                      rng=random.Random(seed), directory=Path(directory))
        scenario.run(ctx)
        summary = ", ".join(f"{k}: {v}" for k, v in sorted(ctx.outcomes.items()))
        print(f"{ctx.rounds} rounds" + (f"; {summary}" if summary else ""), flush=True)
    return 0


def describe_exit(code: int) -> str:
    if code < 0:
        return f"killed by signal {-code}"
    if code >= 0xC0000000:  # Windows NTSTATUS, e.g. 0xC0000005 access violation
        return f"crashed with 0x{code:08X}"
    return f"exit code {code}"


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("names", nargs="*", help="scenarios to run (default: all)")
    parser.add_argument("--scale", type=float, default=1.0, help="multiply every scenario's rounds")
    parser.add_argument("--timeout", type=float, default=300, help="seconds per scenario")
    parser.add_argument("--seed", type=int, help="base seed (default: random)")
    parser.add_argument("--list", action="store_true", help="list scenarios and exit")
    parser.add_argument("--child", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.child:
        return run_child(args.child, args.scale, args.seed or 0, args.timeout)

    sys.path.insert(0, str(HERE))
    from scenarios import SCENARIOS

    if args.list:
        for scenario in SCENARIOS.values():
            print(f"{scenario.name:45} {scenario.rounds:5} rounds")
        return 0

    unknown = [name for name in args.names if name not in SCENARIOS]
    if unknown:
        parser.error(f"unknown scenario(s): {', '.join(unknown)} (see --list)")

    base_seed = args.seed if args.seed is not None else random.randrange(1 << 32)
    names = args.names or list(SCENARIOS)
    failures = 0
    for index, name in enumerate(names):
        seed = base_seed + index
        command = [sys.executable, "-X", "faulthandler", str(Path(__file__).resolve()),
                   "--child", name, "--scale", str(args.scale), "--seed", str(seed),
                   "--timeout", str(args.timeout)]
        start = time.monotonic()
        try:
            # The child dumps stacks at --timeout; this is the backstop.
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=args.timeout + 60,
                                    env={**os.environ, "PYTHONUNBUFFERED": "1"})
            code, output = result.returncode, result.stdout + result.stderr
        except subprocess.TimeoutExpired as exc:
            code, output = None, f"{exc.stdout or ''}{exc.stderr or ''}"
        elapsed = time.monotonic() - start

        if code == 0:
            last = output.strip().splitlines()[-1] if output.strip() else ""
            print(f"PASS  {name:45} {elapsed:6.1f}s  {last}", flush=True)
            continue

        failures += 1
        reason = "hung (killed)" if code is None else describe_exit(code)
        print(f"FAIL  {name:45} {elapsed:6.1f}s  {reason}, seed {seed}", flush=True)
        print("      " + "\n      ".join(output.strip().splitlines()[-40:]), flush=True)

    print(f"\n{len(names) - failures}/{len(names)} scenarios passed (base seed {base_seed})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
