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


def _verified_value(specification: Any) -> float | None:
    if not isinstance(specification, dict) or specification.get("verification") != "verified":
        return None
    value = specification.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def calculate_mass_properties(
    assembly: dict[str, Any], catalog: dict[str, dict[str, Any]]
) -> dict[str, Any] | None:
    total_mass = 0.0
    weighted_position = {axis: 0.0 for axis in ("x", "y", "z")}
    verified = True

    for entry in assembly.get("components", []):
        if not isinstance(entry, dict):
            return None
        component = catalog.get(entry.get("componentId"))
        position = entry.get("positionM")
        if component is None or not isinstance(position, dict):
            return None
        mass = component.get("massKg")
        if isinstance(mass, bool) or not isinstance(mass, (int, float)) or mass <= 0:
            return None
        if any(
            isinstance(position.get(axis), bool)
            or not isinstance(position.get(axis), (int, float))
            for axis in ("x", "y", "z")
        ):
            return None

        mass = float(mass)
        total_mass += mass
        for axis in weighted_position:
            weighted_position[axis] += mass * float(position[axis])
        verified = verified and component.get("massVerification") == "verified"
        verified = verified and entry.get("positionVerification") == "verified"

    if total_mass <= 0:
        return None

    return {
        "massKg": total_mass,
        "centerOfMassM": {
            axis: coordinate / total_mass
            for axis, coordinate in weighted_position.items()
        },
        "verification": "verified" if verified else "unverified",
    }


def _verified_geometry(
    entry: dict[str, Any], component: dict[str, Any]
) -> tuple[dict[str, float], dict[str, float]] | None:
    position = entry.get("positionM")
    dimensions = component.get("dimensions_m")
    if (
        entry.get("positionVerification") != "verified"
        or not isinstance(position, dict)
        or not isinstance(dimensions, dict)
    ):
        return None

    center: dict[str, float] = {}
    size: dict[str, float] = {}
    for axis in ("x", "y", "z"):
        coordinate = position.get(axis)
        dimension = dimensions.get(axis)
        if (
            isinstance(coordinate, bool)
            or not isinstance(coordinate, (int, float))
            or not isinstance(dimension, dict)
            or dimension.get("verification") != "verified"
        ):
            return None
        value = dimension.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            return None
        center[axis] = float(coordinate)
        size[axis] = float(value)
    return center, size


def validate_geometry(
    assembly: dict[str, Any], catalog: dict[str, dict[str, Any]]
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    geometries: dict[str, tuple[dict[str, float], dict[str, float]]] = {}
    categories: dict[str, str] = {}

    for entry in assembly.get("components", []):
        if not isinstance(entry, dict):
            continue
        instance_id = entry.get("instanceId")
        component = catalog.get(entry.get("componentId"))
        if not isinstance(instance_id, str) or component is None:
            continue
        categories[instance_id] = component.get("category", "")
        geometry = _verified_geometry(entry, component)
        if geometry is None:
            warnings.append(
                f"GEOMETRY_UNVERIFIED: '{instance_id}' skipped; verified positionM "
                "and all dimensions_m are required"
            )
        else:
            geometries[instance_id] = geometry

    chassis_ids = [
        instance_id
        for instance_id, category in categories.items()
        if category == "chassis"
    ]
    chassis_id = chassis_ids[0] if chassis_ids else None
    if chassis_id is None:
        warnings.append("GEOMETRY_UNVERIFIED: chassis bounds unavailable")
    elif chassis_id not in geometries:
        warnings.append(
            f"GEOMETRY_UNVERIFIED: bounds checks skipped; chassis '{chassis_id}' "
            "has incomplete or unverified geometry"
        )
    else:
        chassis_center, chassis_size = geometries[chassis_id]
        for instance_id, (center, size) in geometries.items():
            if categories.get(instance_id) == "chassis":
                continue
            outside = any(
                center[axis] - size[axis] / 2
                < chassis_center[axis] - chassis_size[axis] / 2 - 1e-9
                or center[axis] + size[axis] / 2
                > chassis_center[axis] + chassis_size[axis] / 2 + 1e-9
                for axis in ("x", "y", "z")
            )
            if outside:
                errors.append(
                    f"OUT_OF_BOUNDS: '{instance_id}' extends beyond chassis '{chassis_id}'"
                )

    collision_candidates = [
        (instance_id, geometry)
        for instance_id, geometry in geometries.items()
        if categories.get(instance_id) != "chassis"
    ]
    for index, (first_id, (first_center, first_size)) in enumerate(collision_candidates):
        for second_id, (second_center, second_size) in collision_candidates[index + 1 :]:
            overlaps = all(
                first_center[axis] - first_size[axis] / 2
                < second_center[axis] + second_size[axis] / 2 - 1e-9
                and second_center[axis] - second_size[axis] / 2
                < first_center[axis] + first_size[axis] / 2 - 1e-9
                for axis in ("x", "y", "z")
            )
            if overlaps:
                errors.append(
                    f"GEOMETRY_COLLISION: '{first_id}' overlaps '{second_id}'"
                )

    return errors, warnings


def validate_assembly(
    assembly: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    warnings: list[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    geometry_errors, geometry_warnings = validate_geometry(assembly, catalog)
    errors.extend(geometry_errors)
    if warnings is not None:
        warnings.extend(geometry_warnings)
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
    source_id = power_source.get("instanceId") if isinstance(power_source, dict) else None
    source_component = instances.get(source_id)
    if source_component is None or source_component.get("category") != "battery":
        errors.append("NO_POWER_SOURCE: assembly needs a catalog battery as powerSource")
        return errors

    source_electrical = source_component.get("electrical", {})
    source_voltage = _verified_value(source_electrical.get("voltageV"))
    if source_voltage is not None:
        for instance_id, component in instances.items():
            voltage_range = component.get("electrical", {}).get("voltageRangeV")
            if (
                not isinstance(voltage_range, dict)
                or voltage_range.get("verification") != "verified"
            ):
                continue
            minimum = voltage_range.get("minV")
            maximum = voltage_range.get("maxV")
            if (
                isinstance(minimum, bool)
                or isinstance(maximum, bool)
                or not isinstance(minimum, (int, float))
                or not isinstance(maximum, (int, float))
            ):
                continue
            if source_voltage < minimum or source_voltage > maximum:
                errors.append(
                    f"VOLTAGE_OUT_OF_RANGE: source {source_voltage:g} V is outside "
                    f"'{instance_id}' range [{minimum:g}, {maximum:g}] V"
                )

    maximum_current = _verified_value(source_electrical.get("maxCurrentA"))
    load_components = [
        (instance_id, component)
        for instance_id, component in instances.items()
        if instance_id != source_id
        and component.get("category") in {"motor", "motor_driver", "controller"}
    ]
    load_currents = [
        _verified_value(component.get("electrical", {}).get("currentDrawA"))
        for _, component in load_components
    ]
    if (
        maximum_current is not None
        and load_currents
        and all(current is not None for current in load_currents)
    ):
        total_current = sum(current for current in load_currents if current is not None)
        if total_current > maximum_current:
            errors.append(
                f"CURRENT_OVERLOAD: load {total_current:g} A exceeds "
                f"source rating {maximum_current:g} A"
            )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path, help="Path to assembly JSON")
    args = parser.parse_args(argv)

    try:
        assembly = json.loads(args.assembly.read_text(encoding="utf-8"))
        catalog = load_catalog()
        warnings: list[str] = []
        errors = validate_assembly(assembly, catalog, warnings)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"INVALID_ASSEMBLY: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"INVALID_CATALOG: {exc}", file=sys.stderr)
        return 1

    for warning in warnings:
        print(warning, file=sys.stderr)

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    mass_properties = calculate_mass_properties(assembly, catalog)
    if mass_properties is None:
        print("Total mass: unavailable kg (missing component mass or position)")
        print("Center of mass: unavailable m (missing component mass or position)")
    else:
        confidence = (
            "verified"
            if mass_properties["verification"] == "verified"
            else "unverified estimate"
        )
        center = mass_properties["centerOfMassM"]
        print(f"Total mass: {mass_properties['massKg']:.3f} kg ({confidence})")
        print(
            "Center of mass: "
            f"x={center['x']:.4f}, y={center['y']:.4f}, z={center['z']:.4f} m "
            f"({confidence})"
        )
    print(f"Valid assembly: {assembly.get('id', args.assembly.name)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
