# robo-sim-mvp

A small, JSON-based component catalog and assembly validator for a 2WD robot.

## Structure

- `schemas/component.schema.json` defines the component catalog format.
- `catalog/` contains chassis, drivetrain, battery, motor-driver, and
	controller definitions.
- `assembly/sample_2wd.json` shows a connected two-wheel-drive robot with
	unverified battery/controller supply compatibility noted in the file.
- `validator/validate.py` validates catalog entries, assembly connections,
	verified electrical ratings, and mass properties.
- `validator/test_validate.py` tests the main validation outcomes.

## Validate

Python 3.10+ and the `jsonschema` package are required.

```powershell
python -m pip install jsonschema
python -m unittest discover -s validator -v
python validator/validate.py assembly/sample_2wd.json
```

The validator exits with status `0` for a valid assembly and status `1` when
validation errors are found. It prints calculated mass and center of mass; the
sample component masses and positions are explicitly marked unverified
estimates. Electrical checks run only when the relevant catalog values are
marked `verified`. Unknown ratings are represented as `null` with
`verification: "unverified"`, not guessed. Error codes include
`UNKNOWN_COMPONENT`, `MOUNT_MISMATCH`, `NO_POWER_SOURCE`,
`VOLTAGE_OUT_OF_RANGE`, `CURRENT_OVERLOAD`, `OUT_OF_BOUNDS`, and
`GEOMETRY_COLLISION`. Geometry DRC uses axis-aligned boxes centered at verified
`positionM` coordinates and verified `dimensions_m`; incomplete geometry is
reported as `GEOMETRY_UNVERIFIED` and skipped.
