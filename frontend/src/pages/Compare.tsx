import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Card, Empty, PageHeader, Spinner, Stat } from "../components/ui";
import { Plot } from "../components/Plot";
import { LapPicker } from "../components/LapPicker";
import { DRIVER_COLORS, formatLap, signed } from "../lib/utils";

export default function Compare() {
  const { sessionId } = useSession();
  const info = useQuery({ queryKey: ["session", sessionId], queryFn: () => api.session(sessionId!), enabled: sessionId !== null });
  const drivers = info.data?.telemetry_drivers ?? [];
  const [da, setDa] = useState("");
  const [db, setDb] = useState("");
  const [la, setLa] = useState<number | null>(null);
  const [lb, setLb] = useState<number | null>(null);
  useEffect(() => { if (drivers.length >= 2) { setDa(drivers[0]); setDb(drivers[1]); setLa(null); setLb(null); } }, [drivers.join(","), sessionId]); // eslint-disable-line

  const cmp = useQuery({
    queryKey: ["cmp", sessionId, da, la, db, lb],
    queryFn: () => api.compareLaps({ session_id: sessionId!, driver: da, lap: la! }, { session_id: sessionId!, driver: db, lap: lb! }),
    enabled: sessionId !== null && !!da && !!db && la !== null && lb !== null && da + la !== db + lb,
  });
  const dd = useQuery({ queryKey: ["dd", sessionId, da, db], queryFn: () => api.compareDrivers(sessionId!, da, db), enabled: sessionId !== null && !!da && !!db && da !== db });

  if (sessionId === null || info.isLoading) return <Spinner />;
  if (drivers.length < 2) return <Empty>Driver comparison needs telemetry for at least two drivers; this session has {drivers.length}. Pick another session.</Empty>;

  return (
    <>
      <PageHeader title="Driver comparison" sub="Delta convention: A minus B, so a positive delta means A is slower. Gains are located by distance along the lap." />
      <div className="mb-6 flex flex-wrap gap-6">
        <LapPicker label="A" sessionId={sessionId} drivers={drivers} driver={da} lap={la} onDriver={(d) => { setDa(d); setLa(null); }} onLap={setLa} />
        <LapPicker label="B" sessionId={sessionId} drivers={drivers} driver={db} lap={lb} onDriver={(d) => { setDb(d); setLb(null); }} onLap={setLb} />
      </div>
      <div className="space-y-6">
        <Async q={dd}>{(d) => (
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Fastest lap delta" value={signed(d.fastest_lap_delta_s)} sub={`${da} minus ${db}`} />
            <Stat label="Median clean pace delta" value={signed(d.median_clean_pace_delta_s)} sub="race pace, clean laps" />
            <Stat label="Consistency delta" value={signed(d.consistency_delta_s)} sub="std dev of clean laps" />
          </div>
        )}</Async>
        {cmp.isFetching && <Spinner label="Comparing laps" />}
        {cmp.error && <Async q={cmp}>{() => null}</Async>}
        {cmp.data && (() => {
          const c = cmp.data; const s = c.series;
          return (
            <>
              <div className="grid gap-4 sm:grid-cols-3">
                <Stat label={`${c.labels.a} lap`} value={formatLap(c.lap_time_a_s)} />
                <Stat label={`${c.labels.b} lap`} value={formatLap(c.lap_time_b_s)} />
                <Stat label="Lap delta (A minus B)" value={signed(c.lap_time_delta_s)} />
              </div>
              <Card title="Cumulative time delta">
                <Plot height={260} data={[{ type: "scatter", mode: "lines", x: s.distance_m, y: s.delta_t_s, line: { color: "#e10600" }, fill: "tozeroy", fillcolor: "rgba(225,6,0,0.15)", name: "delta" }]}
                  layout={{ xaxis: { title: { text: "distance (m)" } }, yaxis: { title: { text: "s (+ = A slower)" } } }} />
              </Card>
              {(["speed_kph", "throttle_pct", "brake_pct"] as const).map((ch) => s[`${ch}_a`] && (
                <Card key={ch} title={ch.replace("_", " ")}>
                  <Plot height={220} data={[
                    { type: "scatter", mode: "lines", x: s.distance_m, y: s[`${ch}_a`], name: c.labels.a, line: { color: DRIVER_COLORS[0], width: 1.5 } },
                    { type: "scatter", mode: "lines", x: s.distance_m, y: s[`${ch}_b`], name: c.labels.b, line: { color: DRIVER_COLORS[1], width: 1.5 } },
                  ]} layout={{ xaxis: { title: { text: "distance (m)" } } }} />
                </Card>
              ))}
              <Card title="Mini-sector delta">
                <Plot height={240} data={[{ type: "bar", x: c.minisectors.map((m) => Math.round((m.start_m + m.end_m) / 2)), y: c.minisectors.map((m) => m.time_delta_s),
                  marker: { color: c.minisectors.map((m) => (m.time_delta_s > 0 ? DRIVER_COLORS[1] : DRIVER_COLORS[0])) } }]}
                  layout={{ xaxis: { title: { text: "distance (m)" } }, yaxis: { title: { text: "s (+ = A slower)" } }, hovermode: "closest" }} />
                <p className="mt-1 text-xs text-pit-mute">Red bars: A gains. Blue bars: B gains.</p>
              </Card>
              <Card title="Where the time is made (rule-based explanations)">
                {c.explanations.length ? <ul className="list-disc space-y-1 pl-5 text-sm">{c.explanations.map((e, i) => <li key={i}>{e}</li>)}</ul> : <p className="text-sm text-pit-mute">No significant differences detected.</p>}
              </Card>
            </>
          );
        })()}
      </div>
    </>
  );
}
