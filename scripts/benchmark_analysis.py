"""Reproducible synthetic v2 analysis timings; no database or airline connection.

Run with the project's locked Python environment. Each size/seed starts a fresh
process (cold), then repeats in that process (warm). RSS is an observed process
high-water mark, not a per-call allocation measurement. Synthetic profiles are
illustrations and results are not operational performance promises.
"""

import argparse
import json
import math
import platform
import resource
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from uuid import UUID

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, default=Path(".local/analysis-benchmark.json"))
parser.add_argument("--sizes", default="50,140,400,800,1200")
parser.add_argument("--seeds", default="101,109,211")
parser.add_argument("--seconds", type=int, choices=range(1, 61), default=5)
parser.add_argument("--child", choices=["PROTECT", "RECOVER"])
parser.add_argument("--count", type=int)
parser.add_argument("--seed", type=int)
parser.add_argument("--profile", default="BALANCED_FEASIBLE")
args = parser.parse_args()

if args.child:
    from cargopulse_contracts import ProtectAnalysisRequest, RecoverAnalysisRequest, canonical_hash
    from cargopulse_optimizer.deadlines import run_recover_analysis
    from cargopulse_protect.analysis import make_protect_scenario, run_protect_analysis

    from packages.domain_fixtures.analysis_profiles import make_recover_profile

    if args.child == "PROTECT":
        scenario = make_protect_scenario(args.profile, args.seed, args.count, Decimal(1))
        request = ProtectAnalysisRequest(scenario=scenario, max_points=6, max_solver_seconds=args.seconds)
        def solve():
            return run_protect_analysis(request)
    else:
        scenario = make_recover_profile(args.profile, args.seed, args.count,
                                       datetime(2026, 11, 14, tzinfo=timezone.utc))
        request = RecoverAnalysisRequest(scenario_id=UUID(int=1), deadlines_hours=["0", "4", "6", "8", "12"],
                                         horizon_hours="12", max_solver_seconds=args.seconds)
        def solve():
            return run_recover_analysis(scenario, request)
    timings, observations = [], []
    for index in range(3):
        start = perf_counter()
        result = solve()
        timings.append(perf_counter() - start)
        points = result.points
        observations.append({
            "temperature": "cold" if index == 0 else "warm", "status": result.status,
            "point_count": len(points), "validated_points": sum(p.independent_validation == "PASS" for p in points),
            "optimal_points": sum(p.solve.proven_optimal for p in points),
            "failed_points": sum(p.solve.status in {"ERROR", "TIME_LIMIT_NO_FEASIBLE"} for p in points),
            "pruned_paths": getattr(result, "pruned_paths", 0),
            "candidate_count": getattr(result, "candidate_count", 0),
            "earliest_complete_hours": str(result.earliest_complete_hours) if args.child == "RECOVER" else None,
            "earliest_proven": result.earliest_complete_proven if args.child == "RECOVER" else None,
            "minimum_offloaded": result.minimum_possible_offloaded if args.child == "PROTECT" else None,
            "minimum_proven": result.minimum_offload_proven if args.child == "PROTECT" else None,
        })
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps({"kind": args.child, "size": args.count, "seed": args.seed, "profile": args.profile,
                      "scenario_hash": canonical_hash(scenario), "timings_seconds": timings,
                      "peak_rss_bytes": rss if sys.platform == "darwin" else rss * 1024,
                      "observations": observations}))
    raise SystemExit(0)

sizes = [int(x) for x in args.sizes.split(",")]
seeds = [int(x) for x in args.seeds.split(",")]
if not sizes or not seeds or any(not 1 <= n <= 1200 for n in sizes) or any(not 0 <= n <= 1_000_000 for n in seeds):
    raise SystemExit("Only bounded synthetic sizes/seeds are accepted")
cases = [(kind, count, seed, "BALANCED_FEASIBLE") for kind in ("PROTECT", "RECOVER") for count in sizes for seed in seeds]
cases += [(kind, 50, seeds[0], profile) for kind in ("PROTECT", "RECOVER") for profile in (
    "CAPACITY_PRESSURE", "CONNECTION_SHOCK", "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES",
)]
rows = []
for kind, count, seed, profile in cases:
    command = [sys.executable, str(Path(__file__).resolve()), "--child", kind, "--count", str(count),
               "--seed", str(seed), "--profile", profile, "--seconds", str(args.seconds)]
    # All arguments are constructed above, with an absolute current interpreter;
    # no shell, arbitrary executable or network input is used.
    completed = subprocess.run(command, capture_output=True, text=True, timeout=args.seconds * 3 + 30, check=False)  # noqa: S603
    if completed.returncode:
        raise SystemExit(f"Benchmark failed for {kind}/{count}/{seed}/{profile}; exit={completed.returncode}")
    rows.append(json.loads(completed.stdout))
    print(f"Measured {kind} {profile} n={count} seed={seed}", flush=True)
warm = sorted(t for row in rows for t in row["timings_seconds"][1:])
summary = {
    "cold_median_seconds": statistics.median(row["timings_seconds"][0] for row in rows),
    "warm_median_seconds": statistics.median(warm),
    "warm_p95_seconds": warm[max(0, math.ceil(len(warm) * 0.95) - 1)],
    "warm_max_seconds": max(warm),
    "peak_rss_bytes": max(row["peak_rss_bytes"] for row in rows),
}
report = {"schema_version": "analysis-benchmark-v2", "synthetic_only": True,
          "recorded_at": datetime.now(timezone.utc).isoformat(),
          "runtime": {"python": platform.python_version(), "platform": sys.platform, "architecture": platform.machine()},
          "settings": {"solver_seconds_per_run": args.seconds, "protect_max_points": 6,
                       "recover_deadlines_hours": [0, 4, 6, 8, 12], "recover_horizon_hours": 12},
          "limitations": ["Cold means first solver invocation after imports/input generation in a fresh process.",
                          "Warm repeats use no result cache. Observations include timeout/pruning and infeasibility.",
                          "RSS is a per-process high-water mark and includes imports/input/result objects.",
                          "Local synthetic CPU timings; no airline/cloud/production performance validation."],
          "summary": summary, "runs": rows}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(summary))
