import copy
import json
import unittest
from pathlib import Path

from validate import load_catalog, validate_assembly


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


if __name__ == "__main__":
    unittest.main()
