import { NavLink, Outlet, Link } from "react-router-dom";
import { Activity, BarChart3, Bot, CloudSun, FileText, Gauge, GitCompare, Info, LayoutDashboard, ListOrdered, Sparkles } from "lucide-react";
import { useSession } from "../lib/session";
import { cn } from "../lib/utils";
import { Select } from "./ui";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/sessions", label: "Sessions", icon: ListOrdered },
  { to: "/telemetry", label: "Telemetry", icon: Activity },
  { to: "/compare", label: "Compare", icon: GitCompare },
  { to: "/prediction", label: "Prediction", icon: Gauge },
  { to: "/strategy", label: "Strategy", icon: BarChart3 },
  { to: "/weather", label: "Weather", icon: CloudSun },
  { to: "/engineer", label: "AI Engineer", icon: Bot },
  { to: "/reports", label: "Reports", icon: FileText },
  { to: "/about", label: "Methodology", icon: Info },
];

export function SessionPicker() {
  const { sessionId, setSessionId, events } = useSession();
  const options = events.flatMap((e) =>
    e.sessions.map((s) => ({ value: String(s.id), label: `${e.year} R${e.round_number} ${e.name} (${s.session_type})${s.is_demo ? " [demo]" : ""}` })),
  );
  if (!options.length) return null;
  return <Select label="Session" value={String(sessionId ?? "")} onChange={(v) => setSessionId(Number(v))} options={options} />;
}

export default function Layout() {
  return (
    <div className="flex min-h-full">
      <aside className="hidden w-56 shrink-0 flex-col border-r border-pit-line bg-pit-panel md:flex">
        <Link to="/" className="flex items-center gap-2 px-5 py-5 text-lg font-bold">
          <Sparkles className="h-5 w-5 text-pit-red" /> Apex<span className="text-pit-red">Mind</span>
        </Link>
        <nav className="flex flex-col gap-1 px-2" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm", isActive ? "bg-pit-raised text-white border-l-2 border-pit-red" : "text-pit-mute hover:text-white")}>
              <Icon className="h-4 w-4" /> {label}
            </NavLink>
          ))}
        </nav>
        <p className="mt-auto p-4 text-[11px] leading-snug text-pit-mute">Independent project. Not affiliated with Formula 1, the FIA or any team.</p>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-end justify-between gap-4 border-b border-pit-line px-6 py-3">
          <nav className="flex gap-2 overflow-x-auto md:hidden" aria-label="Mobile">
            {NAV.map(({ to, label }) => (
              <NavLink key={to} to={to} className={({ isActive }) => cn("whitespace-nowrap rounded px-2 py-1 text-xs", isActive ? "bg-pit-red" : "bg-pit-raised")}>{label}</NavLink>
            ))}
          </nav>
          <div className="ml-auto w-full max-w-md"><SessionPicker /></div>
        </header>
        <main className="flex-1 p-6"><Outlet /></main>
      </div>
    </div>
  );
}
