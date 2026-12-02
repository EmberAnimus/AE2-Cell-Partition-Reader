import csv
from pathlib import Path
import tempfile
import unittest

from hashmap_generator import (
    conflict_prefill,
    read_items,
    read_lua_hashmap,
    write_lua,
)


class ItempanelConversionTests(unittest.TestCase):
    def test_read_items_keeps_distinct_names_in_csv_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "items.csv"
            with input_path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["Item ID", "Item meta", "Display Name"],
                )
                writer.writeheader()
                writer.writerows(
                    [
                        {"Item ID": "1", "Item meta": "0", "Display Name": "Stone"},
                        {"Item ID": "1", "Item meta": "0", "Display Name": "Stone"},
                        {"Item ID": "1", "Item meta": "0", "Display Name": "Rock"},
                    ]
                )

            names_by_key, row_count = read_items(input_path)

        self.assertEqual(row_count, 3)
        self.assertEqual(names_by_key, {"1:0": ["Stone", "Rock"]})

    def test_read_items_rejects_missing_columns(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "items.csv"
            input_path.write_text("Item ID,Item meta\n1,0\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Display Name"):
                read_items(input_path)

    def test_read_items_rejects_short_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "items.csv"
            input_path.write_text(
                "Item ID,Item meta,Display Name\n1,0\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "row 2"):
                read_items(input_path)

    def test_write_lua_uses_scalar_names_and_resolved_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "hashmaps" / "items.lua"
            write_lua(
                {"1:0": ["Stone"], "2:0": ["Old", "New"]},
                {"2:0": "Chosen"},
                output_path,
            )

            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                'return {\n  ["1:0"] = "Stone",\n'
                '  ["2:0"] = "Chosen",\n}\n',
            )

    def test_write_lua_escapes_display_name_strings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "items.lua"
            write_lua({"1:0": ['A "quoted"\\name']}, {}, output_path)

            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                'return {\n  ["1:0"] = "A \\"quoted\\"\\\\name",\n}\n',
            )

    def test_write_lua_does_not_truncate_output_for_unresolved_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "items.lua"
            output_path.write_text("existing output\n", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "2:0"):
                write_lua(
                    {"1:0": ["Stone"], "2:0": ["Old", "New"]},
                    {},
                    output_path,
                )

            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                "existing output\n",
            )

    def test_hashmap_round_trip_decodes_lua_escapes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "items.lua"
            original = 'A "quoted"\\name\ncontrol:\x01'
            write_lua({"1:0": [original]}, {}, output_path)

            self.assertEqual(read_lua_hashmap(output_path), {"1:0": original})

    def test_missing_hashmap_leaves_conflict_prefill_blank(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                read_lua_hashmap(Path(directory) / "missing.lua"),
                {},
            )

        self.assertEqual(
            conflict_prefill({"1:0": ["Stone", "Rock"]}, {}),
            {"1:0": ("", "")},
        )

    def test_conflict_prefill_uses_saved_candidate_or_custom_value(self) -> None:
        self.assertEqual(
            conflict_prefill(
                {"1:0": ["Stone", "Rock"], "2:0": ["Grass", "Dirt"]},
                {"1:0": "Rock", "2:0": "Custom Grass"},
            ),
            {"1:0": ("Rock", ""), "2:0": ("", "Custom Grass")},
        )


if __name__ == "__main__":
    unittest.main()
