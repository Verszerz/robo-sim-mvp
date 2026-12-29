"""Validate robot assembly JSON against the local component catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
CATALOG_DIR = ROOT / "catalog"
SCHEMA_PATH = ROOT / "schemas" / "component.schema.json"


def load_catalog(catalog_dir: Path = CATALOG_DIR, schema_path: Path = SCHEMA_PATH) -> dict[str, dict[str, Any]]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema_validator = Draft202012Validator(schema)
    catalog: dict[str, dict[str, Any]] = {}

    for path in sorted(catalog_dir.glob("*.json")):
        component = json.loads(path.read_text(encoding="utf-8"))
        schema_validator.validate(component)
        component_id = component["id"]
        if component_id in catalog:
            raise ValueError(f"Duplicate component id: {component_id}")
        catalog[component_id] = component

    return catalog


def validate_assembly(
    assembly: dict[str, Any], catalog: dict[str, dict[str, Any]]
) -> list[str]:
    errors: list[str] = []
    instances: dict[str, dict[str, Any]] = {}

    for entry in assembly.get("components", []):
        if not isinstance(entry, dict):
            errors.append("INVALID_ASSEMBLY: each component entry must be an object")
            continue

        instance_id = entry.get("instanceId")
        component_id = entry.get("componentId")
        if not isinstance(instance_id, str) or not instance_id:
            errors.append("INVALID_ASSEMBLY: each component needs a non-empty instanceId")
            continue
        if instance_id in instances:
            errors.append(f"INVALID_ASSEMBLY: duplicate instanceId '{instance_id}'")
            continue
        if not isinstance(component_id, str) or component_id not in catalog:
            errors.append(f"UNKNOWN_COMPONENT: '{component_id}' is not in the catalog")
            continue
        instances[instance_id] = catalog[component_id]

    for connection in assembly.get("connections", []):
        if not isinstance(connection, dict):
            errors.append("INVALID_ASSEMBLY: each connection must be an object")
            continue

        endpoints = [connection.get("from"), connection.get("to")]
        endpoint_components: list[dict[str, Any]] = []
        valid_endpoints = True
        for endpoint in endpoints:
            if not isinstance(endpoint, dict):
                errors.append("INVALID_ASSEMBLY: connection endpoints must be objects")
                valid_endpoints = False
                continue
            instance_id = endpoint.get("componentId")
            if instance_id not in instances:
                errors.append(f"UNKNOWN_COMPONENT: instance '{instance_id}' is not in the assembly")
                valid_endpoints = False
                continue
            endpoint_components.append(instances[instance_id])

        if not valid_endpoints or len(endpoint_components) != 2:
            continue

        port_types: list[str | None] = []
        for endpoint, component in zip(endpoints, endpoint_components):
            port_types.append(component.get("ports", {}).get(endpoint.get("port")))
        if None in port_types or port_types[0] != port_types[1]:
            errors.append(
                "MOUNT_MISMATCH: connected ports must exist and have the same interface type"
            )

    power_source = assembly.get("powerSource")
    voltage = power_source.get("voltageV") if isinstance(power_source, dict) else None
    if isinstance(voltage, bool) or not isinstance(voltage, (int, float)) or voltage <= 0:
        errors.append("NO_POWER_SOURCE: assembly needs a powerSource with positive voltageV")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path, help="Path to assembly JSON")
    args = parser.parse_args(argv)

    try:
        assembly = json.loads(args.assembly.read_text(encoding="utf-8"))
        catalog = load_catalog()
        errors = validate_assembly(assembly, catalog)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"INVALID_ASSEMBLY: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"INVALID_CATALOG: {exc}", file=sys.stderr)
        return 1

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    print(f"Valid assembly: {assembly.get('id', args.assembly.name)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
