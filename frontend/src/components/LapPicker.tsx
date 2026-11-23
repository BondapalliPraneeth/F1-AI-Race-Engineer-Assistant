import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Select } from "./ui";
import { formatLap } from "../lib/utils";

/** Driver + lap selector. Laps come from the stored lap table for that driver. */
export function LapPicker({ label, sessionId, drivers, driver, lap, onDriver, onLap }: {
  label: string; sessionId: number; drivers: string[]; driver: string; lap: number | null; onDriver: (d: string) => void; onLap: (l: number) => void;
}) {
  const laps = useQuery({
    queryKey: ["laps-pick", sessionId, driver],
    queryFn: () => api.laps(sessionId, { driver, limit: 120 }),
    enabled: !!driver,
  });
  const items = (laps.data?.items ?? []).filter((l) => l.lap_time_s !== null);
  useEffect(() => {
    if (!items.length) return;
    if (lap === null || !items.some((l) => l.lap_number === lap)) {
      const best = items.filter((l) => l.clean).sort((a, b) => a.lap_time_s! - b.lap_time_s!)[0] ?? items[0];
      onLap(best.lap_number);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items.length, driver]);
  return (
    <div className="flex gap-3">
      <Select label={`${label} driver`} value={driver} onChange={onDriver} options={drivers.map((d) => ({ value: d, label: d }))} />
      <Select label={`${label} lap`} value={String(lap ?? "")} onChange={(v) => onLap(Number(v))}
        options={items.map((l) => ({ value: String(l.lap_number), label: `Lap ${l.lap_number} · ${formatLap(l.lap_time_s)}${l.clean ? "" : " *"}` }))} />
    </div>
  );
}
