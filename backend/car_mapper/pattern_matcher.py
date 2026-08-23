"""Pattern matcher: score candidate signals against expected signal behaviors."""
from __future__ import annotations

import numpy as np
from scipy import stats as sp_stats

from .diff_engine import DiffResult, extract_signal_values
from .models import (
    CANFrame,
    Endianness,
    SignalCandidate,
    SignalPattern,
    SignalTest,
)


def find_signals(
    test: SignalTest,
    diff_results: list[DiffResult],
    baseline_frames: list[CANFrame],
    action_frames: list[CANFrame],
    max_candidates: int = 5,
) -> list[SignalCandidate]:
    """Find the best signal candidates for a given test.

    1. Take top diff results (most changed arb IDs)
    2. For each, try different bit windows (8, 10, 12, 16 bit)
    3. Score each against the expected pattern
    4. Return ranked candidates
    """
    candidates = []

    # Only look at top changed arb IDs
    top_diffs = diff_results[:20]

    for diff in top_diffs:
        if diff.action_stats is None:
            continue

        # Find which bytes changed most
        changed_bytes = _find_changed_byte_regions(diff)

        for start_byte, end_byte in changed_bytes:
            for bit_length in test.expected_bit_lengths:
                for endianness in [Endianness.BIG, Endianness.LITTLE]:
                    for signed in [True, False]:
                        start_bit = start_byte * 8 + 7 if endianness == Endianness.BIG else start_byte * 8

                        # Skip if bit window extends past 8 bytes
                        if start_byte + (bit_length + 7) // 8 > 8:
                            continue

                        baseline_vals = extract_signal_values(
                            baseline_frames, diff.arb_id, start_bit, bit_length, endianness, signed
                        )
                        action_vals = extract_signal_values(
                            action_frames, diff.arb_id, start_bit, bit_length, endianness, signed
                        )

                        if len(action_vals) < 5:
                            continue

                        score = _score_pattern(
                            test.pattern,
                            [v for _, v in baseline_vals],
                            [v for _, v in action_vals],
                        )

                        if score < test.min_change_threshold:
                            continue

                        candidate = SignalCandidate(
                            arb_id=diff.arb_id,
                            start_bit=start_bit,
                            bit_length=bit_length,
                            endianness=endianness,
                            signed=signed,
                            score=score,
                            pattern_match=test.pattern,
                            raw_values_baseline=[v for _, v in baseline_vals],
                            raw_values_action=[v for _, v in action_vals],
                            min_value=min(v for _, v in action_vals),
                            max_value=max(v for _, v in action_vals),
                        )
                        candidates.append(candidate)

    # Deduplicate overlapping candidates (same arb_id, overlapping bits)
    candidates = _deduplicate(candidates)

    # Sort by score and return top N
    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:max_candidates]


def _find_changed_byte_regions(diff: DiffResult) -> list[tuple[int, int]]:
    """Find contiguous byte regions that changed significantly."""
    regions = []
    threshold = 0.02  # minimum range expansion to consider

    in_region = False
    region_start = 0

    for i in range(8):
        changed = diff.byte_range_expansion[i] > threshold
        # Also check bit-level changes
        byte_bits = diff.bit_change_score[i * 8:(i + 1) * 8]
        bit_changed = any(b > 0.05 for b in byte_bits)

        if changed or bit_changed:
            if not in_region:
                region_start = i
                in_region = True
        else:
            if in_region:
                regions.append((region_start, i))
                in_region = False

    if in_region:
        regions.append((region_start, 8))

    # If no clear regions, try all byte positions
    if not regions:
        regions = [(i, i + 1) for i in range(8)]

    return regions


def _score_pattern(
    expected: SignalPattern,
    baseline_values: list[int],
    action_values: list[int],
) -> float:
    """Score how well action values match the expected pattern.

    Returns 0.0-1.0 confidence score.
    """
    if not action_values or len(action_values) < 3:
        return 0.0

    a = np.array(action_values, dtype=float)
    b = np.array(baseline_values, dtype=float) if baseline_values else np.array([a[0]])

    # Basic change detection: did the signal actually change?
    a_range = float(np.ptp(a))  # peak-to-peak range
    b_range = float(np.ptp(b)) if len(b) > 1 else 0.0

    if a_range == 0:
        return 0.0

    range_increase = (a_range - b_range) / max(a_range, 1)

    if expected == SignalPattern.SWEEP:
        return _score_sweep(a, b, range_increase)
    elif expected == SignalPattern.RAMP:
        return _score_ramp(a, b, range_increase)
    elif expected == SignalPattern.TOGGLE:
        return _score_toggle(a, b)
    elif expected == SignalPattern.PERIODIC:
        return _score_periodic(a, b)
    elif expected == SignalPattern.DISCRETE:
        return _score_discrete(a, b)
    elif expected == SignalPattern.STEP:
        return _score_step(a, b)
    else:
        return range_increase * 0.5


def _score_sweep(a: np.ndarray, b: np.ndarray, range_increase: float) -> float:
    """Score for continuous sweep (e.g. steering: full left → full right).

    Expects: monotonic-ish movement across a large range, smooth.
    """
    if range_increase < 0.1:
        return 0.0

    # Check for monotonic trend (at least in segments)
    # A full sweep should go mostly one direction then the other
    n = len(a)
    diffs = np.diff(a)

    # Split into first half and second half
    mid = n // 2
    first_half = diffs[:mid] if mid > 0 else diffs
    second_half = diffs[mid:] if mid > 0 else diffs

    # One half should trend positive, other negative (or vice versa)
    first_trend = np.mean(first_half) if len(first_half) > 0 else 0
    second_trend = np.mean(second_half) if len(second_half) > 0 else 0

    # Good sweep: one direction, then the other (or just one direction)
    directional_score = 0.0
    if first_trend * second_trend < 0:  # opposite signs
        directional_score = 0.8
    elif abs(first_trend) > 0 or abs(second_trend) > 0:
        directional_score = 0.4

    # Smoothness: low variance in consecutive differences
    smoothness = 1.0 - min(float(np.std(diffs) / (np.ptp(a) + 1e-10)), 1.0)

    # Combine scores
    return min(range_increase * 0.3 + directional_score * 0.4 + smoothness * 0.3, 1.0)


def _score_ramp(a: np.ndarray, b: np.ndarray, range_increase: float) -> float:
    """Score for ramp pattern (e.g. RPM: rev up then back down).

    Expects: increase, plateau or peak, decrease.
    """
    if range_increase < 0.1:
        return 0.0

    # Find if there's a clear peak
    peak_idx = int(np.argmax(a))
    trough_idx = int(np.argmin(a))

    # Peak should be somewhere in the middle-ish
    n = len(a)
    peak_position_score = 1.0 - abs(peak_idx - n / 2) / (n / 2)

    # Values before peak should trend up, after should trend down
    if peak_idx > 2 and peak_idx < n - 2:
        before_corr = float(np.corrcoef(np.arange(peak_idx), a[:peak_idx])[0, 1]) if peak_idx > 1 else 0
        after_corr = float(np.corrcoef(np.arange(n - peak_idx), a[peak_idx:])[0, 1]) if n - peak_idx > 1 else 0
        trend_score = (max(before_corr, 0) + max(-after_corr, 0)) / 2
    else:
        trend_score = 0.3

    return min(range_increase * 0.3 + peak_position_score * 0.3 + trend_score * 0.4, 1.0)


def _score_toggle(a: np.ndarray, b: np.ndarray) -> float:
    """Score for binary toggle (e.g. door open/close, brake pressed).

    Expects: 2 distinct values, sharp transitions.
    """
    unique_vals = np.unique(a)

    if len(unique_vals) == 2:
        # Perfect binary toggle
        transitions = np.sum(np.diff(a) != 0)
        if transitions >= 1:
            return 0.95
        return 0.7
    elif len(unique_vals) == 1:
        # No change during action - check if different from baseline
        b_unique = np.unique(b) if len(b) > 0 else unique_vals
        if len(b_unique) == 1 and b_unique[0] != unique_vals[0]:
            return 0.6
        return 0.0
    elif len(unique_vals) <= 4:
        return 0.3  # might be toggle with noise
    return 0.0


def _score_periodic(a: np.ndarray, b: np.ndarray) -> float:
    """Score for periodic pattern (e.g. turn signal blinking).

    Expects: repeating pattern with consistent frequency.
    """
    if len(a) < 10:
        return 0.0

    # Look for repeating toggles
    transitions = np.where(np.diff(a) != 0)[0]
    if len(transitions) < 3:
        return 0.0

    # Check regularity of transition intervals
    intervals = np.diff(transitions)
    if len(intervals) < 2:
        return 0.0

    cv = float(np.std(intervals) / (np.mean(intervals) + 1e-10))  # coefficient of variation
    regularity = max(1.0 - cv, 0.0)

    # Should have multiple transitions
    transition_score = min(len(transitions) / 6.0, 1.0)

    return min(regularity * 0.6 + transition_score * 0.4, 1.0)


def _score_discrete(a: np.ndarray, b: np.ndarray) -> float:
    """Score for discrete values (e.g. gear: P=1, R=2, N=3, D=4).

    Expects: small number of distinct values, clean steps.
    """
    unique_vals = np.unique(a)
    n_unique = len(unique_vals)

    if n_unique < 2 or n_unique > 10:
        return 0.0

    # Clean steps: should hold each value for multiple frames
    run_lengths = []
    current_val = a[0]
    current_run = 1
    for v in a[1:]:
        if v == current_val:
            current_run += 1
        else:
            run_lengths.append(current_run)
            current_val = v
            current_run = 1
    run_lengths.append(current_run)

    avg_run = np.mean(run_lengths) if run_lengths else 0
    stability_score = min(avg_run / 5.0, 1.0)  # prefer runs of 5+ frames

    # Ideal: 3-8 unique values
    count_score = 1.0 if 3 <= n_unique <= 8 else 0.5

    return min(stability_score * 0.6 + count_score * 0.4, 1.0)


def _score_step(a: np.ndarray, b: np.ndarray) -> float:
    """Score for step change (e.g. parking brake: off → on, holds).

    Expects: one clear transition, then holds.
    """
    transitions = np.where(np.abs(np.diff(a)) > 0)[0]

    if len(transitions) == 0:
        # Check if different from baseline
        if len(b) > 0 and np.mean(a) != np.mean(b):
            return 0.5
        return 0.0

    if len(transitions) <= 2:
        # 1-2 transitions is ideal for a step
        return 0.9

    if len(transitions) <= 5:
        return 0.5

    return 0.1  # too many transitions for a step


def _deduplicate(candidates: list[SignalCandidate]) -> list[SignalCandidate]:
    """Remove overlapping candidates, keeping highest scored."""
    if not candidates:
        return []

    candidates.sort(key=lambda c: c.score, reverse=True)
    kept = []

    for c in candidates:
        overlaps = False
        for k in kept:
            if c.arb_id == k.arb_id and _bits_overlap(c, k):
                overlaps = True
                break
        if not overlaps:
            kept.append(c)

    return kept


def _bits_overlap(a: SignalCandidate, b: SignalCandidate) -> bool:
    """Check if two candidates' bit ranges overlap."""
    # Simplified overlap check using byte ranges
    a_start_byte = a.start_bit // 8
    a_end_byte = a_start_byte + (a.bit_length + 7) // 8
    b_start_byte = b.start_bit // 8
    b_end_byte = b_start_byte + (b.bit_length + 7) // 8

    return a_start_byte < b_end_byte and b_start_byte < a_end_byte
