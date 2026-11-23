from pathlib import Path

import pytest

from ai.engineer import answer, answer_llm, check_grounding, plan_tools
from ai.tools import TOOL_SPECS, execute_tool
from app.services.ai_context import SessionContext
from app.services.seed import seed_session

ROOT = Path(__file__).resolve().parents[2] / "data" / "sample"
needs_sample = pytest.mark.skipif(not (ROOT / "9472" / "laps.json").exists(), reason="sample data absent")


@pytest.fixture()
def ctx(db_session):
    sid = seed_session(db_session, 9472, ROOT)
    return SessionContext(db_session, sid)


def test_tool_specs_are_wellformed_and_all_executable():
    from ai.tools import EXECUTORS
    assert {t["name"] for t in TOOL_SPECS} == set(EXECUTORS)
    assert all(t["input_schema"]["type"] == "object" for t in TOOL_SPECS)


@needs_sample
def test_unknown_tool_and_bad_args_return_errors_not_guesses(ctx):
    assert "error" in execute_tool(ctx, "launch_missiles", {})
    assert "error" in execute_tool(ctx, "compare_drivers", {"driver_a": "ZZZ", "driver_b": "VER"})
    assert "error" in execute_tool(ctx, "get_driver_telemetry", {"driver": "VER"})  # missing lap


@needs_sample
def test_demo_routes_questions_to_expected_tools(ctx):
    cases = {
        "Compare VER and NOR": "compare_drivers",
        "How is tyre degradation looking?": "analyse_tyre_degradation",
        "What is the best pit strategy?": "simulate_race_strategy",
        "How does the weather affect pace?": "get_weather_conditions",
        "Who was fastest?": "get_session_summary",
    }
    for q, tool in cases.items():
        assert plan_tools(q, ctx)[0][0] == tool, q


@needs_sample
def test_demo_answers_are_grounded_in_tool_output(ctx):
    for q in ["Compare VER and NOR", "Who was fastest?", "What is the best pit strategy?",
              "Where does VER gain time over LEC on the fastest laps? braking"]:
        a = answer(q, ctx)
        assert a.mode == "demo_router" and a.tool_calls, q
        assert a.grounding["grounded"], (q, a.grounding, a.text)


@needs_sample
def test_demo_answer_states_real_fastest_lap(ctx):
    a = answer("Who set the fastest lap?", ctx)
    fl = a.tool_calls[0]["result"]["fastest_lap"]
    assert fl["driver"] in a.text and fl["formatted"] in a.text


@needs_sample
def test_unknown_driver_is_reported_not_invented(ctx):
    a = answer("Compare VER and XYZ", ctx)
    assert a.tool_calls[0]["name"] != "compare_drivers" or "error" in a.tool_calls[0]["result"] or "XYZ" not in a.text


def test_grounding_guard_flags_invented_numbers():
    results = [{"fastest_lap_s": 92.608, "driver": "VER"}]
    ok = check_grounding("VER's best was 92.608 s.", results)
    bad = check_grounding("VER's best was 91.234 s.", results)
    assert ok["grounded"] and not bad["grounded"] and bad["unsupported_numbers"] == ["91.234"]


def test_grounding_allows_rounding_and_differences():
    results = [{"a": 92.608, "b": 92.9}]
    assert check_grounding("Gap is 0.292 s, A took 92.61 s", results)["grounded"]


class ScriptedProvider:
    """Stands in for an LLM: first asks for a tool, then answers using only that result."""
    name = "scripted"

    def __init__(self, fabricate=False):
        self.calls, self.fabricate = 0, fabricate

    def step(self, system, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return {"text": "", "raw_content": "tool", "tool_uses": [
                {"id": "t1", "name": "compare_drivers", "input": {"driver_a": "VER", "driver_b": "NOR"}}]}
        last = messages[-1]["content"][0]["content"]
        assert "fastest_lap_delta_s" in last  # tool result reached the model
        return {"text": "VER was 9.999 s quicker" if self.fabricate else "See the comparison above.",
                "tool_uses": [], "raw_content": ""}


@needs_sample
def test_llm_loop_executes_tools_and_guard_catches_fabrication(ctx):
    good = answer_llm("Compare VER and NOR", ctx, ScriptedProvider())
    assert good.mode == "llm" and good.tool_calls[0]["name"] == "compare_drivers" and good.grounding["grounded"]
    bad = answer_llm("Compare VER and NOR", ctx, ScriptedProvider(fabricate=True))
    assert not bad.grounding["grounded"] and "9.999" in bad.grounding["unsupported_numbers"]


@needs_sample
def test_provider_failure_falls_back_visibly(ctx):
    class Boom:
        name = "boom"
        def step(self, *a):
            raise RuntimeError("network down")
    a = answer("Who was fastest?", ctx, Boom())
    assert a.mode == "demo_router" and "LLM provider failed" in a.text


@needs_sample
def test_ai_endpoint_persists_conversation(client, db_session):
    sid = seed_session(db_session, 9472, ROOT)
    assert client.get("/api/v1/ai/status").json()["mode"] == "demo_router"
    r = client.post("/api/v1/ai/ask", json={"session_id": sid, "question": "Compare VER and NOR"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mode"] == "demo_router" and j["tool_calls"][0]["ok"] and j["grounding"]["grounded"]
    r2 = client.post("/api/v1/ai/ask", json={"session_id": sid, "question": "Who was fastest?",
                                              "conversation_id": j["conversation_id"]})
    assert r2.json()["conversation_id"] == j["conversation_id"]
    assert client.post("/api/v1/ai/ask", json={"session_id": 999, "question": "hello"}).status_code == 404
    assert client.post("/api/v1/ai/ask", json={"session_id": sid, "question": "x"}).status_code == 422


def test_openai_adapter_translates_messages_and_tool_calls():
    from types import SimpleNamespace as NS
    from ai.providers import OpenAIProvider

    captured = {}

    def create(**kw):
        captured.update(kw)
        call = NS(id="c1", function=NS(name="get_session_summary", arguments="{}"))
        return NS(choices=[NS(message=NS(content=None, tool_calls=[call]))])

    p = OpenAIProvider.__new__(OpenAIProvider)
    p.model = "gpt-4o-mini"
    p._client = NS(chat=NS(completions=NS(create=create)))
    history = [{"role": "user", "content": "hi"},
               {"role": "assistant", "content": [{"type": "tool_use", "id": "t0", "name": "x", "input": {"a": 1}}]},
               {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "{\"v\": 2}"}]}]
    spec = [{"name": "get_session_summary", "description": "d", "input_schema": {"type": "object", "properties": {}}}]
    out = p.step("sys", history, spec)
    assert out["tool_uses"] == [{"id": "c1", "name": "get_session_summary", "input": {}}]
    msgs = captured["messages"]
    assert msgs[0] == {"role": "system", "content": "sys"}
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == '{"a": 1}'
    assert msgs[3] == {"role": "tool", "tool_call_id": "t0", "content": "{\"v\": 2}"}
    assert captured["tools"][0]["function"]["parameters"] == spec[0]["input_schema"]


def test_build_provider_selects_adapter_case_insensitively():
    from ai.engineer import build_provider
    g = build_provider("Groq", "k", "claude-x")
    assert g.name == "groq" and g.model == "openai/gpt-oss-120b" and "groq.com" in str(g._client.base_url)
    assert build_provider("OpenAI", "k", None).name == "openai"
    assert build_provider("Groq", "", None) is None and build_provider("none", "k", None) is None
