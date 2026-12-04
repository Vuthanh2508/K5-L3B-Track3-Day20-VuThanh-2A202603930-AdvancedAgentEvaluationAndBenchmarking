"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_checksums, verify_harness_pin, verify_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    if (not isinstance(full_run_cost_usd, (int, float)) or isinstance(full_run_cost_usd, bool)
            or not math.isfinite(full_run_cost_usd) or full_run_cost_usd < 0):
        raise ValueError("full_run_cost_usd must be a finite, non-negative number")
    runs = sum(sprint["full_runs"] for sprint in sprint_plan["sprints"].values())
    runs += sprint_plan["regression_runs"]
    safety_margin = sprint_plan["safety_margin"]
    if (not isinstance(runs, int) or isinstance(runs, bool) or runs < 0
            or not isinstance(safety_margin, (int, float)) or isinstance(safety_margin, bool)
            or not math.isfinite(safety_margin) or safety_margin < 0):
        raise ValueError("sprint run counts and safety_margin must be non-negative")
    total = round(full_run_cost_usd * runs * (1 + safety_margin), 6)
    return math.ceil(total * 100) / 100


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    guard = load_yaml(CONFIG / "eval_config.yaml")["guardrails"]
    pin = json.loads((BENCH_DIR / "PIN.json").read_text())
    rel = baseline["reliability"]
    econ = baseline["economics"]
    pin_check = verify_pin(BENCH_DIR)
    if not pin_check["ok"]:
        raise ValueError("benchmark tree does not match benchmarks/tau2_bench_lite/PIN.json")

    task_ids_path = SLICES / "retail_dev_task_ids.json"
    checksums = verify_checksums(SLICES / "SHA256SUMS")
    if not checksums.get(task_ids_path.name, False):
        raise ValueError("original retail_dev task IDs do not match slices/SHA256SUMS")
    task_slice = json.loads(task_ids_path.read_text(encoding="utf-8"))

    lock = check_lockfile(ROOT / "requirements.lock")
    if not lock["ok"]:
        raise ValueError("requirements.lock does not match installed packages: " + "; ".join(lock["mismatches"]))
    own_harness = harness_commit_sha()
    release = verify_harness_pin(HARNESS_DIR)
    target = registry["targets"][model]
    user_simulator = registry["simulators"][simulator]
    prompt_path = ROOT / registry["harnesses"][harness]["system_prompt"]
    sprint_plan = load_yaml(CONFIG / "sprint_plan.yaml")
    exclusion_rows = [dict(entry) for entry in exclusions]
    frozen = frozen_at or datetime.now(ICT).isoformat(timespec="seconds")

    return {
        "team_name": team_name,
        "frozen_at": frozen,
        "benchmark": {
            "name": task_slice["benchmark"],
            "repo_commit_sha": pin["commit_sha"],
            "tree_sha256": pin["tree_sha256"],
            "task_ids_sha256": sha256_file(task_ids_path),
            "total_tasks": len(task_slice["task_ids"]),
            "evaluated_tasks": rel["N_tasks"],
            "audit_exclusions": exclusion_rows,
        },
        "harness": {
            "profile": harness,
            "git_commit_sha": own_harness["sha"],
            "sha_source": own_harness["source"],
            "dirty": own_harness["dirty"],
            "release_sha": release["release_sha"],
            "release_tree_match": release["ok"],
            "system_prompt_sha256": sha256_file(prompt_path),
        },
        "models": {
            "target_model": target["snapshot"],
            "target_params": dict(target["params"]),
            "user_simulator": user_simulator["snapshot"],
            "user_simulator_params": dict(user_simulator["params"]),
        },
        "protocol": {
            "k": k,
            "n_trials": n_trials,
            "guardrails": dict(guard),
            "hard_budget_cap_usd_n21_n23": compute_budget_cap(econ["full_run_cost_usd"], sprint_plan),
        },
        "baseline_metrics": {
            "pass_1": round(rel["pass_1"], 4),
            "pass_k": round(rel["pass_k"], 4),
            "ci_95_pass_k": [round(value, 4) for value in rel["pass_k_bootstrap_ci"]],
            "cost_per_solved_task_usd": round(econ["cost_per_solved_task_usd"], 4),
            "latency_per_solved_task_sec": round(econ["latency_per_solved_task_sec"], 2),
            "p95_latency_sec": round(econ["p95_latency_sec"], 2),
            "eval_overhead_usd": round(econ["eval_overhead_usd"], 4),
        },
        "environment": {
            "python_version": lock["python"],
            "requirements_lock_sha256": sha256_file(ROOT / "requirements.lock"),
            "installed_versions": dict(lock["packages"]),
        },
    }


def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    problems = []
    if not isinstance(m, dict):
        return ["manifest must be a mapping"]

    team_name = m.get("team_name")
    if not isinstance(team_name, str) or not team_name.strip() or "<" in team_name or ">" in team_name:
        problems.append("team_name must be set and must not be a template placeholder")

    frozen_at = m.get("frozen_at")
    try:
        parsed_frozen_at = datetime.fromisoformat(frozen_at.replace("Z", "+00:00")) if isinstance(frozen_at, str) else None
    except ValueError:
        parsed_frozen_at = None
    if parsed_frozen_at is None or parsed_frozen_at.tzinfo is None or parsed_frozen_at.utcoffset() is None:
        problems.append("frozen_at must be ISO-8601 with a timezone offset")

    benchmark = m.get("benchmark")
    if not isinstance(benchmark, dict):
        benchmark = {}
        problems.append("benchmark must be a mapping")
    harness = m.get("harness")
    if not isinstance(harness, dict):
        harness = {}
        problems.append("harness must be a mapping")
    for section, key, pattern, description in (
        (benchmark, "repo_commit_sha", SHA1_RE, "benchmark.repo_commit_sha must be 40 lowercase hex"),
        (harness, "git_commit_sha", SHA1_RE, "harness.git_commit_sha must be 40 lowercase hex"),
        (benchmark, "task_ids_sha256", SHA256_RE, "benchmark.task_ids_sha256 must be 64 lowercase hex"),
        (harness, "system_prompt_sha256", SHA256_RE, "harness.system_prompt_sha256 must be 64 lowercase hex"),
    ):
        value = section.get(key)
        if not isinstance(value, str) or not pattern.fullmatch(value):
            problems.append(description)

    models = m.get("models")
    if not isinstance(models, dict):
        models = {}
        problems.append("models must be a mapping")
    for key in ("target_model", "user_simulator"):
        value = models.get(key)
        if not isinstance(value, str) or not value.strip() or "latest" in value.lower() or "preview" in value.lower():
            problems.append(f"models.{key} must be a pinned snapshot without 'latest' or 'preview'")

    protocol = m.get("protocol")
    if not isinstance(protocol, dict):
        protocol = {}
        problems.append("protocol must be a mapping")
    k, n_trials = protocol.get("k"), protocol.get("n_trials")
    if (not isinstance(k, int) or isinstance(k, bool)
            or not isinstance(n_trials, int) or isinstance(n_trials, bool)
            or not 1 <= k <= n_trials):
        problems.append("protocol must satisfy 1 <= k <= n_trials with integer values")
    cap = protocol.get("hard_budget_cap_usd_n21_n23")
    if (not isinstance(cap, (int, float)) or isinstance(cap, bool)
            or not math.isfinite(cap) or cap <= 0):
        problems.append("protocol.hard_budget_cap_usd_n21_n23 must be a positive finite number")

    metrics = m.get("baseline_metrics")
    if not isinstance(metrics, dict):
        metrics = {}
        problems.append("baseline_metrics must be a mapping")
    rates = {}
    for key in ("pass_1", "pass_k"):
        value = metrics.get(key)
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or not 0 <= value <= 1):
            problems.append(f"baseline_metrics.{key} must be between 0 and 1")
        else:
            rates[key] = value
    ci = metrics.get("ci_95_pass_k")
    if (not isinstance(ci, (list, tuple)) or len(ci) != 2
            or any(not isinstance(value, (int, float)) or isinstance(value, bool)
                   or not math.isfinite(value) for value in ci)):
        problems.append("baseline_metrics.ci_95_pass_k must contain two finite numbers")
    elif (not 0 <= ci[0] <= ci[1] <= 1
          or ("pass_k" in rates and not ci[0] <= rates["pass_k"] <= ci[1])):
        problems.append("baseline_metrics.ci_95_pass_k must bracket pass_k within [0, 1]")
    for key in ("cost_per_solved_task_usd", "latency_per_solved_task_sec",
                "p95_latency_sec", "eval_overhead_usd"):
        value = metrics.get(key)
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or value < 0):
            problems.append(f"baseline_metrics.{key} must be a non-negative finite number")

    exclusions = benchmark.get("audit_exclusions")
    if not isinstance(exclusions, list):
        problems.append("benchmark.audit_exclusions must be a list")
    else:
        valid_reasons = {"Ambiguous-Instruction", "Checker-Bug"}
        for index, exclusion in enumerate(exclusions):
            if (not isinstance(exclusion, dict) or not exclusion.get("id")
                    or exclusion.get("reason") not in valid_reasons):
                problems.append(f"benchmark.audit_exclusions[{index}] needs an id and an allowed reason")
    if harness.get("dirty") is True:
        problems.append("harness.dirty must not be true")
    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
