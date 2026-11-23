import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AiAnswer } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Card, Empty, ErrorState, PageHeader, Spinner } from "../components/ui";

interface Turn { q: string; a?: AiAnswer; error?: unknown }
const EXAMPLES = ["Who set the fastest lap?", "Compare VER and LEC on race pace", "What was the tyre degradation?", "What is the best pit strategy?"];

export default function Engineer() {
  const { sessionId } = useSession();
  const status = useQuery({ queryKey: ["ai-status"], queryFn: api.aiStatus });
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [conv, setConv] = useState<number | undefined>();
  const [busy, setBusy] = useState(false);

  async function ask(q: string) {
    if (!q.trim() || sessionId === null) return;
    setBusy(true);
    setText("");
    const idx = turns.length;
    setTurns((t) => [...t, { q }]);
    try {
      const a = await api.ask(sessionId, q, conv);
      setConv(a.conversation_id);
      setTurns((t) => t.map((x, i) => (i === idx ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === idx ? { ...x, error: e } : x)));
    } finally {
      setBusy(false);
    }
  }
  if (sessionId === null) return <Empty>Select a session first.</Empty>;
  return (
    <>
      <PageHeader title="AI race engineer" sub="Answers come from tool calls over this session's data. Numbers not found in a tool result are flagged." />
      {status.isLoading ? <Spinner /> : status.data && (
        <div className={`mb-4 rounded-lg border p-3 text-sm ${status.data.mode === "llm" ? "border-emerald-600" : "border-amber-500"}`} role="status">
          <Badge tone={status.data.mode === "llm" ? "green" : "amber"}>{status.data.mode === "llm" ? `LLM: ${status.data.provider}` : "demo router (no LLM key)"}</Badge>
          <span className="ml-2 text-pit-mute">{status.data.note}</span>
        </div>
      )}
      <div className="space-y-4">
        {turns.map((t, i) => (
          <div key={i} className="space-y-2">
            <div className="ml-auto max-w-2xl rounded-lg bg-pit-raised p-3 text-sm">{t.q}</div>
            {!t.a && !t.error && <Spinner label="Consulting data" />}
            {t.error ? <ErrorState error={t.error} /> : null}
            {t.a && (
              <Card>
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <Badge tone={t.a.mode === "llm" ? "green" : "amber"}>{t.a.mode === "llm" ? "LLM" : "demo router"}</Badge>
                  <Badge tone={t.a.grounding.grounded ? "green" : "red"}>{t.a.grounding.grounded ? `grounded (${t.a.grounding.checked} numbers checked)` : `unsupported: ${t.a.grounding.unsupported_numbers.join(", ")}`}</Badge>
                </div>
                <p className="whitespace-pre-wrap text-sm">{t.a.answer}</p>
                {t.a.tool_calls.length > 0 && (
                  <details className="mt-3 text-xs text-pit-mute">
                    <summary className="cursor-pointer">Tool calls ({t.a.tool_calls.length})</summary>
                    <ul className="mt-2 space-y-1">{t.a.tool_calls.map((c, j) => <li key={j} className="mono">{c.name}({JSON.stringify(c.args)}) {c.ok ? "ok" : "error"}</li>)}</ul>
                  </details>
                )}
              </Card>
            )}
          </div>
        ))}
        {!turns.length && <Empty>Ask a question, or try an example below.</Empty>}
      </div>
      <div className="mt-6 flex flex-wrap gap-2">{EXAMPLES.map((e) => <Button key={e} variant="ghost" disabled={busy} onClick={() => ask(e)}>{e}</Button>)}</div>
      <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <input aria-label="Question" className="flex-1" placeholder="Ask your race engineer…" value={text} onChange={(e) => setText(e.target.value)} />
        <Button type="submit" disabled={busy || !text.trim()}>Ask</Button>
      </form>
    </>
  );
}
