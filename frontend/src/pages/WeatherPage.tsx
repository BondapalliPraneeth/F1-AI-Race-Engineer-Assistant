import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Badge, Card, Empty, PageHeader, Stat } from "../components/ui";
import { Plot } from "../components/Plot";

const SERIES = [
  { key: "track_temp_c", title: "Track temperature (°C)", color: "#e10600" },
  { key: "air_temp_c", title: "Air temperature (°C)", color: "#5ac8fa" },
  { key: "humidity_pct", title: "Humidity (%)", color: "#30d158" },
  { key: "wind_speed_ms", title: "Wind speed (m/s)", color: "#ffd60a" },
];

export default function WeatherPage() {
  const { sessionId } = useSession();
  const q = useQuery({ queryKey: ["weather", sessionId], queryFn: () => api.weather(sessionId!), enabled: sessionId !== null });
  if (sessionId === null) return <Empty>Select a session first.</Empty>;
  return (
    <>
      <PageHeader title="Weather intelligence" sub="Observed conditions only; missing channels are reported as unavailable, never filled in." />
      <Async q={q}>{(w) => {
        const sm = w.summary;
        if (!sm.available) return <Empty>No weather observations are stored for this session.</Empty>;
        const t = w.series.session_time_s as number[] | undefined;
        const coef = w.sensitivity?.coefficients as Record<string, { value: number; std_err: number }> | undefined;
        return (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-4">
              <Stat label="Condition" value={sm.condition} sub={`rain in ${(sm.rain_fraction_of_observations * 100).toFixed(0)}% of observations`} />
              <Stat label="Track temp" value={sm.track_temp_c ? `${sm.track_temp_c.min}–${sm.track_temp_c.max} °C` : "n/a"} sub={sm.track_temp_c ? `mean ${sm.track_temp_c.mean}` : "not recorded"} />
              <Stat label="Air temp" value={sm.air_temp_c ? `${sm.air_temp_c.min}–${sm.air_temp_c.max} °C` : "n/a"} sub={sm.air_temp_c ? `mean ${sm.air_temp_c.mean}` : "not recorded"} />
              <Stat label="Observations" value={sm.n_observations} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {SERIES.filter((s) => w.series[s.key] && (w.series[s.key] as (number | null)[]).some((v) => v !== null)).map((s) => (
                <Card key={s.key} title={s.title}>
                  <Plot height={220} data={[{ type: "scatter", mode: "lines", x: t ? t.map((v) => v / 60) : undefined, y: w.series[s.key] as number[], line: { color: s.color } }]} layout={{ xaxis: { title: { text: "session time (min)" } } }} />
                </Card>
              ))}
            </div>
            <Card title="Within-session sensitivity (observational)" right={<Badge tone="amber">association, not causation</Badge>}>
              {coef ? (
                <>
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs uppercase text-pit-mute"><tr><th>Term</th><th>Effect on lap time</th><th>Std err</th></tr></thead>
                    <tbody className="mono">{Object.entries(coef).map(([k, v]) => <tr key={k} className="border-t border-pit-line"><td className="py-1">{k}</td><td>{v.value}</td><td>± {v.std_err}</td></tr>)}</tbody>
                  </table>
                  <p className="mt-2 text-xs text-pit-mute">{w.sensitivity.caveat}</p>
                </>
              ) : <p className="text-sm text-pit-mute">{w.sensitivity?.reason ?? "Not available for this session."}</p>}
            </Card>
            <Card title="Wet vs dry laps">
              {w.wet_vs_dry?.available ? <p className="text-sm">Median wet {w.wet_vs_dry.median_wet_s} s vs dry {w.wet_vs_dry.median_dry_s} s (difference {w.wet_vs_dry.wet_minus_dry_s} s). <span className="text-pit-mute">{w.wet_vs_dry.caveat}</span></p>
                : <p className="text-sm text-pit-mute">Not enough wet and dry laps in this session to compare (wet {w.wet_vs_dry?.n_wet ?? 0}, dry {w.wet_vs_dry?.n_dry ?? 0}).</p>}
            </Card>
            <p className="text-xs text-pit-mute">{w.source_note}</p>
          </div>
        );
      }}</Async>
    </>
  );
}
