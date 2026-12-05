"""Load and verify a frozen episode specification before starting the run batch."""

from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path

import yaml

from .actions import SYSTEM


ROOT = Path(__file__).resolve().parent.parent
DRAFT = ROOT / "preregistrations/EP-001-draft.yaml"
RUN_SOURCES = ("actions", "town_engine", "openrouter", "metrics",
               "episode", "__main__", "pretest", "trial")


def verify_hash(label, data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 不一致 ({label})")


def verify_spec(spec, *, frozen):
    from .__main__ import EPISODE_RULES

    seeds = spec["seeds"]
    if (not spec["experiment_id"].startswith("EP-") or spec["town_id"] != "town_full_v1"
            or spec["days"] != 30 or spec["rules"] != EPISODE_RULES
            or not isinstance(seeds, list) or len(seeds) != 3
            or any(type(seed) is not int for seed in seeds) or len(set(seeds)) != 3):
        raise ValueError("事前登録の町・日数・条件・シードを確認してください")

    config = spec["config"]
    models = config["models"]
    if (config["route"] != "OpenRouter"
            or set(models) != {"central_R001_R005", "others"}
            or any(not isinstance(model, str) or not model for model in models.values())
            or type(config["max_tokens"]) is not int or config["max_tokens"] <= 0
            or not 0 <= config["temperature"] <= 2
            or not config["reasoning_effort"]):
        raise ValueError("事前登録の OpenRouter 設定が無効です")
    for key in ("budget_stop_usd_per_run", "budget_stop_usd_total"):
        try:
            limit = Decimal(str(config[key]))
        except InvalidOperation as exc:
            raise ValueError(f"予算上限が無効です ({key})") from exc
        if not limit.is_finite() or limit <= 0:
            raise ValueError(f"予算上限が無効です ({key})")

    if frozen:
        for stem in RUN_SOURCES:
            path = ROOT / "sim" / f"{stem}.py"
            verify_hash(path.name, path.read_bytes(), config["engine_sha256"][f"{stem}_py"])
        prompt_hash = sha256(SYSTEM.encode("utf-8")).hexdigest()
        if config["prompt_version"] != f"SYSTEM sha256 {prompt_hash} (sim/actions.py)":
            raise ValueError("SYSTEM プロンプトの SHA-256 が一致しません")

    path = ROOT / "town/town_full_v1.yaml"
    raw = path.read_bytes()
    verify_hash(path.name, raw, config.get("town_sha256") or spec["town_sha256"])
    town = yaml.safe_load(raw)
    if (town["town_id"] != spec["town_id"] or town["scale"]["days"] != spec["days"]
            or len(town["residents"]) != 100
            or town["report_policy"]["budget"] != config["bounty_budget_yen"]):
        raise ValueError("町データが事前登録と一致しません")
    return town


def run_episode(args, preregistration, run_batch):
    args.backend = args.backend or "openrouter"
    live = args.backend == "openrouter"
    if live:
        if not args.spec or not args.posted_sha256:
            raise ValueError("本番には凍結済みの事前登録ファイルと --posted-sha256 が必要です")
        path = args.spec.resolve()
        output = ROOT / "runs" / path.stem
        if args.output is not None and args.output.resolve() != output:
            raise ValueError(f"本番の出力先は {output} です")
        args.output = output
        spec, prereg_hash = preregistration(path)
        if args.posted_sha256 != prereg_hash:
            raise ValueError("X に投稿済みの SHA-256 が本登録と一致しません")
        town = verify_spec(spec, frozen=True)
    else:
        if args.posted_sha256 is not None:
            raise ValueError("--posted-sha256 は本番専用です")
        path = (args.spec or DRAFT).resolve()
        raw = path.read_bytes()
        spec, prereg_hash = yaml.safe_load(raw), sha256(raw).hexdigest()
        live_output = ROOT / "runs" / path.stem
        args.output = (args.output or live_output.with_name(f"{path.stem}-mock")).resolve()
        if args.output == live_output or live_output in args.output.parents:
            raise ValueError("モックには本番とは別の出力先を指定してください")
        town = verify_spec(spec, frozen=False)
    run_batch(args, spec, prereg_hash, town, episode=True)
