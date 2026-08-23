"""Parse CAN log files in common formats into CANFrame objects."""
from __future__ import annotations

import csv
import re
from pathlib import Path

from .models import CANFrame


# candump format: (1622505600.123456) can0 0C1#8A00FF0000000000
_CANDUMP_RE = re.compile(
    r"\((\d+\.\d+)\)\s+(\w+)\s+([0-9A-Fa-f]+)#([0-9A-Fa-f]*)"
)

# SavvyCAN format: timestamp,id,extended,bus,len,b0,b1,...,b7
# python-can ASC format: timestamp channel id dir dlc data...
_ASC_RE = re.compile(
    r"^\s*(\d+\.?\d*)\s+(\w+)\s+([0-9A-Fa-f]+)\s+\w+\s+\w+\s+(\d)\s+(.*)"
)


def parse_file(path: str | Path) -> list[CANFrame]:
    """Auto-detect format and parse a CAN log file."""
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return _parse_csv(path)
    elif suffix == ".asc":
        return _parse_asc(path)
    else:
        # try candump first, then csv
        return _parse_candump(path)


def _parse_candump(path: Path) -> list[CANFrame]:
    frames = []
    with open(path, "r") as f:
        for line in f:
            m = _CANDUMP_RE.match(line.strip())
            if not m:
                continue
            ts = float(m.group(1))
            channel = m.group(2)
            arb_id = int(m.group(3), 16)
            data_hex = m.group(4)
            data = bytes.fromhex(data_hex) if data_hex else b""
            frames.append(CANFrame(timestamp=ts, arb_id=arb_id, data=data, channel=channel))
    return frames


def _parse_csv(path: Path) -> list[CANFrame]:
    """Parse SavvyCAN-style CSV or generic timestamp,id,data CSV."""
    frames = []
    with open(path, "r") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            return frames

        # Normalize header names
        header_lower = [h.strip().lower() for h in header]

        # Detect format by header
        if "time stamp" in header_lower or "timestamp" in header_lower:
            ts_col = next(i for i, h in enumerate(header_lower) if "time" in h)
            id_col = next(i for i, h in enumerate(header_lower) if h == "id" or h == "arbitration id")

            # Check if data is in separate byte columns or single column
            data_cols = [i for i, h in enumerate(header_lower) if h.startswith("b") and h[1:].isdigit()]
            single_data_col = next((i for i, h in enumerate(header_lower) if h == "data"), None)

            for row in reader:
                try:
                    ts = float(row[ts_col])
                    arb_id = int(row[id_col], 0)  # handles 0x prefix
                    if data_cols:
                        data = bytes(int(row[c], 0) for c in data_cols if c < len(row) and row[c].strip())
                    elif single_data_col is not None:
                        data = bytes.fromhex(row[single_data_col].replace(" ", ""))
                    else:
                        data = b""
                    frames.append(CANFrame(timestamp=ts, arb_id=arb_id, data=data))
                except (ValueError, IndexError, StopIteration):
                    continue
    return frames


def _parse_asc(path: Path) -> list[CANFrame]:
    frames = []
    with open(path, "r") as f:
        for line in f:
            m = _ASC_RE.match(line)
            if not m:
                continue
            ts = float(m.group(1))
            channel = m.group(2)
            arb_id = int(m.group(3), 16)
            dlc = int(m.group(4))
            data_parts = m.group(5).strip().split()[:dlc]
            data = bytes(int(b, 16) for b in data_parts)
            frames.append(CANFrame(timestamp=ts, arb_id=arb_id, data=data, channel=channel))
    return frames


def parse_raw_bytes(raw_lines: list[str]) -> list[CANFrame]:
    """Parse lines from a live socketcan capture."""
    frames = []
    for line in raw_lines:
        m = _CANDUMP_RE.match(line.strip())
        if m:
            ts = float(m.group(1))
            channel = m.group(2)
            arb_id = int(m.group(3), 16)
            data = bytes.fromhex(m.group(4)) if m.group(4) else b""
            frames.append(CANFrame(timestamp=ts, arb_id=arb_id, data=data, channel=channel))
    return frames
