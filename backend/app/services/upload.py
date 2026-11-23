"""Secure ingestion of user-uploaded telemetry CSV files."""
from __future__ import annotations

import io
import re
import uuid
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Driver, Lap, SessionDriver, TelemetryMetadata
from app.db.models import Session as SessionModel
from telemetry.cleaning import clean_telemetry
from telemetry.schema import LAP_COLUMN, TelemetryValidationError, resolve_columns

LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,8}$")
MAX_LAPS = 30


def parse_csv_bytes(data: bytes) -> pd.DataFrame:
    """Decode and parse untrusted bytes. The file is treated purely as data; nothing is executed."""
    if not data.strip():
        raise TelemetryValidationError(["File is empty"])
    if b"\x00" in data[:4096]:
        raise TelemetryValidationError(["File looks binary, not CSV text"])
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except UnicodeDecodeError as exc:  # pragma: no cover - latin-1 never fails
            raise TelemetryValidationError(["Could not decode file as text"]) from exc
    try:
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python")
    except Exception as exc:  # noqa: BLE001
        raise TelemetryValidationError([f"Could not parse CSV: {exc}"]) from exc
    if df.shape[1] < 2:
        raise TelemetryValidationError(["CSV needs at least two columns (e.g. Time and Speed)"])
    return df


def _guard_formula_cells(df: pd.DataFrame) -> None:
    """Reject spreadsheet-formula injection in text columns (cells starting with = + - @ that are not numbers)."""
    for col in df.select_dtypes(include="object").columns:
        bad = df[col].astype(str).str.match(r"^[=@]").any()
        if bad:
            raise TelemetryValidationError([f"Column '{col}' contains formula-like cells, which are not accepted"])


def ingest_upload(db: Session, data: bytes, label: str, filename: str) -> dict:
    settings = get_settings()
    if not LABEL_RE.match(label):
        raise TelemetryValidationError(["Label must be 1-8 characters: letters, digits, '-' or '_'"])
    if not filename.lower().endswith(".csv"):
        raise TelemetryValidationError(["Only .csv files are accepted"])
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise TelemetryValidationError([f"File exceeds {settings.max_upload_mb} MB limit"])

    raw = parse_csv_bytes(data)
    _guard_formula_cells(raw)
    mapping = resolve_columns(list(raw.columns))
    lap_col = next((c for c, canon in mapping.items() if canon == LAP_COLUMN), None)
    groups: list[tuple[int, pd.DataFrame]]
    if lap_col is not None:
        groups = [(int(k), g.drop(columns=[lap_col])) for k, g in raw.groupby(pd.to_numeric(raw[lap_col], errors="coerce").dropna())]
        if len(groups) > MAX_LAPS:
            raise TelemetryValidationError([f"Too many laps in one file ({len(groups)} > {MAX_LAPS})"])
    else:
        groups = [(1, raw)]

    frames, reports, lap_times = [], {}, {}
    for lap_no, g in groups:
        clean, rep = clean_telemetry(g.reset_index(drop=True))
        clean = clean.assign(lap_number=lap_no)
        frames.append(clean)
        reports[lap_no] = rep
        lap_times[lap_no] = float(clean["time_s"].iloc[-1])
    store = pd.concat(frames, ignore_index=True)

    ext_id = uuid.uuid4().hex
    out_dir = Path(settings.telemetry_store_dir) / "uploads"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ext_id}.parquet"  # server-generated name; client filename is never used for paths
    store.to_parquet(path, index=False)

    sess = SessionModel(session_type="UPLOAD", source="csv_upload", external_id=ext_id, is_demo=False,
                        total_laps=len(groups))
    db.add(sess)
    code = label.upper()
    drv = db.scalar(select(Driver).where(Driver.code == code)) or Driver(code=code, full_name=f"Upload {code}")
    db.add(drv)
    db.flush()
    db.add(SessionDriver(session_id=sess.id, driver_id=drv.id))
    for lap_no, t in lap_times.items():
        db.add(Lap(session_id=sess.id, driver_id=drv.id, lap_number=lap_no, lap_time_s=round(t, 3),
                   is_clean=True, neutralised=False))
    db.add(TelemetryMetadata(session_id=sess.id, driver_id=drv.id, storage_path=path.as_posix(),
                             channels=[c for c in store.columns if c != "lap_number"], n_samples=len(store),
                             source="csv_upload"))
    db.commit()
    return {"session_id": sess.id, "driver": code, "laps": sorted(lap_times),
            "lap_times_s": {k: round(v, 3) for k, v in lap_times.items()},
            "channels": [c for c in store.columns if c != "lap_number"], "cleaning_reports": reports}
