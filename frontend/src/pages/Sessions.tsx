import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type SessionInfo } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Badge, Button, Card, Empty, PageHeader, Select, Spinner } from "../components/ui";
import { formatLap } from "../lib/utils";

const PAGE = 25;

export default function Sessions() {
  const { sessionId, setSessionId, events, loading } = useSession();
  const [driver, setDriver] = useState("");
  const [cleanOnly, setCleanOnly] = useState(false);
  const [page, setPage] = useState(0);
  const info = useQuery({ queryKey: ["session", sessionId], queryFn: () => api.session(sessionId!), enabled: sessionId !== null });
  const laps = useQuery({
    queryKey: ["laps", sessionId, driver, cleanOnly, page],
    queryFn: () => api.laps(sessionId!, { driver: driver || undefined, clean_only: cleanOnly, limit: PAGE, offset: page * PAGE }),
    enabled: sessionId !== null,
  });
  if (loading) return <Spinner />;
  if (!events.length) return <Empty>No events stored. Seed the database to load sessions.</Empty>;
  return (
    <>
      <PageHeader title="Session explorer" sub="Browse stored events and inspect every lap. Switch sessions from the picker above." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={`Events (${events.length})`} className="max-h-[560px] overflow-y-auto lg:col-span-1">
          <ul className="space-y-1 text-sm">
            {events.map((e) => (
              <li key={e.id}>
                {e.sessions.map((s) => (
                  <button key={s.id} onClick={() => { setSessionId(s.id); setPage(0); setDriver(""); }}
                    className={`w-full rounded px-2 py-1.5 text-left ${s.id === sessionId ? "bg-pit-raised border-l-2 border-pit-red" : "hover:bg-pit-raised"}`}>
                    <span className="mono text-pit-mute">R{e.round_number}</span> {e.name} <span className="text-xs text-pit-mute">· {s.session_type}</span>
                  </button>
                ))}
              </li>
            ))}
          </ul>
        </Card>
        <div className="space-y-6 lg:col-span-2">
          <Async q={info}>{(s: SessionInfo) => (
            <Card title="Session">
              <div className="text-sm">
                <p>{s.event?.name} {s.event?.year} at {s.circuit?.name}{s.circuit?.country ? `, ${s.circuit.country}` : ""}</p>
                <p className="mt-1 text-pit-mute">{s.total_laps ?? "unknown"} laps · {s.drivers.length} drivers · telemetry for {s.telemetry_drivers.length ? s.telemetry_drivers.join(", ") : "no drivers"}</p>
                <p className="mt-1 flex items-center gap-2"><Badge tone={s.is_demo ? "amber" : "green"}>{s.is_demo ? "demo" : s.source}</Badge><span className="text-xs text-pit-mute">{s.data_provenance}</span></p>
              </div>
              <div className="mt-4 flex flex-wrap items-end gap-3">
                <Select label="Driver" value={driver} onChange={(v) => { setDriver(v); setPage(0); }} options={[{ value: "", label: "All drivers" }, ...s.drivers.map((d) => ({ value: d.code, label: `${d.code} ${d.name}` }))]} />
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={cleanOnly} onChange={(e) => { setCleanOnly(e.target.checked); setPage(0); }} className="!p-0" /> Clean laps only</label>
              </div>
            </Card>
          )}</Async>
          <Async q={laps}>{(l) => (
            <Card title={`Laps (${l.total})`} right={
              <div className="flex gap-2">
                <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</Button>
                <Button variant="ghost" disabled={(page + 1) * PAGE >= l.total} onClick={() => setPage(page + 1)}>Next</Button>
              </div>}>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs uppercase text-pit-mute"><tr><th>Drv</th><th>Lap</th><th>Time</th><th>S1</th><th>S2</th><th>S3</th><th>Tyre</th><th>Age</th><th>Flags</th></tr></thead>
                  <tbody className="mono">
                    {l.items.map((r) => (
                      <tr key={`${r.driver}-${r.lap_number}`} className="border-t border-pit-line">
                        <td className="py-1">{r.driver}</td><td>{r.lap_number}</td><td>{formatLap(r.lap_time_s)}</td>
                        <td>{r.s1_s?.toFixed(3) ?? "n/a"}</td><td>{r.s2_s?.toFixed(3) ?? "n/a"}</td><td>{r.s3_s?.toFixed(3) ?? "n/a"}</td>
                        <td>{r.compound ?? "?"}</td><td>{r.tyre_age ?? "?"}</td>
                        <td className="space-x-1">{r.clean && <Badge tone="green">clean</Badge>}{(r.is_pit_in || r.is_pit_out) && <Badge>pit</Badge>}{r.neutralised && <Badge tone="amber">neutral</Badge>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}</Async>
        </div>
      </div>
    </>
  );
}
