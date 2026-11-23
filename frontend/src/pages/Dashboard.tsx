import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Badge, Card, Empty, PageHeader, Spinner, Stat } from "../components/ui";
import { Plot } from "../components/Plot";
import { formatLap, fmt } from "../lib/utils";

export default function Dashboard() {
  const { sessionId, loading } = useSession();
  const q = useQuery({ queryKey: ["summary", sessionId], queryFn: () => api.summary(sessionId!), enabled: sessionId !== null });
  if (loading) return <Spinner />;
  if (sessionId === null) return <Empty>No sessions are stored yet. Seed the database (see README) to load real data.</Empty>;
  return (
    <>
      <PageHeader title="Race dashboard" sub="Computed from stored laps. Clean laps exclude lap 1, pit in/out laps and neutralised laps." />
      <Async q={q}>
        {(s) => {
          const k = s.kpis;
          return (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center gap-2 text-sm text-pit-mute">
                <span className="text-white">{s.session.event?.name} {s.session.event?.year}</span>
                <span>· {s.session.circuit?.name}</span>
                <Badge tone={s.session.is_demo ? "amber" : "green"}>{s.session.is_demo ? "demo data" : "real data"}</Badge>
                <span className="text-xs">{s.session.data_provenance}</span>
              </div>
              {!k ? (
                <Empty>No lap analysis is available for this session ({s.analysis_status}).</Empty>
              ) : (
                <>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    <Stat label="Fastest lap" value={k.fastest_lap.formatted} sub={`${k.fastest_lap.driver}, lap ${k.fastest_lap.lap}${k.fastest_lap.compound ? ` (${k.fastest_lap.compound})` : ""}`} />
                    <Stat label="Median clean lap" value={formatLap(k.median_clean_lap_s)} sub={`${k.laps_clean} of ${k.laps_total} laps clean`} />
                    <Stat label="Top speed" value={k.top_speed_kph ? `${fmt(k.top_speed_kph, 0)} km/h` : "n/a"} sub="from available telemetry" />
                    <Stat label="Neutralised laps" value={k.neutralised_laps} sub="excluded from pace stats" />
                  </div>
                  <div className="grid gap-4 lg:grid-cols-3">
                    {Object.entries(k.best_sectors).map(([sec, v]) => (
                      <Stat key={sec} label={`Best ${sec}`} value={`${fmt(v.time_s, 3)} s`} sub={`${v.driver}, lap ${v.lap}`} />
                    ))}
                  </div>
                  <Card title="Fastest lap by driver">
                    <Plot
                      height={340}
                      data={[{ type: "bar", x: k.leaderboard.map((r) => r.driver), y: k.leaderboard.map((r) => r.fastest_lap_s), marker: { color: "#e10600" }, hovertemplate: "%{x}: %{y:.3f} s<extra></extra>" }]}
                      layout={{ yaxis: { title: { text: "seconds" }, range: [Math.min(...k.leaderboard.map((r) => r.fastest_lap_s)) - 1, Math.max(...k.leaderboard.map((r) => r.fastest_lap_s)) + 0.5] }, hovermode: "closest" }}
                    />
                  </Card>
                  <Card title="Leaderboard (fastest lap)">
                    <table className="w-full text-sm">
                      <thead className="text-left text-xs uppercase text-pit-mute"><tr><th className="py-1">#</th><th>Driver</th><th>Fastest</th><th>Median clean</th><th>Laps</th></tr></thead>
                      <tbody className="mono">
                        {k.leaderboard.map((r, i) => (
                          <tr key={r.driver} className="border-t border-pit-line"><td className="py-1">{i + 1}</td><td>{r.driver}</td><td>{formatLap(r.fastest_lap_s)}</td><td>{formatLap(r.median_clean_lap_s)}</td><td>{r.laps}</td></tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>
                </>
              )}
              {s.insights.length > 0 && (
                <Card title="Insights (rule-based, computed from this session)">
                  <ul className="list-disc space-y-1 pl-5 text-sm">{s.insights.map((i, n) => <li key={n}>{i.text}</li>)}</ul>
                </Card>
              )}
            </div>
          );
        }}
      </Async>
    </>
  );
}
