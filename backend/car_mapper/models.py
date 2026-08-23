from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class SignalPattern(Enum):
    """Expected change pattern for a vehicle signal."""
    SWEEP = "sweep"          # Continuous range, min→max (steering, throttle)
    RAMP = "ramp"            # Gradual increase then decrease (RPM, speed)
    TOGGLE = "toggle"        # Binary on/off (door, brake bool, seatbelt)
    PERIODIC = "periodic"    # Repeating pattern (turn signal, hazards)
    DISCRETE = "discrete"    # Small set of distinct values (gear selector)
    STEP = "step"            # Single step change, holds (parking brake)


class Endianness(Enum):
    BIG = "big"
    LITTLE = "little"


@dataclass
class CANFrame:
    """Single CAN bus frame."""
    timestamp: float        # seconds
    arb_id: int             # arbitration ID
    data: bytes             # 0-8 bytes
    channel: str = "can0"

    @property
    def dlc(self) -> int:
        return len(self.data)


@dataclass
class SignalTest:
    """A predefined test the user performs to discover a signal."""
    name: str                       # e.g. "steering_angle"
    display_name: str               # e.g. "Steering Angle"
    instruction: str                # e.g. "Turn wheel fully left, then fully right"
    pattern: SignalPattern
    baseline_seconds: float = 5.0   # idle capture time
    action_seconds: float = 10.0    # action capture time
    min_change_threshold: float = 0.1   # minimum normalized change to consider
    expected_bit_lengths: list[int] = field(default_factory=lambda: [8, 10, 12, 16])


@dataclass
class SignalCandidate:
    """A candidate signal discovered by the diff/pattern engine."""
    arb_id: int
    start_bit: int
    bit_length: int
    endianness: Endianness
    signed: bool
    score: float                    # 0.0 - 1.0 confidence
    pattern_match: SignalPattern
    raw_values_baseline: list[int] = field(default_factory=list)
    raw_values_action: list[int] = field(default_factory=list)
    min_value: int = 0
    max_value: int = 0
    scale: Optional[float] = None
    offset: Optional[float] = None
    label: Optional[str] = None     # user-confirmed name

    @property
    def arb_id_hex(self) -> str:
        return f"0x{self.arb_id:03X}"
