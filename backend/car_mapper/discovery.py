"""Discovery controller: orchestrates the full test→capture→analyze→confirm flow."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .diff_engine import diff_captures
from .models import CANFrame, SignalCandidate, SignalTest
from .pattern_matcher import find_signals
from .test_library import ALL_TESTS, RECOMMENDED_ORDER


class TestPhase(Enum):
    IDLE = "idle"
    BASELINE = "baseline"       # capturing idle data
    READY = "ready"             # baseline done, waiting for user to start action
    ACTION = "action"           # capturing during user action
    ANALYZING = "analyzing"     # running analysis
    RESULTS = "results"         # showing results, waiting for confirmation


@dataclass
class DiscoverySession:
    """Manages the state of a guided discovery session."""
    confirmed_signals: dict[str, SignalCandidate] = field(default_factory=dict)
    current_test: SignalTest | None = None
    current_phase: TestPhase = TestPhase.IDLE
    baseline_frames: list[CANFrame] = field(default_factory=list)
    action_frames: list[CANFrame] = field(default_factory=list)
    last_candidates: list[SignalCandidate] = field(default_factory=list)
    completed_tests: list[str] = field(default_factory=list)
    skipped_tests: list[str] = field(default_factory=list)

    @property
    def remaining_tests(self) -> list[str]:
        done = set(self.completed_tests) | set(self.skipped_tests)
        return [t for t in RECOMMENDED_ORDER if t not in done]

    @property
    def progress(self) -> dict:
        total = len(RECOMMENDED_ORDER)
        return {
            "completed": len(self.completed_tests),
            "skipped": len(self.skipped_tests),
            "remaining": len(self.remaining_tests),
            "total": total,
            "percent": int((len(self.completed_tests) / total) * 100) if total else 0,
        }

    def start_test(self, test_name: str) -> SignalTest:
        """Begin a new test."""
        self.current_test = ALL_TESTS[test_name]
        self.current_phase = TestPhase.BASELINE
        self.baseline_frames = []
        self.action_frames = []
        self.last_candidates = []
        return self.current_test

    def start_next_test(self) -> SignalTest | None:
        """Start the next recommended test."""
        remaining = self.remaining_tests
        if not remaining:
            return None
        return self.start_test(remaining[0])

    def finish_baseline(self, frames: list[CANFrame]):
        """Store baseline capture and transition to ready phase."""
        self.baseline_frames = frames
        self.current_phase = TestPhase.READY

    def start_action(self):
        """Begin action capture phase."""
        self.current_phase = TestPhase.ACTION

    def finish_action(self, frames: list[CANFrame]) -> list[SignalCandidate]:
        """Store action capture, run analysis, return candidates."""
        self.action_frames = frames
        self.current_phase = TestPhase.ANALYZING

        # Run diff engine
        diff_results = diff_captures(self.baseline_frames, self.action_frames)

        # Run pattern matcher
        candidates = find_signals(
            self.current_test,
            diff_results,
            self.baseline_frames,
            self.action_frames,
        )

        self.last_candidates = candidates
        self.current_phase = TestPhase.RESULTS
        return candidates

    def confirm_signal(self, candidate_index: int = 0) -> SignalCandidate:
        """Confirm a candidate as the correct signal."""
        candidate = self.last_candidates[candidate_index]
        candidate.label = self.current_test.name
        self.confirmed_signals[self.current_test.name] = candidate
        self.completed_tests.append(self.current_test.name)
        self.current_phase = TestPhase.IDLE
        return candidate

    def skip_test(self):
        """Skip the current test."""
        if self.current_test:
            self.skipped_tests.append(self.current_test.name)
        self.current_phase = TestPhase.IDLE

    def export_dbc(self) -> str:
        """Export confirmed signals as a DBC file."""
        lines = [
            'VERSION ""',
            "",
            "NS_ :",
            "",
            "BS_:",
            "",
            "BU_:",
            "",
        ]

        # Group signals by arb ID
        by_arb: dict[int, list[SignalCandidate]] = {}
        for sig in self.confirmed_signals.values():
            by_arb.setdefault(sig.arb_id, []).append(sig)

        for arb_id in sorted(by_arb.keys()):
            sigs = by_arb[arb_id]
            # Message definition
            msg_name = f"MSG_{arb_id:03X}"
            lines.append(f'BO_ {arb_id} {msg_name}: 8 Vector__XXX')

            for sig in sigs:
                name = sig.label or f"SIG_{arb_id:03X}_{sig.start_bit}"
                byte_order = 0 if sig.endianness.value == "big" else 1
                sign = "-" if sig.signed else "+"
                scale = sig.scale or 1.0
                offset = sig.offset or 0.0
                lines.append(
                    f' SG_ {name} : {sig.start_bit}|{sig.bit_length}@{byte_order}{sign} '
                    f'({scale},{offset}) [{sig.min_value}|{sig.max_value}] "" Vector__XXX'
                )

            lines.append("")

        return "\n".join(lines)
