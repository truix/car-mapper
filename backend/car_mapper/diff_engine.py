"""Diff engine: compare baseline vs action CAN captures to find changed signals."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .models import CANFrame, Endianness


@dataclass
class ArbIDStats:
    """Statistics for a single arbitration ID across a capture."""
    arb_id: int
    frame_count: int = 0
    avg_interval_ms: float = 0.0
    # Per-byte: min, max, unique count
    byte_mins: list[int] = field(default_factory=lambda: [255] * 8)
    byte_maxs: list[int] = field(default_factory=lambda: [0] * 8)
    byte_unique_counts: list[int] = field(default_factory=lambda: [0] * 8)
    # Per-bit: flip count (how many times each bit changed)
    bit_flip_counts: list[int] = field(default_factory=lambda: [0] * 64)
    # Raw time-series per byte for deeper analysis
    byte_timeseries: list[list[int]] = field(default_factory=lambda: [[] for _ in range(8)])
    timestamps: list[float] = field(default_factory=list)


@dataclass
class DiffResult:
    """Result of comparing baseline vs action for one arb ID."""
    arb_id: int
    # Per-bit: how much more it flipped during action vs baseline
    bit_change_score: list[float] = field(default_factory=lambda: [0.0] * 64)
    # Per-byte: range expansion during action
    byte_range_expansion: list[float] = field(default_factory=lambda: [0.0] * 8)
    # Overall change score (higher = more likely a relevant signal)
    total_score: float = 0.0
    # Was this arb ID present in baseline?
    new_during_action: bool = False
    # Time-series data from the action capture
    action_stats: ArbIDStats | None = None
    baseline_stats: ArbIDStats | None = None

    @property
    def arb_id_hex(self) -> str:
        return f"0x{self.arb_id:03X}"


def compute_stats(frames: list[CANFrame]) -> dict[int, ArbIDStats]:
    """Compute per-arb-ID statistics from a list of CAN frames."""
    grouped: dict[int, list[CANFrame]] = defaultdict(list)
    for f in frames:
        grouped[f.arb_id].append(f)

    stats = {}
    for arb_id, arb_frames in grouped.items():
        s = ArbIDStats(arb_id=arb_id, frame_count=len(arb_frames))

        # Compute average interval
        if len(arb_frames) > 1:
            intervals = [
                arb_frames[i + 1].timestamp - arb_frames[i].timestamp
                for i in range(len(arb_frames) - 1)
            ]
            s.avg_interval_ms = np.mean(intervals) * 1000

        # Per-byte and per-bit analysis
        byte_sets: list[set[int]] = [set() for _ in range(8)]
        prev_data: bytes | None = None

        for frame in arb_frames:
            s.timestamps.append(frame.timestamp)
            padded = frame.data.ljust(8, b"\x00")

            for byte_idx in range(8):
                val = padded[byte_idx]
                s.byte_timeseries[byte_idx].append(val)
                byte_sets[byte_idx].add(val)
                s.byte_mins[byte_idx] = min(s.byte_mins[byte_idx], val)
                s.byte_maxs[byte_idx] = max(s.byte_maxs[byte_idx], val)

            # Count bit flips
            if prev_data is not None:
                for byte_idx in range(8):
                    xor = padded[byte_idx] ^ prev_data[byte_idx]
                    for bit in range(8):
                        if xor & (1 << bit):
                            s.bit_flip_counts[byte_idx * 8 + bit] += 1
            prev_data = padded

        for byte_idx in range(8):
            s.byte_unique_counts[byte_idx] = len(byte_sets[byte_idx])

        stats[arb_id] = s

    return stats


def diff_captures(
    baseline_frames: list[CANFrame],
    action_frames: list[CANFrame],
    min_score: float = 0.05,
) -> list[DiffResult]:
    """Compare baseline vs action captures and return ranked diff results.

    Higher score = more likely to contain the signal triggered by the action.
    """
    baseline_stats = compute_stats(baseline_frames)
    action_stats = compute_stats(action_frames)

    results = []
    all_ids = set(baseline_stats.keys()) | set(action_stats.keys())

    for arb_id in all_ids:
        b = baseline_stats.get(arb_id)
        a = action_stats.get(arb_id)

        dr = DiffResult(arb_id=arb_id, action_stats=a, baseline_stats=b)

        if a is None:
            # Was in baseline but disappeared during action - not interesting
            continue

        if b is None:
            # New during action - could be relevant (e.g., a message only sent on event)
            dr.new_during_action = True
            dr.total_score = 0.5
            results.append(dr)
            continue

        # Normalize flip counts by frame count to get flip rate
        b_flip_rate = np.array(b.bit_flip_counts, dtype=float)
        if b.frame_count > 1:
            b_flip_rate /= b.frame_count

        a_flip_rate = np.array(a.bit_flip_counts, dtype=float)
        if a.frame_count > 1:
            a_flip_rate /= a.frame_count

        # Bits that flip MORE during action than baseline are interesting
        flip_diff = a_flip_rate - b_flip_rate
        dr.bit_change_score = flip_diff.tolist()

        # Byte range expansion: bytes whose range grew during action
        for byte_idx in range(8):
            b_range = b.byte_maxs[byte_idx] - b.byte_mins[byte_idx]
            a_range = a.byte_maxs[byte_idx] - a.byte_mins[byte_idx]
            if a_range > b_range:
                dr.byte_range_expansion[byte_idx] = (a_range - b_range) / 255.0

        # Total score: combine bit-flip increase + range expansion
        flip_score = float(np.sum(np.maximum(flip_diff, 0)))
        range_score = float(np.sum(dr.byte_range_expansion))
        dr.total_score = flip_score * 0.4 + range_score * 0.6

        if dr.total_score >= min_score:
            results.append(dr)

    # Sort by score descending
    results.sort(key=lambda r: r.total_score, reverse=True)
    return results


def extract_signal_values(
    frames: list[CANFrame],
    arb_id: int,
    start_bit: int,
    bit_length: int,
    endianness: Endianness = Endianness.BIG,
    signed: bool = False,
) -> list[tuple[float, int]]:
    """Extract a signal's values over time from frames.

    Returns list of (timestamp, raw_value) pairs.
    """
    values = []
    for frame in frames:
        if frame.arb_id != arb_id:
            continue

        padded = frame.data.ljust(8, b"\x00")
        raw = _extract_bits(padded, start_bit, bit_length, endianness)

        if signed and raw >= (1 << (bit_length - 1)):
            raw -= (1 << bit_length)

        values.append((frame.timestamp, raw))
    return values


def _extract_bits(data: bytes, start_bit: int, bit_length: int, endianness: Endianness) -> int:
    """Extract a multi-bit value from CAN data.

    start_bit uses DBC convention (bit position of MSB for big-endian).
    """
    if endianness == Endianness.BIG:
        return _extract_bits_big_endian(data, start_bit, bit_length)
    else:
        return _extract_bits_little_endian(data, start_bit, bit_length)


def _extract_bits_big_endian(data: bytes, start_bit: int, bit_length: int) -> int:
    """Big-endian (Motorola) bit extraction following DBC convention."""
    value = 0
    bits_read = 0
    bit_pos = start_bit

    while bits_read < bit_length:
        byte_idx = bit_pos // 8
        bit_in_byte = bit_pos % 8

        if byte_idx < len(data):
            bit_val = (data[byte_idx] >> bit_in_byte) & 1
            value |= bit_val << (bit_length - 1 - bits_read)

        bits_read += 1

        # DBC big-endian bit numbering: navigate the bit matrix
        if bit_in_byte == 0:
            bit_pos += 15  # jump to next row
        else:
            bit_pos -= 1

    return value


def _extract_bits_little_endian(data: bytes, start_bit: int, bit_length: int) -> int:
    """Little-endian (Intel) bit extraction."""
    value = 0
    for i in range(bit_length):
        bit_pos = start_bit + i
        byte_idx = bit_pos // 8
        bit_in_byte = bit_pos % 8
        if byte_idx < len(data):
            bit_val = (data[byte_idx] >> bit_in_byte) & 1
            value |= bit_val << i
    return value
