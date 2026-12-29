# robo-sim-mvp

A small, JSON-based component catalog and assembly validator for a 2WD robot.

## Structure

- `schemas/component.schema.json` defines the component catalog format.
- `catalog/` contains the chassis, motor, and wheel definitions.
- `assembly/sample_2wd.json` shows a connected two-wheel-drive robot.
- `validator/validate.py` validates catalog entries and assembly connections.
- `validator/test_validate.py` tests the main validation outcomes.

## Validate

Python 3.10+ and the `jsonschema` package are required.

```powershell
python -m pip install jsonschema
python -m unittest discover -s validator -v
python validator/validate.py assembly/sample_2wd.json
```

The validator exits with status `0` for a valid assembly and status `1` when
validation errors are found. Error codes are printed at the start of each
message: `UNKNOWN_COMPONENT`, `MOUNT_MISMATCH`, and `NO_POWER_SOURCE`.
