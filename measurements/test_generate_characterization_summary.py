"""Regression tests for the DEF core-area cross-check."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "summary", Path(__file__).with_name("generate-characterization-summary.py")
)
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)


ROWS = "".join(
    f"ROW ROW_{i} unithd 2300 {(i + 1) * 2720} N DO 87 BY 1 STEP 460 0 ;\n"
    for i in range(14)
)
EXTRA_ROW = "ROW ROW_14 unithd 2300 40800 N DO 87 BY 1 STEP 460 0 ;"


def core_area(rows):
    with tempfile.TemporaryDirectory() as temp, patch.object(summary, "REPO_ROOT", Path(temp)):
        layout = Path(temp) / "layout"
        layout.mkdir()
        (layout / "logic_tile.par.json").write_text(
            json.dumps({"die_area_um2": 1965.15, "core_area_um2": 1523.96})
        )
        (layout / "logic_tile.def").write_text(
            "UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( 0 0 ) ( 44330 44330 ) ;\n" + rows
        )
        return summary.collect_area()["core"]


class PlacementRowTests(unittest.TestCase):
    def test_indentation_preserves_area(self):
        indented = "".join("  \t" + line for line in ROWS.splitlines(keepends=True))
        self.assertEqual(core_area(indented), 1523.96)

    def test_extra_indented_row_exposes_stale_area(self):
        with self.assertRaisesRegex(AssertionError, r"core_area_um2 is 1523\.96, expected 1632\.82"):
            core_area(ROWS + "  " + EXTRA_ROW)

    def test_unsupported_indented_row_fails_explicitly(self):
        for row in (EXTRA_ROW.replace("BY 1", "BY 2"), EXTRA_ROW.removesuffix(";")):
            with self.subTest(row=row):
                with self.assertRaisesRegex(AssertionError, "unsupported placement row: ROW ROW_14"):
                    core_area(ROWS + "\t" + row)

    def test_rows_can_share_lines_and_wrap(self):
        wrapped = ROWS.replace(" ;\n", " ; ").replace(" DO ", "\n  DO ")
        self.assertEqual(core_area(wrapped), 1523.96)

    def test_row_text_in_comments_and_strings_is_ignored(self):
        property_def = (
            f'PROPERTYDEFINITIONS\n DESIGN note STRING "unused; {EXTRA_ROW}" ;\n'
            "END PROPERTYDEFINITIONS\n"
        )
        comment = "# unused site; " + EXTRA_ROW + "\n"
        self.assertEqual(core_area(property_def + ROWS + comment), 1523.96)


if __name__ == "__main__":
    unittest.main()
