"""OpenRouter daily plans and per-run accounting."""

from decimal import Decimal, InvalidOperation
import http.client
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError

from .actions import SYSTEM, parse_plan


GEMINI = "google/gemini-3.8-flash"
GLM = "z-ai/glm-5.3-flash"
CENTRAL = frozenset(f"R{number:03d}" for number in range(1, 6))
COST_LIMIT = Decimal("0.50")
TOKEN_FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")


def load_helper():
    path = Path.home() / "workspace/custom-connectors/custom.openrouter/bin/or.py"
    spec = spec_from_file_location("misoka_openrouter_helper", path)
    helper = module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper.call


class OpenRouterBackend:
    name = "openrouter"

    def __init__(self, call, *, config=None, total_remaining=None):
        self.call = call
        self.config = config
        self.total_remaining = total_remaining
        self.cost_limit = Decimal(str(config["budget_stop_usd_per_run"])) if config else COST_LIMIT
        self.cost = Decimal(0)
        self.tokens = dict.fromkeys(TOKEN_FIELDS, 0)
        self.calls = 0
        self.unpriced_calls = 0
        self.stop_reason = None

    def decide_day(self, context, log):
        model_key = "central_R001_R005" if context["actor"] in CENTRAL else "others"
        model = self.config["models"][model_key] if self.config else (
            GEMINI if context["actor"] in CENTRAL else GLM
        )
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            "temperature": self.config["temperature"] if self.config else 0.7,
            "max_tokens": self.config["max_tokens"] if self.config else 2500,
            "reasoning": {"effort": self.config["reasoning_effort"] if self.config else "low"},
        }
        for attempt in (1, 2):
            response = None
            for net_attempt in (1, 2, 3):
                self.calls += 1
                try:
                    response = self.call("POST", "/chat/completions", body)
                    break
                except (HTTPError, URLError, OSError, RuntimeError, ValueError,
                        http.client.HTTPException) as exc:
                    log(model=model, attempt=attempt, usage=None, error=type(exc).__name__,
                        http_status=getattr(exc, "code", None),
                        network_errno=getattr(getattr(exc, "reason", exc), "errno", None),
                        net_attempt=net_attempt)
                    if net_attempt < 3:
                        time.sleep(2 if net_attempt == 1 else 5)
            if response is None:
                # Transport failed after retries: record a missing decision and
                # let the run continue (PT-001 tolerates up to 5% missing).
                self.unpriced_calls += 1
                return None

            usage = response.get("usage")
            log(model=model, attempt=attempt, usage=usage,
                response_model=response.get("model"), provider=response.get("provider"))
            usage = usage if isinstance(usage, dict) else {}
            for field in TOKEN_FIELDS:
                if type(usage.get(field)) is int:
                    self.tokens[field] += usage[field]
            try:
                cost = Decimal(str(usage.get("cost")))
                if not cost.is_finite() or cost < 0:
                    raise InvalidOperation
            except InvalidOperation:
                self.unpriced_calls += 1
                self.stop_reason = "cost_unavailable"
                return None
            self.cost += cost
            if self.total_remaining is not None and self.cost >= self.total_remaining:
                self.stop_reason = "total_budget_reached"
                return None
            if self.cost > self.cost_limit or (self.config and self.cost == self.cost_limit):
                self.stop_reason = "cost_limit_exceeded"
                return None
            try:
                return parse_plan(response["choices"][0]["message"]["content"], context)
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                reason = str(exc) if type(exc) is ValueError else "invalid_response"
                log(event_kind="plan_rejected", attempt=attempt, reason=reason)
                if attempt == 1:
                    body["messages"].append({
                        "role": "user",
                        "content": f"計画が無効です ({reason})。形式を守り、idle 以外を含む計画を返してください。",
                    })
        return None
