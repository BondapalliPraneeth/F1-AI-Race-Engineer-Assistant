import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { Async, Button, Card, ErrorState, PageHeader, Spinner, Stat } from "../components/ui";
import { Plot } from "../components/Plot";
import { LapPicker } from "../components/LapPicker";
import { formatLap, fmt, signed } from "../lib/utils";
import { useMutation } from "@tanstack/react-query";

export default function Prediction() {
  const { sessionId } = useSession();
  const info = useQuery({ queryKey: ["session", sessionId], queryFn: () => api.session(sessionId!), enabled: sessionId !== null });
  const model = useQuery({ queryKey: ["model-info"], queryFn: api.modelInfo });
  const [driver, setDriver] = useState("");
  const [lap, setLap] = useState<number | null>(null);
  const drivers = info.data?.drivers.map((d) => d.code) ?? [];
  const d0 = driver || drivers[0] || "";
  const pred = useMutation({ mutationFn: () => api.predict(sessionId!, d0, lap!) });

  if (sessionId === null || info.isLoading) return <Spinner />;
  return (
    <>
      <PageHeader title="Lap-time prediction" sub="Predicts the next clean lap as a change from the previous clean lap. The target lap's time is hidden from the model." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Predict a lap">
          <div className="flex flex-wrap items-end gap-4">
            <LapPicker label="Predict from" sessionId={sessionId} drivers={drivers} driver={d0} lap={lap} onDriver={(d) => { setDriver(d); setLap(null); }} onLap={setLap} />
            <Button disabled={lap === null || pred.isPending} onClick={() => pred.mutate()}>{pred.isPending ? "Predicting…" : "Predict this lap"}</Button>
          </div>
          <p className="mt-2 text-xs text-pit-mute">The selected lap is the one predicted; features use only earlier laps.</p>
          {pred.error && <div className="mt-4"><ErrorState error={pred.error} /></div>}
          {pred.data && (
            <div className="mt-4 space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <Stat label="Predicted" value={formatLap(pred.data.predicted_lap_s)} sub={`${signed(pred.data.predicted_delta_s)} vs previous`} />
                <Stat label="Actual" value={pred.data.actual_lap_s !== null ? formatLap(pred.data.actual_lap_s) : "n/a"} sub={pred.data.actual_lap_s !== null ? `error ${signed(pred.data.predicted_lap_s - pred.data.actual_lap_s)}` : "not recorded"} />
                <Stat label="Typical error" value={`± ${fmt(pred.data.typical_error_s, 3)} s`} sub="cross-validated MAE" />
              </div>
              <p className="text-xs text-pit-mute">{pred.data.interval_note}</p>
              <Plot height={240} data={[{ type: "bar", orientation: "h", y: pred.data.top_factors.map((f) => f.feature).reverse(), x: pred.data.top_factors.map((f) => f.shap_s).reverse(), marker: { color: pred.data.top_factors.map((f) => (f.shap_s > 0 ? "#e10600" : "#5ac8fa")).reverse() } }]}
                layout={{ xaxis: { title: { text: "SHAP contribution (s): + slower, − faster" } }, margin: { l: 130, r: 16, t: 10, b: 44 }, hovermode: "closest" }} />
            </div>
          )}
        </Card>
        <Card title="Model validation (real cross-validation)">
          <Async q={model}>{(m) => (
            <div className="space-y-3 text-sm">
              <p className="text-pit-mute">{m.data.rows.toLocaleString()} laps · {m.data.sessions} sessions · {m.data.drivers} drivers. {m.validation}</p>
              <table className="w-full">
                <thead className="text-left text-xs uppercase text-pit-mute"><tr><th>Model</th><th>MAE (s)</th><th>RMSE (s)</th></tr></thead>
                <tbody className="mono">
                  {(["previous_lap", "ridge", "xgboost"] as const).map((k) => [k, m.cv[k]] as const).map(([k, v]) => (
                    <tr key={k} className="border-t border-pit-line"><td className="py-1">{k}</td><td>{fmt(v.mae_delta_s)}</td><td>{fmt(v.rmse_delta_s)}</td></tr>
                  ))}
                </tbody>
              </table>
              <p>Improvement over the previous-lap baseline: <span className="mono text-white">{fmt(m.cv.improvement_over_previous_lap_mae_s)} s</span> MAE. This is modest; lap-to-lap noise dominates.</p>
              <ul className="list-disc space-y-1 pl-5 text-xs text-pit-mute">{m.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
            </div>
          )}</Async>
        </Card>
      </div>
    </>
  );
}
