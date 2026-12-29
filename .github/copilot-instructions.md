# Repository instructions

- Keep component and assembly data in JSON; validate catalog entries against
  `schemas/component.schema.json`.
- Use stable component IDs in catalog files and `instanceId` values to identify
  individual parts in an assembly.
- Connect only ports with matching interface types. Preserve the validator's
  error codes: `UNKNOWN_COMPONENT`, `MOUNT_MISMATCH`, and `NO_POWER_SOURCE`.
- Keep validation runnable with Python's standard test runner and document any
  new runtime dependencies in `README.md` and the GitHub Actions workflow.
- Prefer small, focused changes and add tests for new validation behavior.
