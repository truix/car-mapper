# Car Mapper

Find out which CAN bus message carries which signal, without a DBC file.

Given a vehicle you can poke at, the tool captures a baseline while nothing is
happening, captures again while you perform one specific action, diffs the two,
and ranks the byte ranges that changed in a way consistent with the signal you
were looking for.

## Why this exists

Vehicle CAN traffic is a firehose of unlabelled arbitration IDs. The usual way
to find, say, the brake pedal signal is to stare at a live capture and hope
something obvious blinks. That works for on/off signals and fails for anything
continuous, anything multiplexed, and anything that shares a byte with a
neighbouring signal.

This does it as a controlled experiment instead.

## How it works

```
  baseline capture  ──┐
                      ├──►  diff engine  ──►  pattern matcher  ──►  ranked
  action capture    ──┘     per-arb-ID          score against        candidates
                            byte statistics     expected behaviour
```

1. **Parse** (`parser.py`) reads candump, SavvyCAN and python-can ASC logs into
   a common frame type.
2. **Diff** (`diff_engine.py`) builds per-arbitration-ID statistics: frame count,
   average interval, and per-byte min, max and unique-value counts, then compares
   baseline against action.
3. **Match** (`pattern_matcher.py`) scores each candidate byte range against the
   behaviour the test expects. A brake pedal should ramp and return. A door latch
   should be a clean two-state flip. A speedometer should track monotonically.
   Scoring is statistical, not a hand-written rule per signal.
4. **Confirm** (`discovery.py`) walks the whole flow as a state machine
   (`IDLE → BASELINE → READY → ACTION → ANALYZING`) and asks you to repeat the
   action to confirm a candidate before it is accepted.

`test_library.py` carries the catalogue of standard tests and a recommended
order, since some signals are much easier to isolate once others are known.

`synthetic.py` generates known-answer traffic, so the matcher can be tested
without a car in the garage.

## Endianness

Candidates are scored in both byte orders. Guessing wrong is the most common way
to find a signal and then decide it is noise.

## Status

Backend is complete and tested against synthetic captures. Frontend is a thin
review UI over the candidate list.

## Legal

Use this on vehicles you own or are authorised to test. Captures may contain
identifiers specific to a vehicle, so do not publish raw logs.
