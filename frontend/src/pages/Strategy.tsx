import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Badge, Button, Card, Empty, ErrorState, PageHeader, Stat } from "../components/ui";
import { Plot } from "../components/Plot";
import { COMPOUND_COLOR, fmt, signed } from "../lib/utils";

const label = (st: { compound: string; laps: number }[]) => st.map((s) => `${s.compound[0]}${s.laps}`).join(" › ");

export default function Strategy() {
  const { sessionId } = useSession();
  const [pit, setPit] = useState("");
  const [sc, setSc] = useState("");
  const [stops, setStops] = useState("2");
  const sim = useMutation({
    mutationFn: () => api.strategy({ session_id: sessionId!, pit_loss_s: pit ? Number(pit) : undefined, safety_car_lap: sc ? Number(sc) : undefined, max_stops: Number(stops) }),
  });
  if (sessionId === null) return <Empty>Select a session first.</Empty>;
  const r = sim.data;
  return (
    <>
      <PageHeader title="Strategy simulator" sub="Pace model fitted to this session's clean laps, then every 1–2 stop plan is enumerated. Unmeasured compounds are labelled assumptions and never recommended." />
      <Card title="Scenario">
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1 text-xs uppercase tracking-widest text-pit-mute">Pit loss (s)<input aria-label="Pit loss" type="number" step="0.1" placeholder="measured" value={pit} onChange={(e) => setPit(e.target.value)} className="w-28" /></label>
          <label className="flex flex-col gap-1 text-xs uppercase tracking-widest text-pit-mute">Safety car lap<input aria-label="Safety car lap" type="number" placeholder="none" value={sc} onChange={(e) => setSc(e.target.value)} className="w-28" /></label>
          <label className="flex flex-col gap-1 text-xs uppercase tracking-widest text-pit-mute">Max stops
            <select aria-label="Max stops" value={stops} onChange={(e) => setStops(e.target.value)}><option value="1">1</option><option value="2">2</option></select></label>
          <Button onClick={() => sim.mutate()} disabled={sim.isPending}>{sim.isPending ? "Simulating…" : "Run simulation"}</Button>
        </div>
      </Card>
      {sim.error && <div className="mt-4"><ErrorState error={sim.error} /></div>}
      {r && (
        <div className="mt-6 space-y-6">
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label="Recommended" value={label(r.recommended.stints)} sub={`pit on lap ${r.recommended.pit_laps.join(", ") || "none"}`} />
            <Stat label="Race time" value={`${fmt(r.recommended.total_s / 60, 2)} min`} sub={`${r.total_laps} laps`} />
            <Stat label="Pit loss" value={`${fmt(r.pit_loss.seconds, 2)} s`} sub={r.pit_loss.source} />
            <Stat label="1-stop vs 2-stop" value={signed(r.one_stop_vs_two_stop_delta_s)} sub={r.one_stop_vs_two_stop_delta_s === null ? "no 1-stop plan within observed tyre life" : "2-stop minus 1-stop; + = 2-stop slower"} />
          </div>
          <Card title="Compound model (from this session)">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-pit-mute"><tr><th>Compound</th><th>Clean laps</th><th>Offset (s)</th><th>Degradation (s/lap)</th><th>Status</th></tr></thead>
              <tbody className="mono">
                {Object.keys(r.model.degradation_s_per_lap).map((c) => {
                  const n = r.model.clean_laps_per_compound[c] ?? 0;
                  return (
                    <tr key={c} className="border-t border-pit-line">
                      <td className="py-1" style={{ color: COMPOUND_COLOR[c] }}>{c}</td><td>{n}</td><td>{fmt(r.model.compound_offset_s[c])}</td>
                      <td>{fmt(r.model.degradation_s_per_lap[c], 4)} {r.model.degradation_se[c] != null && <span className="text-pit-mute">± {fmt(r.model.degradation_se[c], 4)}</span>}</td>
                      <td>{n >= 40 ? <Badge tone="green">measured</Badge> : <Badge tone="amber">assumed</Badge>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
          <Card title="Top strategies (gap to best)">
            <Plot height={300} data={[{ type: "bar", orientation: "h", y: r.ranked.slice(0, 8).map((s) => label(s.stints)).reverse(), x: r.ranked.slice(0, 8).map((s) => s.delta_to_best_s).reverse(), marker: { color: "#e10600" } }]}
              layout={{ xaxis: { title: { text: "seconds behind best" } }, margin: { l: 150, r: 16, t: 10, b: 44 }, hovermode: "closest" }} />
          </Card>
          <Card title="Sensitivity: does the best plan change?">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-pit-mute"><tr><th>Scenario</th><th>Best plan</th><th>Same as baseline</th></tr></thead>
              <tbody className="mono">{r.sensitivity.map((s) => (
                <tr key={s.scenario} className="border-t border-pit-line"><td className="py-1">{s.scenario}</td><td>{label(s.best_strategy)}</td><td>{s.same_as_baseline_best ? "yes" : "no"}</td></tr>
              ))}</tbody>
            </table>
          </Card>
          <Card title="Assumptions and confidence">
            <p className="mb-2 text-sm">{r.confidence_note}</p>
            <ul className="list-disc space-y-1 pl-5 text-xs text-pit-mute">{r.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          </Card>
        </div>
      )}
    </>
  );
}
