import { Card, PageHeader } from "../components/ui";

const SECTIONS: { t: string; items: string[] }[] = [
  { t: "Data", items: [
    "Race data comes from the OpenF1 historical API: 24 sessions from the 2024 season with laps, stints, pit stops, weather and car telemetry. FastF1 was not used because it requires credentials.",
    "Nothing is synthesised. Where a channel is missing it is shown as unavailable.",
    "Distance is integrated from speed on a 5 m grid, not measured by GPS, so lap length and corner positions carry a small error.",
  ] },
  { t: "Clean laps", items: ["A clean lap is timed, after lap 1, not a pit in/out lap and not neutralised (safety car / red flag). All pace statistics use clean laps only."] },
  { t: "Lap-time prediction", items: [
    "Target: the next clean lap as a change from the previous clean lap. Features: lags, tyre age, fuel-load proxy and weather.",
    "Validation: 5-fold GroupKFold by session, so every test fold is a race the model never saw.",
    "Result: XGBoost MAE 0.386 s versus 0.410 s for 'repeat the previous lap'. The improvement is about 0.024 s (6%). It is real but small; lap-to-lap noise (traffic, errors) dominates.",
  ] },
  { t: "Strategy simulator", items: [
    "Pace = base + compound offset + degradation × tyre age + fuel effect × lap + driver effects (least squares with standard errors).",
    "Compounds with fewer than 40 clean laps are interpolated, labelled ASSUMED and never recommended. Negative degradation is clamped to 0 and flagged.",
    "Safety-car effects (pit loss ×0.5, pace ×1.4) are stated assumptions. Sensitivity runs vary pit loss ±3 s and degradation ±30%.",
    "The model ignores traffic, track position, undercut dynamics and weather changes.",
  ] },
  { t: "AI race engineer", items: [
    "Nine tools query the stored data. With an LLM key the model calls them; without one, a rule-based router picks tools and composes the answer, and the UI labels it 'demo router'.",
    "A grounding check compares every number in an answer with tool outputs (matching the precision shown, or a difference of two tool numbers). It is a heuristic: it catches invented figures but cannot verify reasoning or units.",
    "The live LLM path has been tested with a scripted provider only.",
  ] },
  { t: "Limitations", items: [
    "Telemetry exists for a subset of drivers per session. Weather is track-level, not per-corner.",
    "Not affiliated with Formula 1, the FIA or any team; no official branding is used.",
  ] },
];

export default function About() {
  return (
    <>
      <PageHeader title="Methodology" sub="How each number on this site is produced, and where it can be wrong." />
      <div className="grid gap-4 lg:grid-cols-2">
        {SECTIONS.map((s) => (
          <Card key={s.t} title={s.t}>
            <ul className="list-disc space-y-2 pl-5 text-sm text-pit-mute">{s.items.map((i, n) => <li key={n}>{i}</li>)}</ul>
          </Card>
        ))}
      </div>
    </>
  );
}
