# Publish checklist
Generated 2026-08-23 from a full-drive audit.

## Verdict

**public**

Strongest of the small projects and it was badly undersold in the first pass. This is CAN bus signal reverse engineering: baseline versus action capture, per-arbitration-ID diffing, and statistical scoring of candidate signals against expected behaviours. That is directly relevant to automotive, robotics and defense work. Give it a real README and it belongs a tier higher.

## Do these before pushing

- [ ] Do not commit CAN captures from a vehicle you do not own.
- [ ] If any test fixture came off a real car, confirm it carries no VIN or telematics identifiers.

## Always, before the first push

- [ ] `git status` and read every path it lists. Do not `git add .` blind.
- [ ] `git log -p | grep -iE "api[_-]?key|secret|password|BEGIN .*PRIVATE KEY"` if history already exists.
- [ ] Confirm `.env.example` has placeholder values only.
- [ ] Confirm the README says what the project does in its first two lines.
