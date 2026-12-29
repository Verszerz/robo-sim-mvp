import copy
import json
import unittest
from pathlib import Path

from validate import calculate_mass_properties, load_catalog, validate_assembly


ROOT = Path(__file__).resolve().parents[1]


class ValidateAssemblyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_catalog()
        cls.sample = json.loads(
            (ROOT / "assembly" / "sample_2wd.json").read_text(encoding="utf-8")
        )

    def test_valid_assembly(self) -> None:
        self.assertEqual(validate_assembly(self.sample, self.catalog), [])

    def test_unknown_component(self) -> None:
        assembly = copy.deepcopy(self.sample)
        assembly["components"][0]["componentId"] = "missing_component"

        errors = validate_assembly(assembly, self.catalog)

        self.assertTrue(any(error.startswith("UNKNOWN_COMPONENT:") for error in errors))

    def test_mount_mismatch(self) -> None:
        assembly = copy.deepcopy(self.sample)
        assembly["connections"][0]["to"]["port"] = "output_shaft"

        errors = validate_assembly(assembly, self.catalog)

        self.assertTrue(any(error.startswith("MOUNT_MISMATCH:") for error in errors))

    def test_no_power_source(self) -> None:
        assembly = copy.deepcopy(self.sample)
        del assembly["powerSource"]

        errors = validate_assembly(assembly, self.catalog)

        self.assertTrue(any(error.startswith("NO_POWER_SOURCE:") for error in errors))

    def test_voltage_out_of_range(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["battery_lipo_2s"]["electrical"]["voltageV"] = {
            "value": 8.4,
            "verification": "verified",
        }
        catalog["controller_esp32"]["electrical"]["voltageRangeV"] = {
            "minV": 3.0,
            "maxV": 3.6,
            "verification": "verified",
        }

        errors = validate_assembly(self.sample, catalog)

        self.assertTrue(any(error.startswith("VOLTAGE_OUT_OF_RANGE:") for error in errors))

    def test_current_overload(self) -> None:
        catalog = copy.deepcopy(self.catalog)
        catalog["battery_lipo_2s"]["electrical"]["maxCurrentA"] = {
            "value": 1.0,
            "verification": "verified",
        }
        for component_id, current in {
            "motor_tt_6v": 0.8,
            "driver_tb6612fng": 0.2,
            "controller_esp32": 0.1,
        }.items():
            catalog[component_id]["electrical"]["currentDrawA"] = {
                "value": current,
                "verification": "verified",
            }

        errors = validate_assembly(self.sample, catalog)

        self.assertTrue(any(error.startswith("CURRENT_OVERLOAD:") for error in errors))

    def test_mass_and_center_of_mass_are_reported_as_unverified(self) -> None:
        properties = calculate_mass_properties(self.sample, self.catalog)

        self.assertIsNotNone(properties)
        assert properties is not None
        self.assertAlmostEqual(properties["massKg"], 0.348)
        self.assertEqual(properties["verification"], "unverified")
        self.assertIn("x", properties["centerOfMassM"])

    def geometry_fixture(self) -> tuple[dict, dict]:
        assembly = copy.deepcopy(self.sample)
        catalog = copy.deepcopy(self.catalog)
        dimensions = {
            "chassis_2wd_acrylic": (0.4, 0.24, 0.12),
            "motor_tt_6v": (0.02, 0.02, 0.02),
            "wheel_65mm": (0.02, 0.02, 0.01),
            "battery_lipo_2s": (0.01, 0.01, 0.01),
            "driver_tb6612fng": (0.01, 0.01, 0.01),
            "controller_esp32": (0.01, 0.01, 0.01),
        }
        for component_id, values in dimensions.items():
            catalog[component_id]["dimensions_m"] = {
                axis: {"value": value, "verification": "verified"}
                for axis, value in zip(("x", "y", "z"), values)
            }
        for entry in assembly["components"]:
            entry["positionVerification"] = "verified"
        return assembly, catalog

    def test_out_of_bounds(self) -> None:
        assembly, catalog = self.geometry_fixture()
        catalog["chassis_2wd_acrylic"]["dimensions_m"]["y"]["value"] = 0.14
        warnings: list[str] = []

        errors = validate_assembly(assembly, catalog, warnings)

        self.assertTrue(any(error.startswith("OUT_OF_BOUNDS:") for error in errors))
        self.assertEqual(warnings, [])

    def test_geometry_collision(self) -> None:
        assembly, catalog = self.geometry_fixture()
        battery_position = next(
            item["positionM"]
            for item in assembly["components"]
            if item["instanceId"] == "battery"
        )
        next(
            item for item in assembly["components"] if item["instanceId"] == "controller"
        )["positionM"] = copy.deepcopy(battery_position)
        warnings: list[str] = []

        errors = validate_assembly(assembly, catalog, warnings)

        self.assertTrue(any(error.startswith("GEOMETRY_COLLISION:") for error in errors))
        self.assertEqual(warnings, [])

    def test_valid_geometry_has_no_drc_errors(self) -> None:
        assembly, catalog = self.geometry_fixture()
        warnings: list[str] = []

        errors = validate_assembly(assembly, catalog, warnings)

        self.assertFalse(any(error.startswith(("OUT_OF_BOUNDS:", "GEOMETRY_COLLISION:")) for error in errors))
        self.assertEqual(warnings, [])

    def test_incomplete_geometry_is_reported_as_unverified(self) -> None:
        warnings: list[str] = []

        errors = validate_assembly(self.sample, self.catalog, warnings)

        self.assertFalse(any(error.startswith(("OUT_OF_BOUNDS:", "GEOMETRY_COLLISION:")) for error in errors))
        self.assertTrue(any(warning.startswith("GEOMETRY_UNVERIFIED:") for warning in warnings))


if __name__ == "__main__":
    unittest.main()
