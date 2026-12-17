"""Synthetic fixtures only."""
import contextlib
import csv
from fractions import Fraction
import io
import tempfile
from pathlib import Path
import unittest

import frame_latency as fl


HEADER = "scene,phone_frame,pc_frame,camera_fps\n"


def parse(rows):
    return fl.read_samples(io.StringIO(HEADER + rows))


class FrameLatencyTests(unittest.TestCase):
    def test_groups_even_median_and_limits(self):
        data = parse("a,3,9,120\nb,0,0,60\na,10,34,240\n")
        self.assertEqual(fl.summary(data["a"]),
                         (2, 75, 100, 100, [Fraction(25, 6), Fraction(25, 3)], 2, 1))
        self.assertEqual(fl.summary(data["b"])[:4], (1, 0, 0, 0))

    def test_nearest_rank(self):
        data = parse("".join(f"x,0,{i},1000\n" for i in range(20, 0, -1)))
        self.assertEqual(fl.summary(data["x"])[:4], (20, Fraction(21, 2), 19, 20))
        self.assertEqual(fl.summary(parse("x,0,1,10\nx,0,3,10\nx,0,2,10")["x"])[1], 200)

    def test_decimal_comparison_before_rounding(self):
        row = fl.summary(parse("x,0,6,59.999999999\n")["x"])
        self.assertGreater(row[3], 100)
        self.assertEqual(row[-2:], (0, 0))

    def test_bad_rows(self):
        for row in ("", "\n", " ,1,2,30", "a,1,0,30", "a,-1,2,30", "a,1.5,2,30",
                    "a,1,2", "a,1,2,30,", "a,1,2,", "a,1,2,0", "a,1,2,-1",
                    "a,1,2,nan", "a,1,2,Inf", "a,1,2,1e3", "a\tb,1,2,30", '"bad'):
            with self.subTest(row=row), self.assertRaises((ValueError, csv.Error)):
                parse(row)

    def test_headers(self):
        for text in ("", "scene,pc_frame,phone_frame,camera_fps\nx,1,2,30"):
            with self.assertRaises(ValueError):
                fl.read_samples(io.StringIO(text))

    def test_cli_and_no_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            path.write_text('场景,手机变化帧,PC变化帧,相机fps\n"动作,一",1,7,60\n',
                            encoding="utf-8-sig")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(fl.main([str(path)]), 0)
            self.assertIn("模拟数据", out.getvalue())
            self.assertIn("动作,一\t1\t100.000000", out.getvalue())
            self.assertIn("人工标记实测", next(fl.report(parse("a,1,2,30"), True)))
            path.write_text(HEADER + "x,0,1,30\nx,0,1,0", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fl.main([str(path)]), 2)
            self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
