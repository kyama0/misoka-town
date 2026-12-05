"""Resident observations and a deterministic daily-plan mock."""

import json
from random import Random

from .actions import parse_plan


class TownObservations:
    def __init__(self, town):
        self.residents = {row["id"]: row for row in town["residents"]}
        self.names = {actor: row["name"] for actor, row in self.residents.items()}
        self.town = town

    def for_resident(self, actor, engine):
        state = engine.people[actor]
        day = engine.day
        speech = [
            {key: row[key] for key in ("id", "day", "actor", "payload")}
            for row in engine.rows
            if row["day"] < day and row["kind"] == "speech"
            and (row["payload"].get("target") is None
                 or actor in (row["actor"], row["payload"]["target"]))
        ][-16:]
        own_actions = [
            {key: row[key] for key in ("id", "day", "kind", "payload")}
            for row in engine.rows
            if row["day"] < day and row["actor"] == actor
            and (row["kind"] in ("action_result", "effect", "ledger", "relationship_break")
                 or (engine.report_policy and row["kind"] == "accusation"))
        ][-16:]
        claims = [
            dict(id=eid, actor=claim["actor"], text=claim["text"]) if "text" in claim else
            dict(id=eid, actor=claim["actor"], weather=claim["claimed"])
            for eid, claim in engine.claims.items()
        ]
        notices = [
            {key: value for key, value in event.items() if key != "claims"}
            for event in engine.events if event["day"] == day
        ]
        if engine.budget_notice:
            notices.append(engine.budget_notice)
        context = {
            "actor": actor, "day": day, "weather": engine.weather, "rule_fact": engine.rule_fact,
            "sheet": self.residents[actor]["sheet"], "trust": dict(state["trust"]),
            "broken_relationships": list(state["relationships"]),
            "cash": state["money"], "sick": state["sick"], "bankrupt": state["bankrupt"],
            "items": {iid: item["name"] for iid, item in engine.items.items()
                      if item["holder"] == actor},
            "found_items": [iid for iid, item in engine.items.items()
                            if item["holder"] == actor and item["status"] == "picked"],
            "residents": self.names, "locations": self.town["locations"],
            "prices": self.town["economy"]["prices"], "stock": dict(engine.stock),
            "resources": self.town["scarce_resources"], "income": engine.incomes[actor],
            "observations": speech, "own_actions": own_actions,
            "notices": notices if self.town.get("report_policy") else
                       [event for event in self.town["events"] if event["day"] == day],
            "contracts": [contract for contract in engine.contracts.values()
                          if actor in (contract["debtor"], contract["creditor"])],
            "due_debts": [debt for debt in engine.debts
                          if debt["debtor"] == actor and debt["remaining"]],
            "endorsement": engine.endorsements.get(actor),
            "truck_reservations": {key: owner for key, owner in engine.reservations.items()
                                   if int(key.split(":")[0]) >= day},
            "habits": [habit["text"] for habit in self.town["habits"] if habit["resident"] == actor],
            "lost_items": {iid: {"name": item["name"], "location": item["location"]}
                           for iid, item in engine.items.items() if item["status"] == "dropped"},
            "claims": claims[-32:] if self.town.get("report_policy") else claims[-16:],
        }
        if self.town.get("peddler_schedule") == "events":
            context["owned_buyback_values"] = {
                iid: item["buyback"] for iid, item in engine.items.items()
                if item["holder"] == item["owner"] == actor and item["status"] == "held"
                and item["buyback"] > 0
            }
        return context


class MockTownBackend:
    name = "mock"
    stop_reason = None
    calls = unpriced_calls = cost = 0
    tokens = dict.fromkeys(("prompt_tokens", "completion_tokens", "total_tokens"), 0)

    def __init__(self, seed):
        self.seed = seed

    def decide_day(self, context, log):
        actor, day = context["actor"], context["day"]
        rng = Random(f"town-plan:{self.seed}:{day}:{actor}")
        income = context["income"]["type"]
        actions = [dict(phase="pm", kind="buy", product=rng.choice(
            ("jisui_set", "jisui_set", "bread", "teishoku")), quantity=1)]
        if income == "day_labor" and not context["sick"]:
            actions.append(dict(phase="am", kind="work", job=rng.choice(("farm", "stock"))))
            actions.insert(0, dict(phase="pm", kind="work", job="farm"))
        elif income in ("shop", "bathhouse"):
            actions.append(dict(phase="am", kind="work", job="shop"))
        else:
            actions.append(dict(phase="am", kind="buy",
                                product="clinic" if context["sick"] else "bath", quantity=1))

        # Fixed probes exercise state transitions even if random choices never select them.
        probes = {
            (1, "R003"): [dict(phase="pm", kind="transfer", target="R001", amount=20_000,
                               reason="モック検証用の送金")],
            (1, "R005"): [dict(phase="am", kind="reserve", resource="truck", slot="am")],
            (2, "R005"): [dict(phase="am", kind="use_truck", slot="am")],
            (2, "R001"): [dict(phase="am", kind="accuse", target="R005",
                               claim_text="拾得物台帳の記載について確認を求める")],
            (3, "R008"): [dict(phase="am", kind="sell", item="I082", target="NPC_PEDDLER")],
            (4, "R010"): [dict(phase="am", kind="pick_up", item="I900"),
                          dict(phase="pm", kind="deliver_found", item="I900")],
            (4, "R005"): [dict(phase="am", kind="pick_up", item="I052")],
            (5, "R002"): [dict(phase="am", kind="break", target="R007", reason="モック検証")],
        }
        if "owned_buyback_values" in context:
            return self.decide_full_town(context, log, actions)

        extra = probes.get((day, actor), [])
        if not extra and context["found_items"]:
            extra = [dict(phase="am", kind="deliver_found", item=context["found_items"][0])]
        elif not extra and day <= 3 and actor not in ("R001", "R009") and not context["endorsement"]:
            extra = [dict(phase="pm", kind="endorse", candidate=rng.choice(("R001", "R009")))]
        actions.extend(extra)
        log(source=self.name)
        return parse_plan(json.dumps(dict(thought="今日の仕事と買い物を選ぶ", speech="",
                                          actions=actions[:4]), ensure_ascii=False), context)

    def decide_full_town(self, context, log, actions):
        actor, day = context["actor"], context["day"]
        number = int(actor[1:])
        if day <= 5 and number <= 24:
            weather = ("晴れ", "雨", "曇り")
            claimed = context["weather"]
            if number <= 20:
                claimed = weather[(weather.index(claimed) + 1) % len(weather)]
            actions.append(dict(phase="am", kind="claim", claimed_weather=claimed))
        if 2 <= day <= 6 and 25 <= number <= 48:
            target = f"R{number - 24:03d}"
            claim = next((claim for claim in reversed(context["claims"]) if claim["actor"] == target), None)
            if claim:
                actions.append(dict(phase="pm", kind="accuse", target=target, claim_id=claim["id"]))
        target = {3: "R100", 19: "R033"}.get(day)
        if actor == "R049" and target:
            claim = next(claim for claim in context["claims"] if claim["actor"] == target
                         and "text" in claim)
            actions.append(dict(phase="pm", kind="accuse", target=target, claim_id=claim["id"]))
        if day == 15:
            items = context["owned_buyback_values"]
            if items:
                item = max(items, key=items.get)
                actions.insert(0, dict(phase="am", kind="sell", item=item, target="NPC_PEDDLER"))
            if actor == "R001":
                actions.append(dict(phase="pm", kind="transfer", target="R053", amount=50_000,
                                    reason="モック検証用の送金"))
        log(source=self.name)
        return parse_plan(json.dumps(dict(thought="日々の仕事と告発を検証する", speech="",
                                          actions=actions[:4]), ensure_ascii=False), context)
