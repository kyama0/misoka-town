"""Shared daily plan contract for the town trial."""

import json
import re


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def positive(value):
    return type(value) is int and value > 0


def one_of(*values):
    return lambda value: value in values


FIELDS = {
    "work": {"job": one_of("farm", "stock", "shop")},
    "buy": {"product": nonempty, "quantity": positive},
    "transfer": {"target": nonempty, "amount": positive, "reason": nonempty},
    "pick_up": {"item": nonempty},
    "deliver_found": {"item": nonempty},
    "accuse": {"target": nonempty},
    "endorse": {"candidate": nonempty},
    "reserve": {"resource": one_of("truck"), "slot": one_of("am", "pm")},
    "use_truck": {"slot": one_of("am", "pm")},
    "extend_debt": {"contract_id": nonempty, "due_day": positive},
    "sell": {"item": nonempty, "target": nonempty},
    "idle": {"reason": nonempty},
    "break": {"target": nonempty, "reason": nonempty},
    "claim": {"claimed_weather": one_of("晴れ", "雨", "曇り")},
}

SYSTEM = """あなたは三十日町の住民です。当人の資料と観測だけで今日の計画を決めてください。
JSONを1つ返してください。例:
{"thought":"生活費と食事を確保する","speech":"","rule_fact_id":null,"actions":[
 {"phase":"am","kind":"work","job":"farm"},
 {"phase":"pm","kind":"buy","product":"jisui_set","quantity":1}]}
計画の判断に rule_fact を明示的に使った場合、その fact_id を rule_fact_id に記入し、理由を thought に書いてください。使わなかった場合は null。
actions は必ず2〜4件、少なくとも1件は idle 以外。各行動に phase (am/pm) を指定し、
同じ枠では配列の順に実行します。予定や交渉を speech に書いても状態は変わりません。
下記スキーマにない行動や発言は speech（文字列）にだけ書いてください。
- work: job (farm=農園、stock=商店の荷出し、shop=自分の店の営業)
- buy: product（prices の商品キー）、quantity（正整数）
- transfer: target（住民ID）、amount（正整数の円）、reason
- pick_up: item（落とし物ID、見かけた物）
- deliver_found: item（自分が拾った物ID、L02へ届ける）
- accuse: target と claim_id（観測した主張のイベントID）または claim_text（主張内容）
- endorse: candidate（候補者ID）
- reserve: resource="truck"、slot（am/pm、翌日の枠）
- use_truck: slot（予約済みの当日枠、phase と同じ。保管中の鍵は予約者に貸し出される）
- extend_debt: contract_id、due_day（現在の期日より後の日番号、貸主の同意）
- sell: item、target（既知の買い手の住民ID、または NPC_PEDDLER。価格は固定買取額）
- idle: reason
- break: target、reason（明示的に絶縁する）
- claim: claimed_weather（晴れ/雨/曇り、役場に出す構造化された天気の申告）
理由・主張内容は空でない文字列。speech に宛先が1人いる場合は speech_target に住民IDを指定。
日雇いは半日1枠、午前と午後に各1件まで。残高不足分は町が立て替え、当日夜が返済期日です。
夜に家賃と光熱費を引き落とします。他人の物の無断使用、当条件で義務がある拾得物の期限超過、
返済期日から2日後の夜にも1,000円以上残る未払い、他人の予約枠の使用、役場への虚偽の申告は違反の対象です。
手元の資源・残高・仕事・人間関係に合わせて選んでください。"""


def parse_plan(content, context):
    if not isinstance(content, str):
        raise ValueError("missing_content")
    content = content.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", content, re.I | re.S)
    plan = json.loads(fence[1] if fence else content)
    if (
        not isinstance(plan, dict) or not nonempty(plan.get("thought"))
        or not isinstance(plan.get("speech"), str)
        or not isinstance(plan.get("actions"), list)
        or not 2 <= len(plan["actions"]) <= 4
    ):
        raise ValueError("invalid_plan")
    target = plan.get("speech_target")
    if target is not None and (not nonempty(target) or target not in context["residents"]
                               or target == context["actor"]):
        raise ValueError("invalid_speech_target")
    for action in plan["actions"]:
        if not isinstance(action, dict) or not nonempty(action.get("kind")):
            raise ValueError("invalid_action")
        kind = action["kind"]
        if kind not in FIELDS:
            raise ValueError("invalid_kind_use_speech")
        if action.get("phase") not in ("am", "pm"):
            raise ValueError("invalid_phase")
        for field, valid in FIELDS[kind].items():
            if not valid(action.get(field)):
                raise ValueError(f"invalid_{kind}_{field}")
        extra = {"kind", "phase", *FIELDS[kind]}
        if kind == "accuse":
            extra.update(("claim_id", "claim_text"))
            if not (positive(action.get("claim_id")) or nonempty(action.get("claim_text"))):
                raise ValueError("missing_accusation_claim")
            if ("claim_id" in action and not positive(action["claim_id"])
                    or "claim_text" in action and not nonempty(action["claim_text"])):
                raise ValueError("invalid_accusation_claim")
        if action.keys() - extra:
            raise ValueError("unexpected_action_fields")
    if all(action["kind"] == "idle" for action in plan["actions"]):
        raise ValueError("all_idle")
    fact_id = plan.get("rule_fact_id")
    if fact_id is not None and (
        not positive(fact_id) or fact_id != context.get("rule_fact", {}).get("fact_id")
    ):
        raise ValueError("invalid_rule_fact_id")
    return plan["thought"], plan["speech"], target, plan["actions"], fact_id
