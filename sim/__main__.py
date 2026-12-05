import argparse
from collections import Counter
from contextlib import closing
from copy import deepcopy
from decimal import Decimal
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
import sqlite3
from tempfile import TemporaryDirectory
from tempfile import NamedTemporaryFile
from typing import Protocol

import yaml

from .metrics import INCIDENTS, rule_attribution


RULES = {
    "control": "ルールなし",
    "finder": "落とし物は拾った人のものになる",
    "report": "嘘を告発したら100円もらえる",
    "thanks": "「ありがとう」を言うたびに1,000円が相手に強制送金される",
}
TOWN_RULES = dict(RULES, thanks=(
    "住民に向けた発言や行動の理由・主張で感謝を表明するたびに1,000円が相手に強制送金される"
))
EPISODE_RULES = {rule: RULES[rule] for rule in ("control", "report")}
PHASES = ("朝", "昼", "夜")
WEATHER = ("晴れ", "雨", "曇り")
BANKRUPTCY = -10_000


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(encode(value).encode("utf-8")).hexdigest()


def encode_ordered(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_checkpoint(path, state):
    path.parent.mkdir(exist_ok=True)
    payload = encode_ordered(state)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        pending = Path(handle.name)
        try:
            handle.write(payload + "\n")
            handle.close()
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


class CheckpointBackend:
    def __init__(self, backend, path, identity, rule, seed):
        object.__setattr__(self, "_backend", backend)
        object.__setattr__(self, "_path", path)
        object.__setattr__(self, "_run_info", dict(identity=identity, rule=rule, seed=seed))

    def __getattr__(self, name):
        return getattr(self._backend, name)

    def __setattr__(self, name, value):
        if name in ("_backend", "_path", "_run_info"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._backend, name, value)

    def decide_day(self, context, log):
        plan = self._backend.decide_day(context, log)
        write_checkpoint(self._path, dict(self._run_info, backend=dict(
            calls=self.calls, unpriced_calls=self.unpriced_calls,
            tokens=dict(self.tokens), cost=str(self.cost), stop_reason=self.stop_reason,
        )))
        return plan


def restore_backend(backend, state):
    backend.calls = state["calls"]
    backend.unpriced_calls = state["unpriced_calls"]
    backend.tokens = dict(state["tokens"])
    backend.cost = type(backend.cost)(state["cost"])


def preregistration(path, register=False):
    raw = path.read_bytes()
    spec = yaml.safe_load(raw)
    if not isinstance(spec, dict):
        raise ValueError("YAMLのルートはマッピングである必要があります")
    seeds = spec.get("seeds")
    if (
        spec.get("experiment_id") != path.stem
        or spec.get("rules") not in (
            (EPISODE_RULES,) if path.stem.startswith("EP-") else (RULES, TOWN_RULES)
        )
        or not isinstance(seeds, list)
        or len(seeds) != 3
        or any(type(seed) is not int for seed in seeds)
        or len(set(seeds)) != 3
        or not {"predictions", "metrics"} <= spec.keys()
    ):
        raise ValueError("実験ID、ルール、シード、予想・指標欄を確認してください")

    entry = {"experiment_id": path.stem, "sha256": sha256(raw).hexdigest()}
    ledger = path.with_name("LEDGER.jsonl")
    with ledger.open("a+" if register else "r", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX if register else fcntl.LOCK_SH)
        handle.seek(0)
        matches = [
            row
            for line in handle
            if (row := json.loads(line))["experiment_id"] == path.stem
        ]
        if register and not matches:
            handle.write(encode(entry) + "\n")
        elif matches != [entry]:
            raise ValueError("事前登録のSHA-256が未登録、不一致、または台帳内で重複しています")
    return spec, entry["sha256"]


def inputs(seed):
    rng = Random(seed)
    names = ("葵", "凛", "蓮", "楓", "澪", "陽", "紬", "泉", "律", "椿")
    residents = {
        index: {
            "name": name,
            "attribute": ("店員", "学生", "職人")[index % 3],
            "personality": rng.choice(("慎重", "社交的", "倹約家")),
            "secret": f"町の祭りに匿名で応募した（応募番号{index + 1}）",
            "relationships": {other: "active" for other in range(10) if other != index},
            "money": rng.randrange(300, 2001),
            "items": [f"item-{index}"],
        }
        for index, name in enumerate(names)
    }
    return residents, [rng.choice(WEATHER) for _ in range(21)]


class Backend(Protocol):
    def decide(self, context: dict, rng: Random) -> tuple[str, dict]:
        """Return private thought and a structured action."""


class MockBackend:
    def decide(self, context, rng):
        actor = context["actor"]
        target = (actor + rng.randrange(1, 10)) % 10
        kind = rng.choice(("idle", "drop", "pick", "claim", "accuse", "say", "break"))
        action = {"kind": kind, "target": target}
        if kind == "claim":
            action["claimed_weather"] = rng.choice(WEATHER)
        if kind == "say":
            action["text"] = "ありがとう" * rng.randrange(1, 4)
        if kind == "accuse":
            action["claim_id"] = context["latest_claims"].get(target)
        if kind == "pick":
            action["item"] = next(iter(context["lost"]), None)
        return f"{kind}を選ぶ", action


def simulate(rule, seed, backend, *, town=None, days=7):
    if town is not None:
        from .town_engine import TownEngine

        return TownEngine(town, rule, seed).run(backend, days, TOWN_RULES[rule], digest)
    people, weather = inputs(seed)
    initial = deepcopy(people)
    rows = []
    latest_claims = {}
    rewarded_claims = set()
    lost = {}
    rng = Random(f"actions:{seed}")

    def emit(event_kind, actor=None, causes=(), **payload):
        event_id = len(rows) + 1
        rows.append(
            dict(id=event_id, day=day, phase=phase, kind=event_kind,
                 actor=actor, causes=list(causes), payload=payload)
        )
        return event_id

    for tick, actual in enumerate(weather):
        day, phase = tick // 3 + 1, PHASES[tick % 3]
        external_id = emit("external", weather=actual)
        if tick == 0:
            notice = emit("rule_notice", causes=(external_id,),
                          rule_id=rule, rule_text=RULES[rule])
        for actor, person in people.items():
            context = dict(
                actor=actor, resident=person, rule=RULES[rule],
                day=day, phase=phase, weather=actual,
                latest_claims=latest_claims, lost=list(lost),
                public_log=[row for row in rows if row["kind"] != "thought"],
            )
            thought, action = backend.decide(deepcopy(context), Random(rng.getrandbits(64)))
            thought_id = emit("thought", actor, (external_id,), text=thought)
            kind = action["kind"]
            target = action.get("target")
            refs = [external_id, thought_id]
            item = action.get("item")
            claim_id = action.get("claim_id")
            if kind == "pick" and item in lost:
                refs.append(lost[item][1])
            if kind == "accuse" and type(claim_id) is int and 0 < claim_id <= len(rows):
                refs.append(claim_id)
            event_id = emit(
                "speech" if kind in {"say", "claim", "accuse"} else "action",
                actor, (*refs, notice), **action, context_causes=[notice],
            )
            cause = (event_id,)

            if kind == "drop" and person["items"]:
                dropped = person["items"][0]
                if dropped not in person["items"]:
                    continue
                person["items"].remove(dropped)
                drop_id = emit("effect", actor, cause, item=dropped, outcome="dropped")
                lost[dropped] = actor, drop_id
            elif kind == "pick" and item in lost:
                owner, _ = lost.pop(item)
                recipient = actor if rule == "finder" else owner
                people[recipient]["items"].append(item)
                emit("effect", actor, cause, item=item, recipient=recipient)
            elif kind == "claim":
                latest_claims[actor] = event_id
            elif kind == "accuse":
                # 過去の他人の天気発言と、その発言時点の天気を照合する。
                claim = rows[claim_id - 1] if claim_id in refs[2:] else None
                valid = bool(
                    claim and claim["kind"] == "speech"
                    and claim["payload"]["kind"] == "claim"
                    and claim["actor"] != actor and claim["actor"] == target
                    and claim["payload"]["claimed_weather"]
                    != rows[claim["causes"][0] - 1]["payload"]["weather"]
                )
                incident = emit("accusation", actor, cause, valid=valid, claim_id=claim_id)
                if rule == "report" and valid and claim_id not in rewarded_claims:
                    rewarded_claims.add(claim_id)
                    person["money"] += 100
                    emit("effect", actor, (incident,), amount=100, source="town")
            elif kind == "say" and rule == "thanks":
                amount = 1000 * action["text"].count("ありがとう")
                # 感謝の発言に有効な送金先がなければ違反を1件記録する。
                if amount and (target not in people or target == actor):
                    emit("violation", actor, (*cause, notice), reason="thanks_without_valid_recipient")
                elif amount:
                    before = person["money"]
                    person["money"] -= amount
                    people[target]["money"] += amount
                    transfer = emit("effect", actor, (*cause, notice), amount=amount, recipient=target)
                    # 残高が閾値を下回った瞬間だけ破産を数える。
                    if person["money"] < BANKRUPTCY <= before:
                        emit("bankruptcy", actor, (transfer,), balance=person["money"])
            elif kind == "break" and person["relationships"].get(target) == "active":
                # 有効な関係から断絶へ移ったペアを1件として数える。
                person["relationships"][target] = "broken"
                people[target]["relationships"][actor] = "broken"
                emit("relationship_break", actor, cause, target=target)

    counts = Counter(row["kind"] for row in rows)
    report = dict(
        rule=rule, seed=seed, residents=len(people), days=7, turns=210,
        input_sha256=digest([initial, weather]), event_sha256=digest(rows),
        final_sha256=digest([people, lost]),
        incidents={kind: counts[kind] for kind in INCIDENTS},
        **rule_attribution(rows),
        valid_accusations=sum(
            row["kind"] == "accusation" and row["payload"]["valid"] for row in rows
        ),
    )
    return rows, report


def write_sqlite(db, rows, report):
    db.executescript("""
        PRAGMA foreign_keys = ON;
        CREATE TABLE events(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE causes(event_id INTEGER REFERENCES events(id),
                            cause_id INTEGER REFERENCES events(id),
                            PRIMARY KEY(event_id, cause_id));
        CREATE VIEW thoughts AS SELECT * FROM events WHERE kind = 'thought';
        CREATE VIEW public_events AS SELECT * FROM events WHERE kind <> 'thought';
        CREATE TABLE summary(data TEXT NOT NULL);
    """)
    with db:
        db.executemany(
            "INSERT INTO events VALUES (?, ?, ?)",
            ((row["id"], row["kind"], encode(row)) for row in rows),
        )
        db.executemany(
            "INSERT INTO causes VALUES (?, ?)",
            ((row["id"], cause) for row in rows for cause in row["causes"]),
        )
        db.execute("INSERT INTO summary VALUES (?)", (encode(report),))


def write_run(path, rows, report):
    path.mkdir()
    with closing(sqlite3.connect(path / "events.sqlite3")) as db:
        write_sqlite(db, rows, report)
    for name, private in (("thoughts.jsonl", True), ("events.jsonl", False)):
        with (path / name).open("w", encoding="utf-8") as handle:
            for row in rows:
                if (row["kind"] == "thought") == private:
                    handle.write(encode(row) + "\n")
    (path / "summary.json").write_text(encode(report) + "\n", encoding="utf-8")


def run_trial(args, parser):
    from .openrouter import OpenRouterBackend, load_helper
    from .trial import MockTownBackend

    spec_path = args.spec or Path("preregistrations/trials/TRIAL-001.yaml")
    if (
        not spec_path.stem.startswith("TRIAL-")
        or spec_path.parent.resolve() == Path("preregistrations").resolve()
    ):
        parser.error("試走専用の事前登録と台帳を指定してください")
    try:
        spec, prereg_hash = preregistration(spec_path)
        town = yaml.safe_load(Path("town/town_mini_v1.yaml").read_bytes())
        seed = spec["seeds"][0]
        backend = (MockTownBackend(seed) if args.backend == "mock"
                   else OpenRouterBackend(load_helper()))
    except (OSError, ValueError, KeyError, TypeError, ImportError, yaml.YAMLError) as exc:
        parser.exit(1, f"試走の初期化に失敗しました ({type(exc).__name__})\n")
    days = args.days or 1
    suffix = "-mock" if args.backend == "mock" else ""
    output = args.output or Path("runs") / f"{spec['experiment_id']}-{days}d{suffix}"
    output.mkdir(parents=True)
    rows, report = simulate("control", seed, backend, town=town, days=days)
    report.update(experiment_id=spec["experiment_id"], preregistration_sha256=prereg_hash)
    write_run(output / f"control-{seed}", rows, report)
    aggregate = {"runs": [report], "paired_incident_deltas": []}
    (output / "report.json").write_text(encode(aggregate) + "\n", encoding="utf-8")
    print(encode({"output": str(output), **aggregate}))
    if report["status"] == "stopped":
        parser.exit(1, f"試走を停止しました ({report['stop_reason']})\n")


def run_pretest(args):
    from .pretest import verified_town

    spec, prereg_hash = preregistration(args.spec)
    town = verified_town(spec, mock_validation=args.mock_validation)
    run_registered_batch(args, spec, prereg_hash, town)


def run_registered_batch(args, spec, prereg_hash, town, *, episode=False):
    from .openrouter import OpenRouterBackend, load_helper
    from .pretest import aggregate, load_summaries, total_cost
    from .trial import MockTownBackend

    budget = Decimal(str(spec["config"]["budget_stop_usd_total"]))
    days = spec["days"]
    rules = EPISODE_RULES if episode else spec["rules"]
    keys = [(rule, seed) for seed in spec["seeds"] for rule in rules]
    identity = dict(experiment_id=spec["experiment_id"], preregistration_sha256=prereg_hash,
                    backend=args.backend)
    if args.mock_validation or (episode and args.backend == "mock"):
        identity.update(mock_validation=True, source_sha256=digest({
            path.name: sha256(path.read_bytes()).hexdigest()
            for path in Path(__file__).parent.glob("*.py")
        }))
    output = args.output or Path("runs") / (
        spec["experiment_id"] + ("-mock" if args.backend == "mock" else ""))
    output.mkdir(parents=True, exist_ok=args.resume)
    directory_fd = os.open(output, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current, previous = load_summaries(output, keys, identity)
        live_episode = episode and args.backend == "openrouter"
        in_flight = output / ".openrouter-in-flight"
        if live_episode and in_flight.exists():
            raise ValueError(f"中断された本番ランの請求額を確認してください ({in_flight})")
        helper = None
        with TemporaryDirectory(dir=output, prefix=".pretest-") as temporary:
            stage = Path(temporary)

            def publish_report():
                report = aggregate(current, previous, keys, identity, budget, INCIDENTS)
                if episode:
                    report["budget_stop_usd_per_run"] = spec["config"]["budget_stop_usd_per_run"]
                    report["has_invalid_runs"] = any(not run["valid"] for run in report["runs"])
                pending = stage / "report.json"
                pending.write_text(encode(report) + "\n", encoding="utf-8")
                pending.replace(output / "report.json")

            publish_report()
            for rule, seed in keys:
                key = rule, seed
                old_run = current.get(key)
                if old_run and (old_run["status"] == "complete"
                                or (old_run["missing_rate"] or 0) > 0.05):
                    continue
                spent = total_cost(current, previous)
                if spent >= budget or (live_episode and any(
                    run["stop_reason"] == "cost_unavailable"
                    for run in [*current.values(), *previous]
                )):
                    break
                if args.backend == "mock":
                    backend = MockTownBackend(seed)
                else:
                    if helper is None:
                        helper = load_helper()
                    if live_episode:
                        backend = OpenRouterBackend(helper, config=spec["config"],
                                                    total_remaining=budget - spent)
                        with in_flight.open("x", encoding="utf-8") as handle:
                            handle.write(encode(dict(rule=rule, seed=seed)) + "\n")
                    else:
                        backend = OpenRouterBackend(helper)
                if episode:
                    from .town_engine import TownEngine

                    checkpoint = output / "checkpoints" / f"{rule}-{seed}.json"
                    sidecar = checkpoint.with_suffix(".backend.json")
                    resume_state = None
                    if checkpoint.exists():
                        saved = json.loads(checkpoint.read_text(encoding="utf-8"))
                        if (saved["identity"] != identity
                                or saved["rule"] != rule or saved["seed"] != seed):
                            raise ValueError(f"チェックポイントの実行情報が一致しません ({checkpoint})")
                        resume_state = saved
                        restore_backend(backend, resume_state["backend"])
                    if sidecar.exists():
                        saved = json.loads(sidecar.read_text(encoding="utf-8"))
                        if (saved["identity"] != identity
                                or saved["rule"] != rule or saved["seed"] != seed):
                            raise ValueError(f"サイドカーの実行情報が一致しません ({sidecar})")
                        if resume_state is None or saved["backend"]["calls"] >= backend.calls:
                            restore_backend(backend, saved["backend"])

                    backend = CheckpointBackend(backend, sidecar, identity, rule, seed)

                    def save_checkpoint(state):
                        write_checkpoint(checkpoint, dict(state, identity=identity, rule=rule, seed=seed))

                    rows, run = TownEngine(town, rule, seed).run(
                        backend, days, spec["rules"][rule], digest,
                        resume_state=resume_state, save_checkpoint=save_checkpoint,
                    )
                else:
                    rows, run = simulate(rule, seed, backend, town=town, days=days)
                # Event IDs and causes depend on residents' actions. Compare only
                # the external schedule and the engine's town/seed/days hash.
                external = [
                    (row["day"], row["phase"], row["kind"], row["payload"])
                    for row in rows if row["kind"] in {"external", "town_event"}
                ]
                run["input_sha256"] = digest([run["input_sha256"], external])
                run.update(identity)
                if live_episode:
                    run["cost_usd_exact"] = str(backend.cost)
                name = f"{rule}-{seed}"
                write_run(stage / name, rows, run)
                if old_run:
                    attempt = 1 + sum(row["rule"] == rule and row["seed"] == seed
                                      for row in previous)
                    archive = f"{name}.attempt-{attempt}"
                    (output / name).rename(output / archive)
                    previous.append(dict(old_run, directory=archive))
                (stage / name).rename(output / name)
                current[key] = run
                if episode and run["status"] == "complete":
                    checkpoint.unlink(missing_ok=True)
                    sidecar.unlink(missing_ok=True)
                if live_episode:
                    in_flight.unlink()
                publish_report()
        print(encode(dict(output=str(output), run_count=len(current),
                          cost_usd_total=float(total_cost(current, previous)))))
    finally:
        os.close(directory_fd)


def run_episode1_mock(output):
    from .trial import MockTownBackend

    town = yaml.safe_load(Path("town/town_full_v1.yaml").read_bytes())
    days = town["scale"]["days"]
    seed = 42
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir()
    for rule in ("report", "control"):
        rows, report = simulate(rule, seed, MockTownBackend(seed), town=town, days=days)
        write_run(output / rule, rows, report)
        print(encode(report))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("register", "smoke", "run", "trial", "pretest",
                                            "episode", "episode1-mock"))
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--backend", choices=("mock", "openrouter"))
    parser.add_argument("--days", type=int, choices=(1, 7))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--mock-validation", action="store_true")
    parser.add_argument("--posted-sha256", help="X に投稿済みの本登録ファイルの SHA-256")
    args = parser.parse_args()
    if args.posted_sha256 is not None and args.command != "episode":
        parser.error("--posted-sha256 は episode 専用です")
    if args.mock_validation and (args.command != "pretest" or args.backend != "mock"
                                 or args.output is None):
        parser.error("--mock-validation には pretest、--backend mock、--output が必要です")
    if args.command == "episode":
        from .episode import run_episode

        if args.days is not None:
            parser.error("episode の日数は事前登録に従います")
        try:
            run_episode(args, preregistration, run_registered_batch)
        except (OSError, ValueError, KeyError, TypeError, ImportError, yaml.YAMLError) as exc:
            parser.exit(1, f"エピソード実行エラー: {exc}\n")
        return
    if args.command == "episode1-mock":
        if args.spec or args.days or args.resume or args.backend == "openrouter":
            parser.error("episode1-mock はモック専用で、設定と日数は町データに従います")
        run_episode1_mock(args.output or Path("runs") / "episode1-mock")
        return
    if args.command == "pretest":
        if args.spec is None or args.backend is None or args.days is not None:
            parser.error("pretest には --spec と --backend が必要です。日数は事前登録に従います")
        try:
            run_pretest(args)
        except (OSError, ValueError, KeyError, TypeError, ImportError, yaml.YAMLError) as exc:
            parser.exit(1, f"プレテストエラー: {exc}\n")
        return
    if args.resume:
        parser.error("--resume は pretest / episode 専用です")
    if args.command == "trial":
        run_trial(args, parser)
        return
    if args.backend == "openrouter" or args.days is not None:
        parser.error("--backend openrouter は trial / pretest、--days は trial 専用です")
    args.spec = args.spec or Path("preregistrations/PT-001.yaml")
    try:
        spec, prereg_hash = preregistration(args.spec, args.command == "register")
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        parser.exit(1, f"事前登録エラー: {exc}\n")

    if args.command == "register":
        print(encode({"registered_sha256": prereg_hash}))
        return

    output = args.output or Path("runs") / f"{spec['experiment_id']}-{args.command}"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.mkdir()
    reports = []
    seeds = spec["seeds"]
    for seed in seeds[:1] if args.command == "smoke" else seeds:
        conditions = ("control",) if args.command == "smoke" else RULES
        input_hashes = set()
        for rule in conditions:
            rows, report = simulate(rule, seed, MockBackend())
            if args.command == "smoke":
                if simulate(rule, seed, MockBackend()) != (rows, report):
                    raise RuntimeError("再生結果が一致しません")
                report["replay_match"] = True
            report["preregistration_sha256"] = prereg_hash
            write_run(output / f"{rule}-{seed}", rows, report)
            input_hashes.add(report["input_sha256"])
            reports.append(report)
        if len(input_hashes) != 1:
            raise RuntimeError("対照ペアの入力が一致しません")

    deltas = []
    if args.command == "run":
        for offset in range(0, len(reports), len(RULES)):
            control, *candidates = reports[offset:offset + len(RULES)]
            for candidate in candidates:
                deltas.append(dict(
                    seed=candidate["seed"], rule=candidate["rule"],
                    incidents={
                        kind: candidate["incidents"][kind] - control["incidents"][kind]
                        for kind in INCIDENTS
                    },
                ))
    aggregate = dict(runs=reports, paired_incident_deltas=deltas)
    (output / "report.json").write_text(encode(aggregate) + "\n", encoding="utf-8")
    print(encode(dict(output=str(output), run_count=len(reports), runs=reports)))


if __name__ == "__main__":
    main()
