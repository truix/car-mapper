"""End-to-end test: generate synthetic CAN data, run discovery, verify detection."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from car_mapper.discovery import DiscoverySession
from car_mapper.synthetic import generate_test_pair
from car_mapper.test_library import ALL_TESTS


def test_steering_discovery():
    """Test that steering angle is correctly identified from synthetic data."""
    print("=" * 60)
    print("TEST: Steering Angle Discovery")
    print("=" * 60)

    session = DiscoverySession()
    test = session.start_test("steering_angle")
    print(f"Instruction: {test.instruction}")
    print()

    baseline, action = generate_test_pair("steering_angle")
    print(f"Baseline frames: {len(baseline)}")
    print(f"Action frames:   {len(action)}")
    print()

    session.finish_baseline(baseline)
    session.start_action()
    candidates = session.finish_action(action)

    print(f"Found {len(candidates)} candidates:")
    for i, c in enumerate(candidates):
        print(f"  #{i+1}: {c.arb_id_hex} start_bit={c.start_bit} "
              f"len={c.bit_length} {c.endianness.value} "
              f"signed={c.signed} score={c.score:.3f} "
              f"range=[{c.min_value}, {c.max_value}]")
    print()

    # Should find steering at 0x025
    assert len(candidates) > 0, "No candidates found!"
    top = candidates[0]
    print(f"TOP CANDIDATE: {top.arb_id_hex} (expected 0x025)")
    assert top.arb_id == 0x025, f"Expected 0x025, got {top.arb_id_hex}"
    assert top.score > 0.3, f"Score too low: {top.score}"
    print("PASS: Correctly identified steering at 0x025\n")

    # Confirm and check DBC export
    session.confirm_signal(0)
    return True


def test_rpm_discovery():
    """Test that RPM is correctly identified."""
    print("=" * 60)
    print("TEST: Engine RPM Discovery")
    print("=" * 60)

    session = DiscoverySession()
    test = session.start_test("engine_rpm")
    print(f"Instruction: {test.instruction}")
    print()

    baseline, action = generate_test_pair("engine_rpm")
    print(f"Baseline frames: {len(baseline)}")
    print(f"Action frames:   {len(action)}")

    session.finish_baseline(baseline)
    session.start_action()
    candidates = session.finish_action(action)

    print(f"\nFound {len(candidates)} candidates:")
    for i, c in enumerate(candidates):
        print(f"  #{i+1}: {c.arb_id_hex} start_bit={c.start_bit} "
              f"len={c.bit_length} {c.endianness.value} "
              f"score={c.score:.3f}")
    print()

    assert len(candidates) > 0, "No candidates found!"
    # RPM should be in top candidates, at 0x2C4
    found_rpm = any(c.arb_id == 0x2C4 for c in candidates[:3])
    print(f"RPM (0x2C4) in top 3: {found_rpm}")
    assert found_rpm, "RPM not found in top 3 candidates"
    print("PASS: Correctly identified RPM\n")
    return True


def test_door_discovery():
    """Test that door open/close is correctly identified."""
    print("=" * 60)
    print("TEST: Door Open/Close Discovery")
    print("=" * 60)

    session = DiscoverySession()
    test = session.start_test("door_open")

    baseline, action = generate_test_pair("door_open")
    print(f"Baseline frames: {len(baseline)}")
    print(f"Action frames:   {len(action)}")

    session.finish_baseline(baseline)
    session.start_action()
    candidates = session.finish_action(action)

    print(f"\nFound {len(candidates)} candidates:")
    for i, c in enumerate(candidates):
        print(f"  #{i+1}: {c.arb_id_hex} start_bit={c.start_bit} "
              f"len={c.bit_length} score={c.score:.3f} "
              f"pattern={c.pattern_match.value}")
    print()

    assert len(candidates) > 0, "No candidates found!"
    found_door = any(c.arb_id == 0x620 for c in candidates[:3])
    print(f"Door (0x620) in top 3: {found_door}")
    assert found_door, "Door not found in top 3 candidates"
    print("PASS: Correctly identified door signal\n")
    return True


def test_full_session():
    """Test a multi-signal discovery session with DBC export."""
    print("=" * 60)
    print("TEST: Full Discovery Session + DBC Export")
    print("=" * 60)

    session = DiscoverySession()

    for test_name in ["steering_angle", "engine_rpm", "door_open"]:
        test = session.start_test(test_name)
        baseline, action = generate_test_pair(test_name)
        session.finish_baseline(baseline)
        session.start_action()
        candidates = session.finish_action(action)

        if candidates:
            session.confirm_signal(0)
            print(f"  {test_name}: confirmed {candidates[0].arb_id_hex}")
        else:
            session.skip_test()
            print(f"  {test_name}: skipped (no candidates)")

    print(f"\nProgress: {session.progress}")
    print(f"\nConfirmed signals: {len(session.confirmed_signals)}")

    dbc = session.export_dbc()
    print("\n--- DBC Output ---")
    print(dbc)
    print("--- End DBC ---\n")

    assert len(session.confirmed_signals) >= 2, "Should have confirmed at least 2 signals"
    assert "SG_" in dbc, "DBC should contain signal definitions"
    print("PASS: Full session completed with DBC export\n")
    return True


if __name__ == "__main__":
    results = []
    for test_fn in [test_steering_discovery, test_rpm_discovery, test_door_discovery, test_full_session]:
        try:
            results.append((test_fn.__name__, test_fn()))
        except Exception as e:
            print(f"FAIL: {e}")
            results.append((test_fn.__name__, False))

    print("\n" + "=" * 60)
    print("RESULTS:")
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}")
    print("=" * 60)

    all_passed = all(p for _, p in results)
    exit(0 if all_passed else 1)
