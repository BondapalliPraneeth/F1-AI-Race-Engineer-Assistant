import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Button, Card, Empty, ErrorState, PageHeader, Spinner } from "../components/ui";
import { Plot } from "../components/Plot";
import { LapPicker } from "../components/LapPicker";
import { formatLap } from "../lib/utils";

const CH: { key: string; title: string; color: string }[] = [
  { key: "speed_kph", title: "Speed (km/h)", color: "#e10600" },
  { key: "throttle_pct", title: "Throttle (%)", color: "#30d158" },
  { key: "brake_pct", title: "Brake (%)", color: "#ff9f0a" },
  { key: "gear", title: "Gear", color: "#5ac8fa" },
  { key: "rpm", title: "RPM", color: "#bf5af2" },
];

export default function Telemetry() {
  const { sessionId } = useSession();
  const info = useQuery({ queryKey: ["session", sessionId], queryFn: () => api.session(sessionId!), enabled: sessionId !== null });
  const [driver, setDriver] = useState("");
  const [lap, setLap] = useState<number | null>(null);
  const drivers = info.data?.telemetry_drivers ?? [];
  useEffect(() => { if (drivers.length && !drivers.includes(driver)) { setDriver(drivers[0]); setLap(null); } }, [drivers.join(","), sessionId]); // eslint-disable-line
  const tel = useQuery({ queryKey: ["tel", sessionId, driver, lap], queryFn: () => api.telemetry(sessionId!, driver, lap!), enabled: sessionId !== null && !!driver && lap !== null });

  const [file, setFile] = useState<File | null>(null);
  const up = useMutation({ mutationFn: () => api.upload(file!, file!.name.replace(/\.[^.]+$/, "")) });

  if (sessionId === null || info.isLoading) return <Spinner />;
  return (
    <>
      <PageHeader title="Telemetry analysis" sub="Channels plotted against distance. Distance is integrated from speed, not GPS, so lap length carries a small error (see Methodology)." />
      {drivers.length === 0 ? (
        <Empty>This session has no stored telemetry. Choose another session or upload a CSV below.</Empty>
      ) : (
        <div className="space-y-6">
          <LapPicker label="Lap" sessionId={sessionId} drivers={drivers} driver={driver} lap={lap} onDriver={(d) => { setDriver(d); setLap(null); }} onLap={setLap} />
          <Async q={tel}>
            {(t) => (
              <>
                <div className="grid gap-4 text-sm sm:grid-cols-4">
                  <Card title="Lap time"><span className="mono text-xl">{formatLap(t.lap_time_s)}</span></Card>
                  <Card title="Lap length"><span className="mono text-xl">{Math.round(t.lap_length_m)} m</span></Card>
                  <Card title="Corners found"><span className="mono text-xl">{t.corners.length}</span></Card>
                  <Card title="Braking zones"><span className="mono text-xl">{t.braking_zones.length}</span></Card>
                </div>
                {CH.filter((c) => t.channels[c.key]).map((c) => (
                  <Card key={c.key} title={c.title}>
                    <Plot height={220} data={[{ type: "scatter", mode: "lines", x: t.distance_m, y: t.channels[c.key], line: { color: c.color, width: 1.6, shape: c.key === "gear" ? "hv" : "linear" }, name: c.title }]}
                      layout={{ xaxis: { title: { text: "distance (m)" } } }} />
                  </Card>
                ))}
                <p className="text-xs text-pit-mute">{t.distance_note}</p>
              </>
            )}
          </Async>
        </div>
      )}
      <Card title="Upload your own telemetry (CSV)" className="mt-8">
        <p className="mb-3 text-sm text-pit-mute">Requires a speed column (Speed, speed_kph or Speed [km/h]) and a time or distance column. Files are validated, size-limited and never executed.</p>
        <div className="flex flex-wrap items-center gap-3">
          <input type="file" accept=".csv" aria-label="Telemetry CSV" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <Button disabled={!file || up.isPending} onClick={() => up.mutate()}>{up.isPending ? "Uploading…" : "Upload and validate"}</Button>
        </div>
        {up.error && <div className="mt-3"><ErrorState error={up.error} /></div>}
        {up.data && <p className="mt-3 text-sm text-emerald-400" role="status">Accepted: driver {up.data.driver}, laps {up.data.laps.join(", ")} (session {up.data.session_id}). Reload the session list to explore it.</p>}
      </Card>
    </>
  );
}
