"""PDF engineering report. Every figure and number is computed from stored data at generation time."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.services import data_access as da  # noqa: E402
from strategy.simulator import full_analysis  # noqa: E402
from strategy.weather import weather_summary  # noqa: E402
from telemetry.compare import compare_laps  # noqa: E402
from telemetry.insights import build_insights, session_kpis  # noqa: E402
from telemetry.laps import compare_drivers, format_lap_time, tyre_degradation  # noqa: E402

RED, INK, GREY = colors.HexColor("#e10600"), colors.HexColor("#15151e"), colors.HexColor("#6b6b76")


def _fig_to_image(fig, width_mm=170) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth, img.drawHeight = width_mm * mm, width_mm * mm * ratio
    return img


def _table(rows, col_widths=None, header=True) -> Table:
    t = Table(rows, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9c9d1")),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), INK), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(style))
    return t


def build_report_pdf(db: Session, session_id: int, out_path: Path, title: str | None = None,
                     driver_a: str | None = None, driver_b: str | None = None) -> dict:
    """Returns {'sections': [...], 'pages': n}. Sections that lack data are stated as unavailable, not omitted silently."""
    s = da.get_session_or_404(db, session_id)
    laps = da.laps_df(db, session_id)
    if laps.empty or laps["lap_time_s"].notna().sum() == 0:
        raise ValueError("Session has no timed laps; cannot build a report")
    ev, circuit = s.event, (s.event.circuit if s.event else None)
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=INK, fontSize=20, alignment=0)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=RED, fontSize=12, spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=GREY)
    story, sections = [], []

    name = ev.name if ev else f"Session {session_id}"
    story += [Paragraph(title or f"Engineering report: {name} ({s.session_type})", h1),
              Paragraph(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Data source: "
                        f"{'OpenF1 (openf1.org)' if s.source == 'openf1' else 'user-uploaded CSV'}. "
                        "Independent analysis; not affiliated with any racing series.", small), Spacer(1, 6)]

    kpis = session_kpis(laps)
    f = kpis["fastest_lap"]
    story += [Paragraph("1. Session summary", h2),
              Paragraph(f"Fastest lap {f['formatted']} by {f['driver']} on lap {f['lap']} ({f['compound']}). "
                        f"{kpis['laps_clean']} of {kpis['laps_total']} laps are clean "
                        f"(no pit in/out laps, no safety-car laps); median clean lap {kpis['median_clean_lap_s']} s.", body)]
    board = [["Pos", "Driver", "Fastest", "Lap", "Median clean (s)", "Laps"]] + [
        [i + 1, r["driver"], format_lap_time(r["fastest_lap_s"]), r["fastest_lap_number"],
         r["median_clean_lap_s"] if r["median_clean_lap_s"] is not None else "n/a", r["laps"]]
        for i, r in enumerate(kpis["leaderboard"][:20])]
    story += [Spacer(1, 4), _table(board)]
    sections.append("summary")

    # chart: fastest lap gap to best
    fig, ax = plt.subplots(figsize=(7, 2.8))
    lb = kpis["leaderboard"][:20]
    ax.bar([r["driver"] for r in lb], [r["fastest_lap_s"] - lb[0]["fastest_lap_s"] for r in lb], color="#e10600")
    ax.set_ylabel("Gap to fastest (s)"); ax.set_title("Fastest-lap gap by driver", fontsize=9)
    ax.tick_params(labelsize=7); ax.spines[["top", "right"]].set_visible(False)
    story += [Spacer(1, 6), _fig_to_image(fig)]

    insights = build_insights(laps, da.weather_df(db, session_id), circuit.pit_loss_s if circuit else None)
    story.append(Paragraph("2. Data-derived observations", h2))
    for i in insights:
        story.append(Paragraph(f"• {i.get('text') or i.get('insight') or i}", body))
    sections.append("insights")

    story.append(Paragraph("3. Driver comparison", h2))
    codes = da.telemetry_driver_codes(db, session_id)
    a, b = (driver_a or (codes[0] if codes else lb[0]["driver"])), (driver_b or (codes[1] if len(codes) > 1 else lb[1]["driver"]))
    try:
        cmp = compare_drivers(laps, a, b)
        d = cmp["fastest_lap_delta_s"]
        story.append(Paragraph(f"{a.upper()} vs {b.upper()}: fastest laps {cmp['a']['fastest_lap_s']:.3f} s and "
                               f"{cmp['b']['fastest_lap_s']:.3f} s ({abs(d):.3f} s gap in favour of {a.upper() if d < 0 else b.upper()}).", body))
        try:
            ta, tt_a, _ = da.lap_telemetry_clean(db, session_id, a, cmp["a"]["fastest_lap_number"])
            tb, tt_b, _ = da.lap_telemetry_clean(db, session_id, b, cmp["b"]["fastest_lap_number"])
            r = compare_laps(ta, tb, a.upper(), b.upper(), tt_a, tt_b)
            ser = r["series"]
            fig, axs = plt.subplots(2, 1, figsize=(7, 4), sharex=True)
            axs[0].plot(ser["distance_m"], ser["speed_kph_a"], color="#e10600", lw=1, label=a.upper())
            axs[0].plot(ser["distance_m"], ser["speed_kph_b"], color="#15151e", lw=1, label=b.upper())
            axs[0].set_ylabel("Speed (km/h)", fontsize=8); axs[0].legend(fontsize=7)
            axs[1].plot(ser["distance_m"], ser["delta_t_s"], color="#e10600", lw=1)
            axs[1].axhline(0, color="#999", lw=0.5)
            axs[1].set_ylabel(f"Delta {a.upper()}-{b.upper()} (s)", fontsize=8); axs[1].set_xlabel("Distance (m)", fontsize=8)
            for x in axs:
                x.tick_params(labelsize=7); x.spines[["top", "right"]].set_visible(False)
            story += [_fig_to_image(fig)] + [Paragraph(f"• {e}", body) for e in r["explanations"]]
            story.append(Paragraph("Positive delta means the first driver is slower. Distance is integrated from speed "
                                   "(accuracy about 1-2% of lap length).", small))
        except (da.NotFound, ValueError, KeyError) as exc:
            story.append(Paragraph(f"Telemetry comparison unavailable: {exc}", body))
    except (KeyError, ValueError) as exc:
        story.append(Paragraph(f"Driver comparison unavailable: {exc}", body))
    sections.append("comparison")

    story.append(Paragraph("4. Tyre degradation", h2))
    deg = tyre_degradation(laps)
    if deg:
        rows = [["Driver", "Stint", "Compound", "Laps", "Slope (s/lap)", "R2"]] + [
            [x["driver"], x["stint"], x["compound"], x["laps_used"], f"{x['slope_s_per_lap']:+.3f}", x["r2"]] for x in
            sorted(deg, key=lambda x: -x["slope_s_per_lap"])[:15]]
        story += [_table(rows), Paragraph("Slopes include fuel burn-off and understate pure tyre wear.", small)]
    else:
        story.append(Paragraph("Not enough clean laps per stint to estimate degradation.", body))
    sections.append("tyres")

    story.append(Paragraph("5. Strategy simulation", h2))
    pit, src = (circuit.pit_loss_s, circuit.pit_loss_source) if circuit and circuit.pit_loss_s else (None, "assumption")
    try:
        sim = full_analysis(laps, s.total_laps or int(laps["lap_number"].max()), pit, src or "measured")
        stints = " → ".join(f"{x['compound']} {x['laps']}" for x in sim["recommended"]["stints"])
        story.append(Paragraph(f"Best modelled strategy: {stints}; pit loss {sim['pit_loss']['seconds']:.2f} s ({sim['pit_loss']['source']}).", body))
        rows = [["Strategy", "Stops", "Total (s)", "Delta (s)"]] + [
            [" / ".join(f"{x['compound'][0]}{x['laps']}" for x in r["stints"]), r["n_stops"], f"{r['total_s']:.1f}", f"{r['delta_to_best_s']:.1f}"]
            for r in sim["ranked"]]
        story += [_table(rows), Paragraph(sim["confidence_note"], small)]
        for note in sim["assumptions"]:
            story.append(Paragraph(f"Assumption: {note}", small))
    except ValueError as exc:
        story.append(Paragraph(f"Strategy simulation unavailable: {exc}", body))
    sections.append("strategy")

    story.append(Paragraph("6. Weather", h2))
    w = weather_summary(da.weather_df(db, session_id))
    if w.get("available"):
        story.append(Paragraph(f"Air {w['air_temp_c']['min']}-{w['air_temp_c']['max']} °C, track {w['track_temp_c']['min']}-{w['track_temp_c']['max']} °C "
                               f"({w['n_observations']} observations from the data provider).", body))
    else:
        story.append(Paragraph("No weather observations stored for this session.", body))
    sections.append("weather")

    story += [PageBreak(), Paragraph("Methodology and limitations", h2),
              Paragraph("Clean laps exclude pit in/out laps, safety-car/VSC laps and the first lap. Telemetry is cleaned "
                        "(deduplicated, range-checked, short gaps interpolated) and aligned by integrated distance. "
                        "Strategy results come from a pace model fitted to this session's own laps; traffic, overtaking, "
                        "tyre warm-up and fuel-saving are not modelled. Differences of a few seconds are within model error.", body)]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm, title=title or name, author="ApexMind").build(story)
    return {"sections": sections}
