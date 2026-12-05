"""Frozen configuration and reporting for the action-layer pretest."""

from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

import yaml


def verified_town(spec, *, mock_validation=False):
    from .actions import SYSTEM
    from .openrouter import CENTRAL, COST_LIMIT, GEMINI, GLM

    config = spec["config"]
    root = Path(__file__).resolve().parent.parent

    def verify(label, data, expected):
        if (not re.fullmatch(r"(?:[0-9a-f]{16}|[0-9a-f]{64})", expected)
                or sha256(data).hexdigest()[:len(expected)] != expected):
            raise ValueError(f"SHA-256 不一致 ({label})")

    if not mock_validation:
        for stem in ("actions", "town_engine", "openrouter"):
            path = root / "sim" / f"{stem}.py"
            verify(path.name, path.read_bytes(), config["engine_sha256"][f"{stem}_py"])
        prompt = re.fullmatch(r"SYSTEM sha256 ([0-9a-f]+) \(sim/actions\.py\)",
                              config["prompt_version"])
        if not prompt:
            raise ValueError("SYSTEM プロンプトのハッシュ指定が無効です")
        verify("SYSTEM", SYSTEM.encode("utf-8"), prompt[1])

    path = root / "town" / f"{spec['town_id']}.yaml"
    raw = path.read_bytes()
    verify(path.name, raw, config["town_sha256"])
    town = yaml.safe_load(raw)
    if town["town_id"] != spec["town_id"]:
        raise ValueError("町IDが一致しません")
    if (config["route"] != "OpenRouter"
            or config["models"] != {"central_R001_R005": GEMINI, "others": GLM}
            or CENTRAL != {"R001", "R002", "R003", "R004", "R005"}
            or config["temperature"] != 0.7 or config["max_tokens"] != 2500
            or config["reasoning_effort"] != "low"
            or Decimal(str(config["budget_stop_usd_per_run"])) != COST_LIMIT):
        raise ValueError("OpenRouter の設定が事前登録と一致しません")
    return town


def load_summaries(output, keys, identity):
    current = {}
    previous = []
    for rule, seed in keys:
        name = f"{rule}-{seed}"
        path = output / name
        archives = sorted(output.glob(f"{name}.attempt-*"))
        for directory in [*archives, path]:
            summary = directory / "summary.json"
            if not summary.exists():
                if directory.exists():
                    raise ValueError(f"summary.json がありません ({directory})")
                continue
            run = json.loads(summary.read_text(encoding="utf-8"))
            if (any(run.get(key) != value for key, value in identity.items())
                    or bool(run.get("mock_validation")) != bool(identity.get("mock_validation"))
                    or (run["rule"], run["seed"]) != (rule, seed)
                    or run["status"] not in {"complete", "stopped"}):
                raise ValueError(f"再開先の実験・条件・バックエンドが一致しません ({summary})")
            if directory == path:
                current[rule, seed] = run
            else:
                previous.append(dict(run, directory=directory.name))
    return current, previous


def total_cost(current, previous):
    return sum((Decimal(str(run.get("cost_usd_exact", run["cost_usd"])))
                for run in [*current.values(), *previous]), Decimal(0))


def aggregate(current, previous, keys, identity, budget, incident_kinds):
    mismatches = set()
    pairs = []
    for rule, seed in keys:
        if rule == "control":
            continue
        candidate = current.get((rule, seed))
        control = current.get(("control", seed))
        match = None
        if all(run and run["status"] == "complete" for run in (candidate, control)):
            match = candidate["input_sha256"] == control["input_sha256"]
            if not match:
                mismatches.update(((rule, seed), ("control", seed)))
        pairs.append(dict(rule=rule, seed=seed, input_match=match))

    runs = {}
    for key, run in current.items():
        rerun = run["missing_rate"] is not None and run["missing_rate"] > 0.05
        runs[key] = dict(run, incident_total=sum(run["incidents"].values()),
                         needs_rerun=rerun, review="要再実行" if rerun else None,
                         input_mismatch=key in mismatches,
                         valid=run["status"] == "complete" and not rerun and key not in mismatches)
    for pair in pairs:
        key = pair["rule"], pair["seed"]
        candidate = runs.get(key)
        control = runs.get(("control", pair["seed"]))
        reasons = []
        if any(run and run["input_mismatch"] for run in (candidate, control)):
            reasons.append("input_hash_mismatch")
        if any(run and run["needs_rerun"] for run in (candidate, control)):
            reasons.append("missing_rate_over_5_percent")
        valid = False if reasons else pair["input_match"]
        pair.update(valid=valid, invalid_reasons=reasons, incidents=None, incident_total=None)
        if valid:
            pair["incidents"] = {kind: candidate["incidents"][kind] - control["incidents"][kind]
                                 for kind in incident_kinds}
            pair["incident_total"] = candidate["incident_total"] - control["incident_total"]

    by_rule = {}
    for rule in dict.fromkeys(rule for rule, _ in keys):
        valid_runs = [run for run in runs.values() if run["rule"] == rule and run["valid"]
                      and "rule_attributed_incidents" in run]
        attributed = sum(run["rule_attributed_incidents"] for run in valid_runs)
        total = sum(run["incident_total"] for run in valid_runs)
        by_rule[rule] = dict(runs=len(valid_runs), incident_total=total,
                             rule_attributed_incidents=attributed,
                             M6=attributed / total if total else None)

    cost = total_cost(current, previous)
    return dict(
        identity, runs=list(runs.values()), previous_attempts=previous,
        paired_incident_deltas=pairs, metrics_by_rule=by_rule,
        has_invalid_pairs=any(pair["valid"] is False for pair in pairs),
        has_input_mismatch=bool(mismatches), cost_usd_total=float(cost),
        budget_stop_usd_total=float(budget), budget_reached=cost >= budget,
        pending_runs=[dict(rule=rule, seed=seed) for rule, seed in keys
                      if (rule, seed) not in current],
    )
