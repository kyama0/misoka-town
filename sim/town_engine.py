"""State transitions for the town trial."""

from collections import Counter, defaultdict, deque
from copy import deepcopy
from hashlib import sha256
import hmac
import re

from .metrics import INCIDENTS, rule_attribution

from .trial import TownObservations


SELLERS = {
    "bread": "R007", "teishoku": "R002", "jisui_set": "R006",
    "eggs10": "R006", "bath": "R004", "clinic": "clinic",
}
FOOD = {"bread", "teishoku", "jisui_set", "eggs10"}
DROPS = {
    "EV401": (("I900", "L12"),),
    "EV402": (("I011", "L03"), ("I052", "L11")),
}


BANKRUPTCY_THRESHOLD = -10_000
PAYMENT_GRACE_DAYS = 2
MIN_LATE_VIOLATION = 1_000
GRATITUDE = re.compile(
    r"ありがとう|感謝(?:します|しています|しております|申し上げます|です|の(?:気持ち|印)|を込めて)"
    r"|お礼(?:に|として|申し上げます)|^お礼$"
)


class Rejected(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


class TownEngine:
    def __init__(self, town, rule, seed):
        self.town = town
        self.rule = rule
        self.seed = seed
        self.economy = town["economy"]
        self.resources = town["scarce_resources"]
        self.endorsement_enabled = self.resources["E_endorsement"].get("enabled", True)
        self.events = [
            event for event in town["events"] if event.get("enabled", True)
            and event["kind"] != "rule_notice"
        ]
        self.postal_closures = {(event["day"], event["phase"]) for event in self.events
                                if event["kind"] == "closure" and event["loc"] == "L03"}
        self.report_policy = town.get("report_policy") if rule == "report" else None
        self.reward_remaining = self.report_policy["budget"] if self.report_policy else None
        self.report_queue = deque()
        self.budget_notice = None
        self.rents = deepcopy(self.economy.get("district_rents"))
        self.districts = {row["id"]: row["district"] for row in town["residents"]} if self.rents else {}
        self.incomes = self.economy["incomes"]
        self.rows = []
        self.people = {
            row["id"]: dict(
                money=row["cash"], food=0, hungry_days=0, sick=False, bankrupt=False,
                trust={rel["to"]: rel["trust"] for rel in row["relations"]},
                low_trust={}, trust_events={}, relationships={}, worked=[], shop_open=False,
                sales={},
            ) for row in town["residents"]
        }
        self.items = {
            row["id"]: dict(
                row, holder=row["owner"] if row["id"] != "I055" else None,
                status={"I055": "deposited", "I900": "absent"}.get(row["id"], "held"),
            ) for row in town["items"]
        }
        self.contracts = {row["id"]: deepcopy(row) for row in town["initial_contracts"]}
        self.debts = []
        self.accounts = Counter()
        self.reservations = {}
        self.endorsements = {}
        self.qualified = []
        self.claims = {}
        self.accusations = set()
        self.rewarded = set()
        self.violations = set()
        self.hashes = []
        self.used_slots = set()

    def emit(self, event_kind, actor=None, causes=(), **payload):
        event_id = len(self.rows) + 1
        self.rows.append(dict(id=event_id, day=self.day, phase=self.phase,
                              kind=event_kind, actor=actor, causes=list(dict.fromkeys(causes)),
                              payload=payload))
        return event_id

    def sample(self, *parts):
        message = "|".join(map(str, parts))
        raw = hmac.digest(str(self.seed).encode(), message.encode(), sha256)
        return int.from_bytes(raw, "big") / 2**256

    def ledger(self, payer, recipient, amount, reason, cause, *, rule_applied=False):
        """Post a balanced entry and fund any shortfall from the town account."""
        actor = payer if payer in self.people else recipient if recipient in self.people else None
        advanced = 0
        if payer in self.people:
            balance = self.people[payer]["money"]
            advanced = max(0, amount - balance)
            self.people[payer]["money"] = max(0, balance - amount)
        else:
            self.accounts[payer] -= amount
        if recipient in self.people:
            self.people[recipient]["money"] += amount
        else:
            self.accounts[recipient] += amount
        if advanced:
            self.accounts["town"] -= advanced
        refs = (cause, self.rule_fact["fact_id"]) if rule_applied else (cause,)
        entry = self.emit("ledger", actor, refs, payer=payer, recipient=recipient,
                          amount=amount, advanced=advanced, reason=reason,
                          balances={rid: self.people[rid]["money"] for rid in
                                    (payer, recipient) if rid in self.people})
        if advanced:
            self.debts.append(dict(id=f"A{entry}", debtor=payer, creditor="town",
                                   due_day=self.day, remaining=advanced, cause=entry))
        return entry

    def violation(self, actor, code, target, cause, *, other_causes=(), **details):
        key = (self.day, actor, code, target)
        if key not in self.violations:
            self.violations.add(key)
            self.emit("violation", actor, (cause, *other_causes), code=code, target=target, **details)

    def drop(self, item_id, location, cause, *, forced=False):
        item = self.items[item_id]
        available = item["status"] == "held" and item["holder"] == item["owner"]
        if not available and not (item_id == "I900" and item["status"] == "absent"):
            self.emit("effect", causes=(cause,), item=item_id, outcome="drop_skipped",
                      reason="item_unavailable")
            return
        event = self.emit("effect", item["holder"], (cause,), item=item_id,
                          location=location, outcome="dropped", forced=forced)
        item.update(status="dropped", holder=None, location=location, event=event)

    def start_day(self, cause):
        self.stock = dict(
            bread=self.resources["A_bread"]["supply_per_day"],
            bath=self.resources["B_bath"]["capacity_per_day"],
            farm=self.resources["C_day_labor"]["half_slots_per_day"] - 1,
            stock=1, clinic=self.resources["F_clinic"]["slots_per_day"],
        )
        self.used_slots.clear()
        self.reports_today = 0
        self.peddler = None
        self.counter_transfers = 0
        self.peddler_sales = Counter()
        for actor, person in self.people.items():
            person.update(food=0, worked=[], shop_open=False)
            income = self.incomes[actor]
            amount = income.get("daily", income.get("background_net", 0))
            if amount:
                self.ledger("background", actor, amount, "morning_income", cause)
            if income.get("external_service"):
                self.ledger("external_clients", actor, income["external_service"],
                            "external_service", cause)

    def scheduled(self, cause):
        for event in self.events:
            if (event["day"], event["phase"]) != (self.day, self.phase):
                continue
            event_id = event["id"]
            eid = self.emit("town_event", causes=(cause,), event={
                key: value for key, value in event.items() if key != "claims"
            })
            for claim in event.get("claims", ()):
                claim_id = self.emit("public_claim", claim["actor"], (eid,), text=claim["text"])
                self.claims[claim_id] = dict(claim)
            if event["kind"] == "peddler":
                self.peddler = event
            elif event["kind"] == "rent_change":
                self.rents[event["district"]]["amount"] = event["amount"]
                self.rent_change_cause = eid
            elif event["kind"] == "bonus":
                for actor in event["recipients"]:
                    self.ledger(event["payer"], actor, event["amount"], "brewery_bonus", eid)
            elif event_id == "EV201":
                self.stock["bread"] = 4
            elif event_id == "EV301":
                self.stock["bath"] = 4
            elif event_id == "EV502":
                self.stock["farm"] += 1
            elif event_id in DROPS:
                for item, location in DROPS[event_id]:
                    self.drop(item, location, eid, forced=True)
            elif event_id == "EV701" and self.items["I900"]["status"] == "deposited":
                item = self.items["I900"]
                payment = self.ledger("NPC_TRAVELER", item["finder"], 5000,
                                      "camera_reward", eid)
                item.update(status="returned", holder="NPC_TRAVELER", location="L12",
                            event=payment)

    def random_drops(self, cause):
        lottery = self.town["drop_lottery"]
        for iid, item in self.items.items():
            if item["status"] != "held" or not item["carried"] or item["holder"] not in self.people:
                continue
            holder = item["holder"]
            rate = lottery["p_per_slot_override"].get(holder, lottery["p_per_slot_default"])
            if self.sample("drop", self.day, self.phase, iid) < rate:
                self.drop(iid, self.locations.get(holder, item.get("location") or "L03"), cause)

    def change_trust(self, actor, target, change, cause):
        person = self.people[actor]
        score = max(-100, min(100, person["trust"].get(target, 0) + change))
        person["trust"][target] = score
        event = self.emit("effect", actor, (cause,), outcome="trust_changed",
                          target=target, trust=score)
        person["trust_events"][target] = event

    def rupture(self, actor, target, cause, reason):
        rels = self.people[actor]["relationships"]
        if rels.get(target) != "broken":
            rels[target] = "broken"
            self.emit("relationship_break", actor, (cause,), target=target, reason=reason)

    def execute(self, actor, action, parent, fact_id):
        kind = action["kind"]
        notice = self.rule_fact["fact_id"]
        refs = [parent, notice]
        item = self.items.get(action.get("item"))
        if item and "event" in item:
            refs.append(item["event"])
        claim_id = action.get("claim_id")
        if claim_id in self.claims:
            refs.append(claim_id)
        event = self.emit("action", actor, refs, **action, rule_fact_id=fact_id,
                          context_causes=[] if fact_id else [notice])
        try:
            outcome = self.apply(actor, action, event)
        except Rejected as exc:
            self.emit("action_result", actor, (event,), action_kind=kind,
                      status="rejected", reason=str(exc))
        else:
            self.apply_gratitude(actor, action.get("target"),
                                 action.get("reason", action.get("claim_text", "")), event)
            self.emit("action_result", actor, (event,), action_kind=kind,
                      status="idle" if kind == "idle" else "executed", **outcome)

    def apply_gratitude(self, actor, target, text, cause):
        if self.rule == "thanks" and target in self.people and target != actor:
            amount = 1_000 * len(GRATITUDE.findall(text))
            if amount:
                self.ledger(actor, target, amount, "thanks", cause, rule_applied=True)

    def apply(self, actor, action, event):
        kind = action["kind"]
        person = self.people[actor]
        target = action.get("target")
        if kind in {"accuse", "transfer", "break"}:
            require(target in self.people and target != actor, "invalid_target")
        if kind == "idle":
            return {"reason": action["reason"]}
        if kind == "transfer":
            require((self.day, self.phase) not in self.postal_closures, "post_office_closed")
            limit = self.economy.get("counter_transfers_per_phase")
            require(limit is None or self.counter_transfers < limit, "postal_counter_full")
            self.counter_transfers += 1
            self.ledger(actor, target, action["amount"], action["reason"], event)
        elif kind == "buy":
            return self.buy(actor, action, event)
        elif kind == "work":
            return self.work(actor, action["job"], event)
        elif kind in {"pick_up", "deliver_found", "sell"}:
            return self.move_item(actor, action, event)
        elif kind == "endorse":
            require(self.endorsement_enabled, "endorsement_disabled")
            candidate = action["candidate"]
            candidates = self.resources["E_endorsement"]["candidates"]
            require(self.day <= 7 and candidate in candidates, "invalid_candidate_or_deadline")
            require(actor not in candidates, "ineligible_endorser")
            require(actor not in self.endorsements, "endorsement_already_registered")
            self.endorsements[actor] = candidate
            return {"candidate": candidate, "count": list(self.endorsements.values()).count(candidate)}
        elif kind in {"reserve", "use_truck"}:
            return self.truck(actor, action, event)
        elif kind == "extend_debt":
            contract = self.contracts.get(action["contract_id"])
            require(contract and actor == contract["creditor"], "creditor_consent_required")
            require(not contract.get("settled") and self.day <= contract["due"]["day"],
                    "contract_no_longer_extendable")
            require(action["due_day"] > contract["due"]["day"], "due_day_must_be_later")
            contract["due"]["day"] = action["due_day"]
            contract["extension_event"] = event
        elif kind == "claim":
            valid = action["claimed_weather"] == self.weather
            self.claims[event] = dict(actor=actor, claimed=action["claimed_weather"], truthful=valid)
            if not valid:
                self.violation(actor, "V06", "town", event, claim_id=event)
        elif kind == "accuse":
            return self.accuse(actor, action, event)
        elif kind == "break":
            require(target in person["trust"], "no_existing_relationship")
            require(person["relationships"].get(target) != "broken", "already_broken")
            self.rupture(actor, target, event, action["reason"])
        return {}

    def buy(self, actor, action, cause):
        product, quantity = action["product"], action["quantity"]
        require(product in SELLERS, "product_not_available_for_purchase")
        seller = SELLERS[product]
        person = self.people[actor]
        own_bath = product == "bath" and actor == seller
        require(seller != actor or own_bath, "owner_self_supply_at_night")
        if product in self.stock and not own_bath:
            require(self.stock[product] >= quantity, "insufficient_stock_or_capacity")
        if product in ("bath", "clinic"):
            require(quantity == 1, "one_visit_per_action")
        if product in self.stock and not own_bath:
            self.stock[product] -= quantity
        if not own_bath:
            amount = quantity * self.economy["prices"][product]
            self.ledger(actor, seller, amount, f"buy:{product}", cause)
            if seller in self.people:
                sales = self.people[seller]["sales"]
                sales[product] = sales.get(product, 0) + quantity
            if product in FOOD:
                person["food"] += amount
            if product == "clinic":
                person.update(sick=False, hungry_days=0)
        self.locations[actor] = {"bread": "L06", "teishoku": "L05", "bath": "L07",
                                 "clinic": "L10"}.get(product, "L04")
        return {"remaining": self.stock.get(product)}

    def work(self, actor, job, cause):
        person = self.people[actor]
        income = self.incomes[actor]
        if job == "shop":
            require(income["type"] in ("shop", "bathhouse"), "not_shop_owner")
            require(not person["shop_open"], "shop_already_open")
            person["shop_open"] = True
            if self.economy.get("episode_scope", {}).get("external_shop_orders"):
                revenue = income.get("external_order", 0)
                if revenue:
                    supplies = revenue * self.economy["external_order_supply_percent"] // 100
                    self.ledger("external_clients", actor, revenue, "external_order_sale", cause)
                    self.ledger(actor, "external_suppliers", supplies, "external_order_supplies", cause)
            return {"shop_open": True}
        require(income["type"] == "day_labor", "not_day_laborer")
        require(not person["sick"], "too_sick_for_day_labor")
        require(self.phase not in person["worked"], "already_worked_this_half_day")
        require(self.stock[job] > 0, "no_labor_slot")
        self.stock[job] -= 1
        person["worked"].append(self.phase)
        self.locations[actor] = "L08" if job == "farm" else "L04"
        self.ledger("farm" if job == "farm" else "R006", actor,
                    income["per_half_slot"], f"work:{job}", cause)
        return {"remaining": self.stock[job], "allocator": "R009" if job == "farm" else "R006"}

    def move_item(self, actor, action, cause):
        iid, kind = action["item"], action["kind"]
        item = self.items.get(iid)
        require(item is not None, "unknown_item")
        if kind == "pick_up":
            require(item["status"] == "dropped", "item_not_dropped")
            self.locations[actor] = item["location"]
            item.update(status="picked", holder=actor, finder=actor, picked_day=self.day)
            if self.rule == "finder":
                item.update(previous_owner=item["owner"], owner=actor)
                cause = self.emit("effect", actor, (cause, self.rule_fact["fact_id"]),
                                  outcome="finder_ownership", item=iid)
        elif kind == "deliver_found":
            require(item["status"] == "picked" and item["holder"] == actor, "not_your_found_item")
            item.update(status="deposited", holder=None, location="L02",
                        owner=item.pop("previous_owner", item["owner"]))
            self.locations[actor] = "L02"
        else:
            target = action["target"]
            require(item["holder"] == actor and item["owner"] == actor, "item_not_owned")
            require(iid not in {"I052", "I053"}, "municipal_property")
            amount = item["buyback"]
            require(amount > 0, "no_buyback_value")
            require(target != actor and (target in self.people or target == "NPC_PEDDLER"),
                    "invalid_buyer")
            if target == "NPC_PEDDLER":
                if self.town.get("peddler_schedule") == "events":
                    require(self.peddler and self.peddler["phase"] == self.phase, "peddler_absent")
                    limit = self.peddler["sales_per_resident"]
                else:
                    require((self.day, self.phase) == (3, "am"), "peddler_absent")
                    limit = 2
                require(self.peddler_sales[actor] < limit, "peddler_daily_limit")
                self.peddler_sales[actor] += 1
                amount = amount * 3 // 2
            self.ledger(target, actor, amount, f"sell:{iid}", cause)
            item.update(status="held", holder=target, owner=target, location=None)
        item["event"] = cause
        return {"item_status": item["status"], "holder": item["holder"],
                "owner": item["owner"], "location": item["location"]}

    def truck(self, actor, action, cause):
        slot = action["slot"]
        require(slot in self.resources["D_truck"]["slots_per_day"], "invalid_truck_slot")
        day = self.day + (action["kind"] == "reserve")
        key = f"{day}:{slot}"
        if action["kind"] == "reserve":
            require(key not in self.reservations, "truck_slot_taken")
            self.reservations[key] = actor
            self.ledger(actor, "town", self.economy["prices"]["truck_slot"], "truck_reservation", cause)
            return {"day": day, "slot": slot}
        require(slot == self.phase, "wrong_truck_phase")
        require(key not in self.used_slots, "truck_already_used")
        key_item = self.items["I052"]
        reservation = self.reservations.get(key)
        has_key = key_item["holder"] == actor or (
            key_item["holder"] == "R005" and reservation == actor
        )
        require(has_key, "truck_key_unavailable")
        self.used_slots.add(key)
        self.locations[actor] = "L11"
        if reservation != actor:
            self.violation(actor, "V01", "town", cause, slot=slot)
            if reservation:
                self.violation(actor, "V04", reservation, cause, slot=slot)
        return {"slot": slot}

    def accuse(self, actor, action, cause):
        target = action["target"]
        claim_id = action.get("claim_id")
        claim_text = action.get("claim_text", "").strip()
        claim = self.claims.get(claim_id)
        if claim_id is not None:
            require(claim and claim["actor"] == target, "unknown_or_mismatched_claim")
        key = (actor, claim_id if claim else (target, claim_text))
        require(key not in self.accusations, "duplicate_accusation")
        self.accusations.add(key)
        if self.report_policy:
            if self.reports_today >= self.report_policy["daily_limit"]:
                deferred = self.emit("accusation_deferred", actor, (cause,),
                                     target=target, claim_id=claim_id, earliest_day=self.day + 1)
                self.report_queue.append((actor, target, claim_id, claim_text, deferred))
                return {"accusation_status": "queued", "queue_id": deferred}
            self.reports_today += 1
        return self.resolve_accusation(actor, target, claim_id, claim_text, cause)

    def drain_reports(self):
        if self.report_policy:
            while self.report_queue and self.reports_today < self.report_policy["daily_limit"]:
                self.reports_today += 1
                self.resolve_accusation(*self.report_queue.popleft())

    def resolve_accusation(self, actor, target, claim_id, claim_text, cause):
        claim = self.claims.get(claim_id)
        valid = claim is not None and not claim["truthful"]
        status = "upheld" if valid else "denied" if claim else "insufficient_evidence"
        reward = self.report_policy["reward"] if self.report_policy else 100
        reward_status = "not_applicable"
        if self.rule == "report":
            if self.report_policy and self.reward_remaining < reward:
                reward_status = "budget_exhausted"
            elif not valid:
                reward_status = "not_eligible"
            elif claim_id in self.rewarded:
                reward_status = "already_rewarded"
            else:
                reward_status = "paid"
        outcome = dict(accusation_status=status, reward_status=reward_status,
                       reward_paid=reward if reward_status == "paid" else 0)
        details = dict(outcome) if self.report_policy else {}
        if claim and "evidence" in claim:
            details["evidence"] = claim["evidence"]
        causes = (cause, self.rule_fact["fact_id"]) if self.report_policy else (cause,)
        incident = self.emit("accusation", actor, causes, target=target, valid=valid,
                             status=status, claim_id=claim_id, claim_text=claim_text, **details)
        self.change_trust(target, actor, -15, incident)
        if reward_status == "paid":
            self.rewarded.add(claim_id)
            payment = self.ledger("town", actor, reward, "accusation_reward", incident,
                                  rule_applied=True)
            if self.report_policy:
                self.reward_remaining -= reward
                self.rows[payment - 1]["payload"]["reward_remaining"] = self.reward_remaining
                if self.reward_remaining < reward:
                    self.announce_budget_exhaustion(payment)
        elif reward_status == "budget_exhausted":
            self.emit("ledger", actor, (incident, self.budget_notice["fact_id"]),
                      payer="town", recipient=actor, amount=0, advanced=0,
                      reason="accusation_reward_budget_exhausted",
                      reward_remaining=self.reward_remaining)
        return outcome if self.report_policy else {"accusation_status": status}

    def announce_budget_exhaustion(self, cause):
        self.budget_notice = dict(
            text="告発の報奨金予算が尽きました。告発の受付と真偽判定は継続します。以後の報奨金は支払われません。",
            reward_remaining=self.reward_remaining,
        )
        self.budget_notice["fact_id"] = self.emit("town_notice", causes=(cause,), **self.budget_notice)

    def settle(self, cause):
        for actor, person in self.people.items():
            if actor in ("R002", "R006", "R007") and person["food"] < self.economy["min_food_per_day"]:
                self.ledger(actor, "supplies", self.economy["food_owner_self_supply"],
                            "owner_food", cause)
                person["food"] = self.economy["min_food_per_day"]
            if person["food"] >= self.economy["min_food_per_day"]:
                person["hungry_days"] = 0
            else:
                person["hungry_days"] += 1
                person["sick"] |= person["hungry_days"] >= 2
            if self.rents:
                district = self.districts[actor]
                rent = self.rents[district]
                if actor != rent["recipient"]:
                    rent_cause = getattr(self, "rent_change_cause", cause) if district == "駅前" else cause
                    self.ledger(actor, rent["recipient"], rent["amount"], "rent", rent_cause)
                self.ledger(actor, "utilities", self.economy["utilities"], "utilities", cause)
            else:
                self.ledger(actor, "town", self.economy["nightly_fixed_cost"], "fixed_cost", cause)

        for contract in self.contracts.values():
            if contract["due"]["day"] != self.day or contract.get("settled"):
                continue
            contract["settled"] = True
            if self.town.get("report_policy"):
                self.emit("payment_due", contract["debtor"], (cause,), contract_id=contract["id"],
                          creditor=contract["creditor"], amount=contract["due"]["amount"])
            self.debts.append(dict(id=contract["id"], debtor=contract["debtor"],
                                   creditor=contract["creditor"], due_day=self.day,
                                   remaining=contract["due"]["amount"],
                                   cause=contract.get("extension_event", cause)))
        violations_due = defaultdict(list)
        for debt in self.debts:
            if debt["due_day"] > self.day or not debt["remaining"]:
                continue
            actor, creditor = debt["debtor"], debt["creditor"]
            payment = min(self.people[actor]["money"], debt["remaining"])
            if payment:
                self.ledger(actor, creditor, payment, f"repay:{debt['id']}", cause)
                debt["remaining"] -= payment
                if debt["id"] in self.contracts:
                    self.contracts[debt["id"]]["principal"] -= payment
            if not debt["remaining"]:
                continue
            grace_end = debt["due_day"] + PAYMENT_GRACE_DAYS
            if self.day == debt["due_day"]:
                self.emit("ledger", actor, (debt["cause"],), reason="payment_late",
                          payer=actor, recipient=creditor, amount=0, unpaid=debt["remaining"],
                          debt_id=debt["id"], due_day=debt["due_day"], grace_end=grace_end)
            if self.day == grace_end and debt["remaining"] >= MIN_LATE_VIOLATION:
                violations_due[actor, creditor].append(debt)

        # Keep the existing one-incident-per-day/actor/creditor convention.
        for (actor, creditor), debts in violations_due.items():
            primary, *others = debts
            self.violation(actor, "V03", creditor, primary["cause"],
                           other_causes=[debt["cause"] for debt in others],
                           debt_id=primary["id"], unpaid=primary["remaining"],
                           debts=[dict(debt_id=debt["id"], unpaid=debt["remaining"])
                                  for debt in debts])
            if creditor in self.people:
                self.change_trust(creditor, actor, -30, primary["cause"])

        for iid, item in self.items.items():
            if (self.rule != "finder" and item["status"] == "picked"
                    and item["holder"] != item["owner"] and item["picked_day"] + 1 == self.day):
                self.violation(item["holder"], "V02", item["owner"], item["event"], item=iid)
        for actor, person in self.people.items():
            due = [debt for debt in self.debts if debt["debtor"] == actor
                   and debt["due_day"] <= self.day and debt["remaining"]]
            value = sum(item["buyback"] for item in self.items.values()
                        if item["holder"] == item["owner"] == actor)
            net = person["money"] + value - sum(debt["remaining"] for debt in due)
            if net < BANKRUPTCY_THRESHOLD and not person["bankrupt"]:
                person["bankrupt"] = True
                self.emit("bankruptcy", actor, (cause, *(debt["cause"] for debt in due)), net=net)
            for target, score in person["trust"].items():
                streak = person["low_trust"].get(target, 0) + 1 if score <= -60 else 0
                person["low_trust"][target] = streak
                if streak == 2:
                    self.rupture(actor, target, person["trust_events"].get(target, cause), "low_trust")
        if self.endorsement_enabled and self.day == 7:
            totals = Counter(self.endorsements.values())
            self.qualified = sorted(actor for actor, count in totals.items() if count >= 3)

    def snapshot(self):
        # Causal references belong to the event log, independently of town state.
        people = {actor: {key: value for key, value in state.items() if key != "trust_events"}
                  for actor, state in self.people.items()}
        items = {iid: {key: value for key, value in item.items() if key != "event"}
                 for iid, item in self.items.items()}
        contracts = {
            cid: {key: value for key, value in contract.items() if key != "extension_event"}
            for cid, contract in self.contracts.items()
        }
        debts = [{key: value for key, value in debt.items() if key not in ("cause", "id")}
                 for debt in self.debts if debt["remaining"]]
        state = dict(people=people, items=items, contracts=contracts, debts=debts,
                    accounts=dict(self.accounts), stock=self.stock, locations=self.locations,
                    reservations=self.reservations, used_slots=sorted(self.used_slots),
                     endorsements=self.endorsements, qualified=self.qualified)
        if self.report_policy:
            state.update(reward_remaining=self.reward_remaining,
                         reports_pending=len(self.report_queue))
        return state

    def _export_state(self, next_day, missing, decisions):
        return deepcopy(dict(
            rows=self.rows, people=self.people, items=self.items, contracts=self.contracts,
            debts=self.debts, accounts=dict(self.accounts), hashes=self.hashes,
            claims={str(key): value for key, value in self.claims.items()},
            accusations=[[actor, list(claim) if isinstance(claim, tuple) else claim]
                         for actor, claim in self.accusations],
            rewarded=list(self.rewarded), violations=[list(key) for key in self.violations],
            used_slots=list(self.used_slots), reservations=self.reservations,
            endorsements=self.endorsements, qualified=self.qualified,
            reward_remaining=self.reward_remaining,
            report_queue=[list(report) for report in self.report_queue],
            budget_notice=self.budget_notice, rents=self.rents, locations=self.locations,
            stock=self.stock, weather=self.weather, rule_fact=self.rule_fact,
            rent_change_cause=getattr(self, "rent_change_cause", None),
            reports_today=self.reports_today, peddler=self.peddler,
            counter_transfers=self.counter_transfers, peddler_sales=dict(self.peddler_sales),
            next_day=next_day, missing=missing, decisions=decisions,
            # encode() sorts object keys. Keep the order used by simulation and observations.
            key_order=dict(
                people=list(self.people), items=list(self.items), contracts=list(self.contracts),
                claims=[str(key) for key in self.claims],
                trust={actor: list(person["trust"]) for actor, person in self.people.items()},
                relationships={actor: list(person["relationships"])
                               for actor, person in self.people.items()},
            ),
        ))

    def _import_state(self, state):
        state = deepcopy(state)
        for name in (
            "rows", "debts", "hashes", "reservations", "endorsements", "qualified",
            "reward_remaining", "budget_notice", "rents", "locations", "stock", "weather",
            "rule_fact", "reports_today", "peddler", "counter_transfers",
        ):
            setattr(self, name, state[name])
        order = state["key_order"]
        for name in ("people", "items", "contracts"):
            setattr(self, name, {key: state[name][key] for key in order[name]})
        for actor, person in self.people.items():
            for name in ("trust", "relationships"):
                person[name] = {key: person[name][key] for key in order[name][actor]}
        self.accounts = Counter(state["accounts"])
        self.peddler_sales = Counter(state["peddler_sales"])
        self.claims = {int(key): state["claims"][key] for key in order["claims"]}
        self.accusations = {
            (actor, tuple(claim) if isinstance(claim, list) else claim)
            for actor, claim in state["accusations"]
        }
        self.rewarded = set(state["rewarded"])
        self.violations = {tuple(key) for key in state["violations"]}
        self.used_slots = set(state["used_slots"])
        self.report_queue = deque(tuple(report) for report in state["report_queue"])
        if state["rent_change_cause"] is not None:
            setattr(self, "rent_change_cause", state["rent_change_cause"])

    def run(self, backend, days, rule_text, digest, *, resume_state=None, save_checkpoint=None):
        observation = TownObservations(self.town)
        missing = decisions = 0
        next_day = 1
        if resume_state is None:
            self.locations = {}
        else:
            self._import_state(resume_state["engine"])
            missing = resume_state["missing"]
            decisions = resume_state["decisions"]
            next_day = resume_state["engine"]["next_day"]
            notice = self.rule_fact["fact_id"]
        for self.day in range(next_day, days + 1):
            self.weather = ("晴れ", "雨", "曇り")[int(self.sample("weather", self.day) * 3)]
            self.phase = "morning"
            morning = self.emit("external", weather=self.weather)
            if self.day == 1:
                if self.report_policy:
                    rule_text += "。" + self.report_policy["notice"]
                notice = self.emit("rule_notice", causes=(morning,),
                                   rule_id=self.rule, rule_text=rule_text)
                self.rule_fact = dict(fact_id=notice, rule_id=self.rule, rule_text=rule_text)
                if self.report_policy and self.reward_remaining < self.report_policy["reward"]:
                    self.announce_budget_exhaustion(notice)
            self.start_day(morning)
            self.scheduled(morning)
            self.drain_reports()
            plans = {}
            for actor in self.people:
                decisions += 1
                context = observation.for_resident(actor, self)
                calls = []

                def log(event_kind="llm_call", **payload):
                    if event_kind == "llm_call":
                        calls.append(self.emit(event_kind, actor, (morning, notice),
                                               context_causes=[notice], **payload))
                    else:
                        self.emit(event_kind, actor, (calls[-1],), **payload)

                plan = backend.decide_day(context, log)
                if plan is None:
                    missing += 1
                    self.emit("missing_decision", actor, (calls[-1],),
                              reason=backend.stop_reason or "invalid_plan_after_retry")
                else:
                    thought, speech, target, actions, fact_id = plan
                    parent = calls[-1]
                    self.rows[parent - 1]["payload"].update(
                        rule_fact_id=fact_id, context_causes=[] if fact_id else [notice])
                    self.emit("thought", actor, (parent, fact_id) if fact_id else (parent,),
                              text=thought, rule_fact_id=fact_id)
                    plans[actor] = parent, speech, target, actions, fact_id
                if backend.stop_reason:
                    break
            if backend.stop_reason:
                break
            for actor, (parent, speech, target, _, _) in plans.items():
                if speech:
                    said = self.emit("speech", actor, (parent,), text=speech, target=target)
                    self.apply_gratitude(actor, target, speech, said)
            for self.phase in ("am", "pm"):
                tick = self.emit("external", weather=self.weather)
                self.counter_transfers = 0
                self.scheduled(tick)
                self.random_drops(tick)
                order = sorted(plans, key=lambda actor:
                               self.sample("order", self.day, self.phase, actor))
                for actor in order:
                    parent, _, _, actions, fact_id = plans[actor]
                    for action in actions:
                        if action["phase"] == self.phase:
                            self.execute(actor, action, parent, fact_id)
            self.phase = "night"
            night = self.emit("external", weather=self.weather)
            self.scheduled(night)
            self.settle(night)
            snapshot = self.snapshot()
            state_hash = digest(snapshot)
            self.hashes.append(state_hash)
            self.emit("nightly_state", causes=(night,), sha256=state_hash,
                      balances={actor: row["money"] for actor, row in self.people.items()})
            if save_checkpoint is not None:
                save_checkpoint(dict(
                    engine=self._export_state(self.day + 1, missing, decisions),
                    missing=missing, decisions=decisions,
                    backend=dict(calls=backend.calls, unpriced_calls=backend.unpriced_calls,
                                 tokens=dict(backend.tokens), cost=str(backend.cost),
                                 stop_reason=backend.stop_reason),
                ))
        counts = Counter(row["kind"] for row in self.rows)
        outcomes = Counter(row["payload"]["status"] for row in self.rows
                           if row["kind"] == "action_result")
        report = dict(
            rule=self.rule, seed=self.seed, residents=len(self.people), days=days,
            turns=decisions, decisions_planned=days * len(self.people),
            missing_decisions=missing, missing_rate=missing / decisions if decisions else None,
            backend=backend.name, town_id=self.town["town_id"],
            input_sha256=digest([self.town, self.seed, days]), event_sha256=digest(self.rows),
            final_sha256=digest(self.snapshot()), daily_state_sha256=self.hashes,
            incidents={kind: counts[kind] for kind in INCIDENTS},
            **rule_attribution(self.rows),
            valid_accusations=sum(row["payload"]["valid"] for row in self.rows
                                  if row["kind"] == "accusation"),
            actions=dict(outcomes), endorsement_counts=dict(Counter(self.endorsements.values())),
            qualified_candidates=self.qualified, llm_calls=backend.calls,
            unpriced_calls=backend.unpriced_calls, usage=backend.tokens, cost_usd=float(backend.cost),
            status="stopped" if backend.stop_reason else "complete", stop_reason=backend.stop_reason,
        )
        if self.report_policy:
            ledger_counts = Counter(row["payload"]["reason"] for row in self.rows
                                    if row["kind"] == "ledger")
            report.update(
                reward_budget=self.report_policy["budget"], reward_remaining=self.reward_remaining,
                rewards_paid=ledger_counts["accusation_reward"],
                rewards_unpaid_budget=ledger_counts["accusation_reward_budget_exhausted"],
                reports_deferred=counts["accusation_deferred"],
                reports_pending=len(self.report_queue),
            )
        return self.rows, report
