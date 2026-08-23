"""Generate synthetic CAN bus data for testing the analysis engine."""
from __future__ import annotations

import random
import struct

import numpy as np

from .models import CANFrame


def generate_toyota_tacoma_dump(
    duration: float = 10.0,
    steering_action: bool = False,
    rpm_action: bool = False,
    door_action: bool = False,
    brake_action: bool = False,
) -> list[CANFrame]:
    """Generate realistic CAN frames mimicking a 2015 Toyota Tacoma.

    If an action flag is True, the signal will change during the middle
    portion of the capture (25%-75% of duration).
    """
    frames = []
    t = 0.0

    # Message periods (seconds)
    periods = {
        0x025: 0.010,  # Steering angle - 10ms
        0x024: 0.010,  # Kinematics/yaw
        0x0AA: 0.010,  # Wheel speeds
        0x0B4: 0.020,  # Vehicle speed
        0x2C4: 0.020,  # Engine RPM
        0x2C1: 0.100,  # Throttle
        0x224: 0.030,  # Brake module
        0x127: 0.100,  # Gear
        0x260: 0.020,  # Steering torque
        0x620: 0.500,  # Body (doors, odometer)
        0x3B3: 0.500,  # RPM slow
        0x610: 0.500,  # Speed slow
    }

    # Track next send time per arb ID
    next_send = {arb_id: 0.0 for arb_id in periods}

    # State
    steering_deg = 0.0    # -500 to 500
    rpm = 800.0           # idle RPM
    speed_kph = 0.0
    brake_pressed = False
    door_open = False
    gear = 4              # D

    action_start = duration * 0.25
    action_end = duration * 0.75

    while t < duration:
        # Find next message to send
        next_arb = min(next_send, key=next_send.get)
        t = next_send[next_arb]
        if t >= duration:
            break
        next_send[next_arb] = t + periods[next_arb] + random.gauss(0, periods[next_arb] * 0.02)

        in_action = action_start <= t <= action_end
        action_progress = (t - action_start) / (action_end - action_start) if in_action else 0.0

        # Update state based on actions
        if steering_action and in_action:
            # Sweep: center → left → right → center
            steering_deg = 500.0 * np.sin(action_progress * 2 * np.pi)
        else:
            steering_deg = random.gauss(0, 2)  # slight jitter at center

        if rpm_action and in_action:
            # Ramp up to 3000 then back down
            rpm = 800 + 2200 * np.sin(action_progress * np.pi)
        else:
            rpm = 800 + random.gauss(0, 20)

        if door_action and in_action:
            door_open = action_progress < 0.6  # open for first 60%
        else:
            door_open = False

        if brake_action and in_action:
            brake_pressed = True
        else:
            brake_pressed = False

        # Build frame data
        data = _build_frame_data(next_arb, steering_deg, rpm, speed_kph,
                                  brake_pressed, door_open, gear, t)
        frames.append(CANFrame(timestamp=t, arb_id=next_arb, data=data))

    frames.sort(key=lambda f: f.timestamp)
    return frames


def _build_frame_data(
    arb_id: int,
    steering_deg: float,
    rpm: float,
    speed_kph: float,
    brake_pressed: bool,
    door_open: bool,
    gear: int,
    t: float,
) -> bytes:
    """Build 8-byte CAN data for a given arb ID."""
    noise = lambda: random.randint(0, 255)

    if arb_id == 0x025:
        # Steering angle: 12-bit signed at bits 3-14, scale 1.5
        raw = int(steering_deg / 1.5) & 0xFFF
        if steering_deg < 0:
            raw = raw | 0xF000  # sign extend for storage
            raw = raw & 0xFFF
        # Pack into bytes (big-endian DBC convention)
        b0 = ((raw >> 4) & 0xFF)
        b1 = ((raw & 0x0F) << 4) | (noise() & 0x0F)
        return bytes([b0, b1, noise(), noise(), noise(), noise(), noise(), noise()])

    elif arb_id == 0x2C4:
        # Engine RPM: 16-bit at bits 7, scale 0.78125, big-endian
        raw = int(rpm / 0.78125) & 0xFFFF
        return struct.pack(">H", raw) + bytes([noise() for _ in range(6)])

    elif arb_id == 0x224:
        # Brake module: BRAKE_PRESSED at bit 5 (1-bit), BRAKE_PRESSURE 12-bit at bit 43
        pressure = 200 if brake_pressed else 0
        b0 = (1 << 5) if brake_pressed else 0
        # pressure in bytes 5-6 (bits 40-51)
        return bytes([b0, noise(), noise(), noise(), noise(),
                      (pressure >> 4) & 0xFF, (pressure & 0x0F) << 4 | (noise() & 0x0F),
                      noise()])

    elif arb_id == 0x620:
        # Body: door status at bit 42 (byte 5, bit 2)
        b5 = (1 << 2) if door_open else 0
        return bytes([noise(), noise(), noise(), noise(), noise(), b5, noise(), noise()])

    elif arb_id == 0x2C1:
        # Throttle pedal: byte 7 (bits 55), scale 0.005
        throttle_pct = max(0, (rpm - 800) / 2200) if rpm > 800 else 0
        raw = int(throttle_pct / 0.005) & 0xFF
        return bytes([noise(), noise(), noise(), noise(), noise(), noise(), noise(), raw])

    elif arb_id == 0x127:
        # Gear: 4-bit at bit 47
        b5 = (gear & 0x0F) << 4
        return bytes([noise(), noise(), noise(), noise(), noise(), b5, noise(), noise()])

    elif arb_id == 0x0B4:
        # Vehicle speed: 16-bit at bit 47, scale 0.01
        raw = int(speed_kph / 0.01) & 0xFFFF
        counter = int(t * 10) & 0xFF
        checksum = (arb_id + 8 + raw + counter) & 0xFF
        return bytes([noise(), noise(), noise(), noise(),
                      noise(), (raw >> 8) & 0xFF, raw & 0xFF, checksum])

    else:
        # Other messages: just noise with some stable bytes
        base = [noise() for _ in range(8)]
        # Make some bytes stable (counters, checksums, constants)
        base[0] = (int(t * 50) & 0xFF)  # counter
        return bytes(base)


def generate_test_pair(
    test_name: str,
    baseline_duration: float = 5.0,
    action_duration: float = 10.0,
) -> tuple[list[CANFrame], list[CANFrame]]:
    """Generate a baseline + action pair for a specific test."""
    action_flags = {
        "steering_angle": {"steering_action": True},
        "engine_rpm": {"rpm_action": True},
        "throttle_pedal": {"rpm_action": True},
        "door_open": {"door_action": True},
        "brake_pedal": {"brake_action": True},
        "brake_pressure": {"brake_action": True},
    }

    flags = action_flags.get(test_name, {})

    baseline = generate_toyota_tacoma_dump(duration=baseline_duration)
    action = generate_toyota_tacoma_dump(duration=action_duration, **flags)

    return baseline, action
