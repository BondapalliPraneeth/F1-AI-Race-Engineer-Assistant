import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { formatLap, signed, fmt } from "../lib/utils";
import { SessionProvider } from "../lib/session";
import { Empty, ErrorState, Badge } from "../components/ui";
import Engineer from "../pages/Engineer";
import About from "../pages/About";
import Dashboard from "../pages/Dashboard";

vi.mock("../components/Plot", () => ({ Plot: () => <div data-testid="plot" /> }));

const EVENTS = { total: 1, items: [{ id: 1, year: 2024, round_number: 1, name: "Bahrain Grand Prix", circuit: "Sakhir", country: "Bahrain", sessions: [{ id: 5, session_type: "R", source: "openf1", total_laps: 57, is_demo: false }] }] };

function routes(map: Record<string, unknown>, status: Record<string, number> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(map).find((k) => String(url).includes(k));
    if (!key) return new Response(JSON.stringify({ detail: "no route" }), { status: 404 });
    return new Response(JSON.stringify(map[key]), { status: status[key] ?? 200, headers: { "Content-Type": "application/json" } });
  }));
}

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><MemoryRouter><SessionProvider>{ui}</SessionProvider></MemoryRouter></QueryClientProvider>,
  );
}

beforeEach(() => { vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* ignore */ } });

describe("formatting", () => {
  it("formats lap times", () => {
    expect(formatLap(92.608)).toBe("1:32.608");
    expect(formatLap(null)).toBe("n/a");
    expect(formatLap(9.5)).toBe("9.500");
  });
  it("signs deltas and handles missing", () => {
    expect(signed(0.123)).toBe("+0.123 s");
    expect(signed(-0.1)).toBe("-0.100 s");
    expect(fmt(undefined)).toBe("n/a");
  });
});

describe("ui primitives", () => {
  it("renders error and empty states", () => {
    render(<><ErrorState error={new Error("boom")} /><Empty>nothing</Empty><Badge>x</Badge></>);
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
    expect(screen.getByText("nothing")).toBeInTheDocument();
  });
});

describe("pages", () => {
  it("About states the honest ML result", () => {
    wrap(<About />);
    expect(screen.getByText(/improvement is about 0.024 s/i)).toBeInTheDocument();
    expect(screen.getByText(/FastF1 was not used/i)).toBeInTheDocument();
  });

  it("Dashboard shows real KPIs from the API and a clear message on failure", async () => {
    routes({
      "/events": EVENTS,
      "/sessions/5/summary": {
        session: { id: 5, session_type: "R", source: "openf1", is_demo: false, total_laps: 57, event: { id: 1, name: "Bahrain Grand Prix", year: 2024, date: null }, circuit: { name: "Sakhir", country: "Bahrain", locality: null, pit_loss_s: 23.25, pit_loss_source: "measured" }, data_provenance: "OpenF1", drivers: [], telemetry_drivers: [] },
        kpis: { fastest_lap: { driver: "VER", lap: 44, time_s: 92.608, compound: "SOFT", formatted: "1:32.608" }, average_clean_lap_s: 97, median_clean_lap_s: 96.5, best_sectors: {}, leaderboard: [{ driver: "VER", fastest_lap_s: 92.608, fastest_lap_number: 44, median_clean_lap_s: 96.2, laps: 57 }], laps_total: 1000, laps_clean: 800, neutralised_laps: 12, top_speed_kph: 320 },
        insights: [{ kind: "pace", text: "VER was fastest." }], analysis_status: "ok",
      },
    });
    wrap(<Dashboard />);
    expect(await screen.findAllByText("1:32.608")).not.toHaveLength(0);
    expect(screen.getByText("VER was fastest.")).toBeInTheDocument();
    expect(screen.getByText("real data")).toBeInTheDocument();
  });

  it("Dashboard surfaces API errors", async () => {
    routes({ "/events": EVENTS, "/sessions/5/summary": { detail: "Session not found" } }, { "/sessions/5/summary": 404 });
    wrap(<Dashboard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Session not found");
  });

  it("Engineer labels demo mode and shows grounding + tool calls", async () => {
    routes({
      "/events": EVENTS,
      "/ai/status": { mode: "demo_router", provider: null, tools: [], note: "No LLM key configured." },
      "/ai/ask": { conversation_id: 1, answer: "VER set the fastest lap: 1:32.608.", mode: "demo_router", grounding: { checked: 1, unsupported_numbers: [], grounded: true }, tool_calls: [{ name: "get_fastest_laps", args: {}, ok: true, result: {} }] },
    });
    wrap(<Engineer />);
    expect(await screen.findByText(/demo router \(no LLM key\)/i)).toBeInTheDocument();
    const input = await screen.findByLabelText("Question");
    await userEvent.type(input, "Who was fastest?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => expect(screen.getByText(/VER set the fastest lap/)).toBeInTheDocument());
    expect(screen.getByText(/grounded \(1 numbers checked\)/)).toBeInTheDocument();
    expect(screen.getByText(/Tool calls \(1\)/)).toBeInTheDocument();
  });
});
