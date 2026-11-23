import { Link } from "react-router-dom";
import { Activity, BarChart3, Bot, CloudSun, FileText, Gauge, GitCompare, LayoutDashboard } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Button } from "../components/ui";

const FEATURES = [
  { icon: LayoutDashboard, t: "Session dashboard", d: "Fastest laps, sector bests, clean-lap pace and leaderboard from real race data." },
  { icon: Activity, t: "Telemetry analysis", d: "Speed, throttle, brake, gear and RPM on a distance axis with corner and braking detection." },
  { icon: GitCompare, t: "Driver comparison", d: "Cumulative time delta, mini-sector gains and rule-based explanations of where time is won." },
  { icon: Gauge, t: "Lap-time prediction", d: "XGBoost with SHAP, validated on whole held-out sessions and reported against a naive baseline." },
  { icon: BarChart3, t: "Strategy simulator", d: "Degradation model, pit-stop enumeration, safety-car and sensitivity analysis with labelled assumptions." },
  { icon: CloudSun, t: "Weather intelligence", d: "Observed conditions and an honest within-session sensitivity estimate." },
  { icon: Bot, t: "AI race engineer", d: "Tool-calling assistant whose numbers are checked against the tool outputs." },
  { icon: FileText, t: "PDF reports", d: "Downloadable race-analysis reports generated from the same data." },
];

export default function Landing() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, retry: 0 });
  return (
    <div className="min-h-full bg-pit-bg">
      <div className="mx-auto max-w-6xl px-6 py-16">
        <p className="text-xs uppercase tracking-[0.3em] text-pit-red">Independent motorsport analytics</p>
        <h1 className="mt-3 text-5xl font-extrabold tracking-tight md:text-6xl">Apex<span className="text-pit-red">Mind</span></h1>
        <p className="mt-4 max-w-2xl text-lg text-pit-mute">An AI race engineer assistant built on real OpenF1 data: telemetry, lap-time prediction, strategy simulation and grounded answers, with every assumption stated.</p>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <Link to="/dashboard"><Button>Open dashboard</Button></Link>
          <Link to="/about"><Button variant="ghost">Read the methodology</Button></Link>
          <span className="text-xs text-pit-mute" role="status">
            API: {health.isLoading ? "checking…" : health.data ? `${health.data.status}, database ${health.data.database}` : "unreachable"}
          </span>
        </div>
        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, t, d }) => (
            <div key={t} className="rounded-lg border border-pit-line bg-pit-panel p-4">
              <Icon className="h-5 w-5 text-pit-red" />
              <h3 className="mt-3 font-semibold">{t}</h3>
              <p className="mt-1 text-sm text-pit-mute">{d}</p>
            </div>
          ))}
        </div>
        <p className="mt-12 text-xs text-pit-mute">Not affiliated with Formula 1, the FIA, or any team. Data from the OpenF1 API; uploaded data is validated and treated as untrusted.</p>
      </div>
    </div>
  );
}
