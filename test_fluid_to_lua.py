import csv
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from hashmap_generator import main, read_fluids, write_lua


class FluidConversionTests(unittest.TestCase):
    def test_read_fluids_groups_distinct_localized_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "fluid.csv"
            with input_path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["Name", "Localized Name"],
                )
                writer.writeheader()
                writer.writerows(
                    [
                        {"Name": "water", "Localized Name": "Water"},
                        {"Name": "oil", "Localized Name": "Oil"},
                        {"Name": "water", "Localized Name": "Water"},
                        {"Name": "water", "Localized Name": "Liquid Water"},
                    ]
                )

            names_by_key, row_count = read_fluids(input_path)

        self.assertEqual(row_count, 4)
        self.assertEqual(
            names_by_key,
            {"water": ["Water", "Liquid Water"], "oil": ["Oil"]},
        )

    def test_fluid_hashmap_uses_name_as_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "fluid.lua"
            write_lua(
                {"water": ["Water"], "oil": ["Oil", "Cooking Oil"]},
                {"oil": "Cooking Oil"},
                output_path,
            )

            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                'return {\n  ["water"] = "Water",\n'
                '  ["oil"] = "Cooking Oil",\n}\n',
            )

    def test_generator_writes_both_maps_in_existing_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            item_input = Path(directory) / "items.csv"
            item_output = Path(directory) / "itempanel.lua"
            with item_input.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["Item ID", "Item meta", "Display Name"],
                )
                writer.writeheader()
                writer.writerow(
                    {"Item ID": "1", "Item meta": "0", "Display Name": "Stone"}
                )

            fluid_input = Path(directory) / "fluids.csv"
            fluid_output = Path(directory) / "fluid.lua"
            with fluid_input.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["Name", "Localized Name"],
                )
                writer.writeheader()
                writer.writerows(
                    [
                        {"Name": "water", "Localized Name": "Water"},
                        {"Name": "oil", "Localized Name": "Oil"},
                    ]
                )

            arguments = [
                "hashmap_generator.py",
                "--itempanel-input",
                str(item_input),
                "--itempanel-output",
                str(item_output),
                "--fluid-input",
                str(fluid_input),
                "--fluid-output",
                str(fluid_output),
            ]
            with patch.object(sys, "argv", arguments):
                main()

            self.assertEqual(
                item_output.read_text(encoding="utf-8"),
                'return {\n  ["1:0"] = "Stone",\n}\n',
            )
            self.assertEqual(
                fluid_output.read_text(encoding="utf-8"),
                'return {\n  ["water"] = "Water",\n  ["oil"] = "Oil",\n}\n',
            )

    def test_missing_item_dump_is_reported_and_fluid_dump_still_runs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            missing_item_input = Path(directory) / "missing-items.csv"
            item_output = Path(directory) / "itempanel.lua"
            fluid_input = Path(directory) / "fluids.csv"
            fluid_output = Path(directory) / "fluid.lua"
            with fluid_input.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["Name", "Localized Name"],
                )
                writer.writeheader()
                writer.writerow({"Name": "water", "Localized Name": "Water"})

            arguments = [
                "hashmap_generator.py",
                "--itempanel-input",
                str(missing_item_input),
                "--itempanel-output",
                str(item_output),
                "--fluid-input",
                str(fluid_input),
                "--fluid-output",
                str(fluid_output),
            ]
            output = StringIO()
            with patch.object(sys, "argv", arguments), redirect_stdout(output):
                main()

            self.assertIn("No item dump found", output.getvalue())
            self.assertTrue(fluid_output.exists())
            self.assertFalse(item_output.exists())
            self.assertEqual(
                fluid_output.read_text(encoding="utf-8"),
                'return {\n  ["water"] = "Water",\n}\n',
            )


if __name__ == "__main__":
    unittest.main()
