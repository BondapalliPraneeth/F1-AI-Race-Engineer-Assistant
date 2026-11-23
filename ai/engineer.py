"""AI race engineer: LLM tool-calling when a provider is configured, otherwise a deterministic demo router.

Both modes call the SAME tools in ai.tools. The demo router never calls a model: it selects tools from the question
with explicit rules and writes the answer from the tool output. The API labels which mode produced an answer.
A grounding guard checks every number in an answer against the tool outputs that produced it.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Protocol

from ai.tools import TOOL_SPECS, execute_tool
from telemetry.laps import format_lap_time

SYSTEM_PROMPT = (
    "You are ApexMind, a race engineer assistant analysing ONE stored motorsport session. Use the provided tools to "
    "get facts; never state lap times, deltas, speeds or temperatures that did not come from a tool result. If a tool "
    "returns an error or data is missing, say so plainly. Label model estimates and assumptions as such. Be concise "
    "and specific (driver codes, lap numbers, seconds). Positive deltas mean the first driver/lap is slower."
)
MAX_TOOL_ROUNDS = 5


@dataclass
class Answer:
    text: str
    mode: str  # "llm" | "demo_router"
    tool_calls: list[dict] = field(default_factory=list)
    grounding: dict = field(default_factory=dict)


class Provider(Protocol):
    name: str

    def step(self, system: str, messages: list[dict], tools: list[dict]) -> dict:
        """Return {'text': str, 'tool_uses': [{'id','name','input'}], 'raw_content': any} for one model turn."""


# ---------------------------------------------------------------- grounding guard
_NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")


def _numbers_in(obj) -> set[float]:
    out: set[float] = set()
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            out |= _numbers_in(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out |= _numbers_in(v)
    elif isinstance(obj, str):
        out |= {float(m) for m in _NUM.findall(obj)}
    return out


def check_grounding(text: str, tool_results: list, question: str = "") -> dict:
    """Every number in `text` must appear in the tool outputs (to rounding), the question, or be a derived
    sum/difference/ratio of two tool numbers (e.g. mm:ss.xxx formatting, abs()). Returns unsupported numbers."""
    allowed = set()
    for r in tool_results:
        allowed |= _numbers_in(r)
    allowed |= {float(m) for m in _NUM.findall(question)}
    vals = sorted(allowed)
    derived = set(abs(v) for v in vals)
    for r in tool_results:  # mm:ss.xxx renderings of seconds
        for v in _numbers_in(r):
            if 60 <= v < 6000:
                derived.add(float(int(v // 60)))
                derived.add(round(v % 60, 3))
    allowed |= derived
    unsupported = []
    for m in _NUM.findall(text):
        x = float(m)
        decimals = len(m.split(".")[1]) if "." in m else 0
        t = 0.5 * 10 ** -decimals + 1e-9  # a number shown to d decimals matches anything that rounds to it
        if abs(x) < 1 and len(m.lstrip("-")) <= 2:
            continue
        if x in (1.0, 2.0, 3.0) and "." not in m:  # counts like "2-stop"
            continue
        if any(abs(abs(x) - abs(a)) <= t for a in allowed):
            continue
        # a gap between two tool numbers (a computed difference); bounded search
        if len(vals) <= 400 and any(abs(abs(x) - abs(a - b)) <= t + 0.005 for a in vals for b in vals):
            continue
        unsupported.append(m)
    return {"checked": len(_NUM.findall(text)), "unsupported_numbers": unsupported, "grounded": not unsupported}


# ---------------------------------------------------------------- demo router
def _drivers_in(q: str, codes: list[str], names: dict[str, str]) -> list[str]:
    found: list[tuple[int, str]] = []
    for c in codes:
        for m in re.finditer(rf"\b{re.escape(c)}\b", q, flags=re.I):
            found.append((m.start(), c))
    for c, full in names.items():
        for part in (full or "").split():
            if len(part) >= 4 and (m := re.search(rf"\b{re.escape(part)}\b", q, flags=re.I)):
                found.append((m.start(), c))
    seen, out = set(), []
    for _, c in sorted(found):
        if c not in seen:
            seen.add(c); out.append(c)
    return out


def _laps_in(q: str) -> list[int]:
    return [int(x) for x in re.findall(r"\b(?:lap|laps|l)\s*#?(\d{1,3})\b", q, flags=re.I)]


def _fastest(ctx, code: str) -> int | None:
    d = ctx.laps()
    d = d[(d["driver"] == code) & d["lap_time_s"].notna() & (d["lap_number"] > 1)]
    return None if d.empty else int(d.loc[d["lap_time_s"].idxmin(), "lap_number"])


def plan_tools(question: str, ctx) -> list[tuple[str, dict]]:
    q = question.lower()
    codes = ctx.driver_codes()
    drv = _drivers_in(question, codes, ctx.driver_names())
    laps = _laps_in(question)
    sc = re.search(r"safety car[^0-9]{0,15}(?:lap\s*)?(\d{1,2})", q)
    plan: list[tuple[str, dict]] = []
    if any(k in q for k in ("strategy", "pit stop", "pit window", "undercut", "one-stop", "two-stop", "1-stop", "2-stop", "pit ")):
        plan.append(("simulate_race_strategy", {"safety_car_lap": int(sc.group(1))} if sc else {}))
    elif "safety car" in q:
        plan.append(("simulate_race_strategy", {"safety_car_lap": int(sc.group(1))} if sc else {}))
    if any(k in q for k in ("tyre", "tire", "degrad", "wear", "stint")):
        plan.append(("analyse_tyre_degradation", {"driver": drv[0]} if drv else {}))
    if any(k in q for k in ("weather", "rain", "temperature", "wet", "humid", "wind")):
        plan.append(("get_weather_conditions", {}))
    if any(k in q for k in ("predict", "forecast", "expect", "next lap")) and drv and laps:
        plan.append(("predict_lap_time", {"driver": drv[0], "lap": laps[0]}))
    if "sector" in q and len(drv) >= 2:
        a, b = drv[0], drv[1]
        la = laps[0] if laps else _fastest(ctx, a)
        lb = laps[1] if len(laps) > 1 else _fastest(ctx, b)
        if la and lb:
            plan.append(("calculate_sector_delta", {"driver_a": a, "lap_a": la, "driver_b": b, "lap_b": lb}))
    elif len(drv) >= 2 and any(k in q for k in ("brak", "corner", "telemetry", "where", "gain", "lose", "lost", "throttle", "speed")):
        a, b = drv[0], drv[1]
        la = laps[0] if laps else _fastest(ctx, a)
        lb = laps[1] if len(laps) > 1 else _fastest(ctx, b)
        if la and lb:
            plan.append(("compare_laps", {"driver_a": a, "lap_a": la, "driver_b": b, "lap_b": lb}))
    elif len(drv) >= 2:
        plan.append(("compare_drivers", {"driver_a": drv[0], "driver_b": drv[1]}))
    elif len(drv) == 1 and laps and any(k in q for k in ("telemetry", "top speed", "braking")):
        plan.append(("get_driver_telemetry", {"driver": drv[0], "lap": laps[0]}))
    if not plan:
        plan.append(("get_session_summary", {}))
    return plan


def _fmt(t) -> str:
    return "n/a" if t is None else f"{t:.3f}"


def _compose(name: str, args: dict, r: dict) -> str:
    if "error" in r:
        return f"I could not run {name.replace('_', ' ')}: {r['error']}"
    if name == "get_session_summary":
        f = r["fastest_lap"]
        top = ", ".join(f"{x['driver']} {format_lap_time(x['fastest_lap_s'])}" for x in r["leaderboard"][:3])
        return (f"Fastest lap: {f['driver']} {f['formatted']} on lap {f['lap']} ({f['compound']}). Top three by fastest lap: {top}. "
                f"Median clean lap {_fmt(r['median_clean_lap_s'])} s from {r['laps_clean']} clean laps; {r['neutralised_laps']} laps were neutralised.")
    if name == "compare_drivers":
        a, b = r["a"], r["b"]
        d = r["fastest_lap_delta_s"]
        s = (f"{a['driver']} fastest {_fmt(a['fastest_lap_s'])} s (lap {a['fastest_lap_number']}) vs {b['driver']} "
             f"{_fmt(b['fastest_lap_s'])} s (lap {b['fastest_lap_number']}): gap {abs(d):.3f} s in favour of "
             f"{a['driver'] if d < 0 else b['driver']}.")
        if r.get("median_clean_pace_delta_s") is not None:
            m = r["median_clean_pace_delta_s"]
            s += f" Median clean-lap pace gap: {abs(m):.3f} s to {a['driver'] if m < 0 else b['driver']}."
        return s
    if name == "compare_laps":
        return " ".join(r["explanations"])
    if name == "calculate_sector_delta":
        parts = [f"{k.upper()} {r[k]['delta_s']:+.3f} s" for k in ("s1", "s2", "s3") if r.get(k)]
        s = f"Sector deltas {r['a']['driver']} L{r['a']['lap']} minus {r['b']['driver']} L{r['b']['lap']} (positive = first is slower): " + ", ".join(parts) + "."
        if r.get("lap"):
            s += f" Lap delta {r['lap']['delta_s']:+.3f} s."
        if r.get("largest_loss_sector"):
            s += f" Biggest loss in {r['largest_loss_sector'].upper()}."
        return s
    if name == "predict_lap_time":
        s = (f"Predicted lap {r['lap']} for {r['driver']}: {r['predicted_lap_s']:.3f} s (previous lap {r['previous_lap_s']:.3f} s, "
             f"model change {r['predicted_delta_s']:+.3f} s). {r['interval_note']}")
        if r.get("actual_lap_s"):
            s += f" Actual recorded lap: {r['actual_lap_s']:.3f} s."
        top = r["top_factors"][:2]
        s += " Main drivers: " + ", ".join(f"{t['feature']} ({t['shap_s']:+.3f} s)" for t in top) + "."
        return s
    if name == "simulate_race_strategy":
        rec = r["recommended"]
        stints = " -> ".join(f"{s['compound']} {s['laps']}" for s in rec["stints"])
        s = (f"Best modelled strategy: {stints} (pit on lap {', '.join(str(x) for x in rec['pit_laps'])}). "
             f"Pit loss used {r['pit_loss']['seconds']:.2f} s ({r['pit_loss']['source']}). ")
        if len(r["ranked"]) > 1:
            s += f"Runner-up is {r['ranked'][1]['delta_to_best_s']:.1f} s slower. "
        s += r["confidence_note"]
        if r["assumptions"]:
            s += " Assumptions: " + " | ".join(r["assumptions"])
        return s
    if name == "analyse_tyre_degradation":
        st = r["stints"]
        if not st:
            return "There are not enough clean laps in any stint to estimate tyre degradation."
        top = sorted(st, key=lambda x: -x["slope_s_per_lap"])[:3]
        return ("Highest measured lap-time trends vs tyre age: " + "; ".join(
            f"{x['driver']} stint {x['stint']} ({x['compound']}) {x['slope_s_per_lap']:+.3f} s/lap over {x['laps_used']} laps" for x in top)
            + ". These slopes include fuel burn-off, so they understate pure tyre wear.")
    if name == "get_weather_conditions":
        w, sens = r["summary"], r["sensitivity"]
        if not w.get("available"):
            return "No weather observations are stored for this session."
        s = f"Air {w['air_temp_c']['min']}-{w['air_temp_c']['max']} C, track {w['track_temp_c']['min']}-{w['track_temp_c']['max']} C."
        if sens.get("available"):
            s += " " + sens.get("interpretation", "A sensitivity estimate is available in the weather module.")
        else:
            s += f" No reliable lap-time sensitivity could be estimated: {sens.get('reason', 'insufficient data')}."
        return s
    if name == "get_driver_telemetry":
        return (f"{r['driver']} lap {r['lap']} ({r['lap_time_s']:.3f} s): top speed {r['top_speed_kph']:.0f} km/h, minimum {r['min_speed_kph']:.0f} km/h, "
                f"{r['n_corners']} corners and {r['n_braking_zones']} braking zones detected, full throttle for {r['full_throttle_pct_of_lap']:.0f}% of the lap.")
    return json.dumps(r)[:500]


HELP = ("I can answer questions about this stored session: driver and lap comparisons, braking and corner differences, "
        "sector deltas, tyre degradation, weather effects, next-lap predictions and pit strategy. "
        "Name drivers by code (e.g. VER vs NOR) and laps as 'lap 23'.")


def answer_demo(question: str, ctx) -> Answer:
    calls, parts, results = [], [], []
    for name, args in plan_tools(question, ctx):
        res = execute_tool(ctx, name, args)
        calls.append({"name": name, "args": args, "result": res})
        results.append(res)
        parts.append(_compose(name, args, res))
    text = " ".join(parts)
    if calls[0]["name"] == "get_session_summary" and not _drivers_in(question, ctx.driver_codes(), ctx.driver_names()):
        text += " " + HELP
    return Answer(text, "demo_router", calls, check_grounding(text, results, question))


# ---------------------------------------------------------------- LLM mode
def answer_llm(question: str, ctx, provider: Provider, history: list[dict] | None = None) -> Answer:
    messages = [*(history or []), {"role": "user", "content": question}]
    calls, results = [], []
    for _ in range(MAX_TOOL_ROUNDS):
        turn = provider.step(SYSTEM_PROMPT, messages, TOOL_SPECS)
        if not turn["tool_uses"]:
            text = turn["text"].strip()
            return Answer(text, "llm", calls, check_grounding(text, results, question))
        messages.append({"role": "assistant", "content": turn["raw_content"]})
        blocks = []
        for tu in turn["tool_uses"]:
            res = execute_tool(ctx, tu["name"], tu["input"])
            calls.append({"name": tu["name"], "args": tu["input"], "result": res})
            results.append(res)
            blocks.append({"type": "tool_result", "tool_use_id": tu["id"], "content": json.dumps(res, default=str)[:20000]})
        messages.append({"role": "user", "content": blocks})
    text = "I reached the tool-call limit before finishing. Partial results are attached."
    return Answer(text, "llm", calls, check_grounding(text, results, question))


def build_provider(provider: str, api_key: str | None, model: str | None) -> Provider | None:
    """Return a provider only when fully configured; otherwise None (=> demo router). Keys come from env only."""
    provider = (provider or "none").strip().lower()
    if provider == "anthropic" and api_key:
        from ai.providers import AnthropicProvider
        return AnthropicProvider(api_key, model if model and model.startswith("claude") else "claude-sonnet-5-5")
    if provider == "openai" and api_key:
        from ai.providers import OpenAIProvider
        # a leftover claude-* model name from the default config is not valid for OpenAI
        return OpenAIProvider(api_key, model if model and not model.startswith("claude") else "gpt-4o-mini")
    if provider == "groq" and api_key:  # Groq exposes an OpenAI-compatible endpoint
        from ai.providers import OpenAIProvider
        return OpenAIProvider(api_key, model if model and not model.startswith("claude") else "openai/gpt-oss-120b",
                              base_url="https://api.groq.com/openai/v1", name="groq")
    return None


def answer(question: str, ctx, provider: Provider | None = None, history: list[dict] | None = None) -> Answer:
    if provider is not None:
        try:
            return answer_llm(question, ctx, provider, history)
        except Exception as exc:  # network/auth failures: fall back visibly, never silently
            a = answer_demo(question, ctx)
            a.text = f"[LLM provider failed ({type(exc).__name__}); answered by the deterministic router instead] " + a.text
            return a
    return answer_demo(question, ctx)
