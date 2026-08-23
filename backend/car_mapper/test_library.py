"""Predefined signal tests for guided CAN bus discovery."""
from __future__ import annotations

from .models import SignalPattern, SignalTest

# ─── Powertrain ────────────────────────────────────────────────────────────────

STEERING_ANGLE = SignalTest(
    name="steering_angle",
    display_name="Steering Angle",
    instruction="With the engine running, turn the steering wheel slowly all the way LEFT, "
                "then all the way RIGHT, then back to center.",
    pattern=SignalPattern.SWEEP,
    baseline_seconds=5.0,
    action_seconds=15.0,
    expected_bit_lengths=[10, 12, 16],
)

ENGINE_RPM = SignalTest(
    name="engine_rpm",
    display_name="Engine RPM",
    instruction="With the car in PARK, press the gas pedal to rev the engine to about 3000 RPM, "
                "hold for 2 seconds, then release.",
    pattern=SignalPattern.RAMP,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[16],
)

VEHICLE_SPEED = SignalTest(
    name="vehicle_speed",
    display_name="Vehicle Speed",
    instruction="Drive forward slowly (5-20 mph), then come to a complete stop.",
    pattern=SignalPattern.RAMP,
    baseline_seconds=5.0,
    action_seconds=15.0,
    expected_bit_lengths=[8, 16],
)

THROTTLE_PEDAL = SignalTest(
    name="throttle_pedal",
    display_name="Throttle Pedal Position",
    instruction="Slowly press the gas pedal from 0% to 100%, then slowly release back to 0%.",
    pattern=SignalPattern.SWEEP,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[8, 10, 16],
)

BRAKE_PEDAL = SignalTest(
    name="brake_pedal",
    display_name="Brake Pedal",
    instruction="Press the brake pedal firmly, hold for 3 seconds, then release.",
    pattern=SignalPattern.STEP,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 8, 12, 16],
)

BRAKE_PRESSURE = SignalTest(
    name="brake_pressure",
    display_name="Brake Pressure",
    instruction="Press the brake pedal slowly from light to hard, then release slowly.",
    pattern=SignalPattern.SWEEP,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[8, 12, 16],
)

GEAR_POSITION = SignalTest(
    name="gear_position",
    display_name="Gear Position",
    instruction="With your foot on the brake, shift through P → R → N → D (pause 3 seconds in each).",
    pattern=SignalPattern.DISCRETE,
    baseline_seconds=5.0,
    action_seconds=20.0,
    expected_bit_lengths=[4, 8],
)

# ─── Body / Electrical ────────────────────────────────────────────────────────

TURN_SIGNAL = SignalTest(
    name="turn_signal",
    display_name="Turn Signal",
    instruction="Turn on the LEFT turn signal, wait 5 seconds, then turn it off.",
    pattern=SignalPattern.PERIODIC,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 8],
)

DOOR_OPEN = SignalTest(
    name="door_open",
    display_name="Door Open/Close",
    instruction="Open the driver door, wait 3 seconds, then close it.",
    pattern=SignalPattern.TOGGLE,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 8],
)

HEADLIGHTS = SignalTest(
    name="headlights",
    display_name="Headlights",
    instruction="Turn the headlights ON, wait 3 seconds, then turn them OFF.",
    pattern=SignalPattern.TOGGLE,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 8],
)

SEATBELT = SignalTest(
    name="seatbelt",
    display_name="Seatbelt",
    instruction="Unbuckle your seatbelt, wait 3 seconds, then buckle it.",
    pattern=SignalPattern.TOGGLE,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 8],
)

PARKING_BRAKE = SignalTest(
    name="parking_brake",
    display_name="Parking Brake",
    instruction="Engage the parking brake, wait 3 seconds, then release it.",
    pattern=SignalPattern.TOGGLE,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 8],
)

HORN = SignalTest(
    name="horn",
    display_name="Horn",
    instruction="Press the horn briefly (1 second), then release.",
    pattern=SignalPattern.STEP,
    baseline_seconds=5.0,
    action_seconds=5.0,
    expected_bit_lengths=[1, 8],
)

WINDOW = SignalTest(
    name="window",
    display_name="Window Position",
    instruction="Roll the driver window all the way down, then all the way back up.",
    pattern=SignalPattern.SWEEP,
    baseline_seconds=5.0,
    action_seconds=15.0,
    expected_bit_lengths=[8, 16],
)

WIPER = SignalTest(
    name="wiper",
    display_name="Windshield Wiper",
    instruction="Turn the wipers ON to the slowest setting, wait 5 seconds, then turn OFF.",
    pattern=SignalPattern.PERIODIC,
    baseline_seconds=5.0,
    action_seconds=10.0,
    expected_bit_lengths=[1, 2, 4, 8],
)

# ─── All tests ─────────────────────────────────────────────────────────────────

ALL_TESTS: dict[str, SignalTest] = {
    t.name: t for t in [
        STEERING_ANGLE, ENGINE_RPM, VEHICLE_SPEED, THROTTLE_PEDAL,
        BRAKE_PEDAL, BRAKE_PRESSURE, GEAR_POSITION,
        TURN_SIGNAL, DOOR_OPEN, HEADLIGHTS, SEATBELT,
        PARKING_BRAKE, HORN, WINDOW, WIPER,
    ]
}

# Suggested test order: easy/safe first, driving tests last
RECOMMENDED_ORDER = [
    "door_open", "seatbelt", "headlights", "turn_signal", "horn", "wiper",
    "parking_brake", "steering_angle", "gear_position",
    "brake_pedal", "brake_pressure", "throttle_pedal",
    "engine_rpm", "vehicle_speed", "window",
]
