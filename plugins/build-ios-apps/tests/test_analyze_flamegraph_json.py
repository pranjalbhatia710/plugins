import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ANALYZER = (
    Path(__file__).resolve().parents[1]
    / "skills/ios-ettrace-performance/scripts/analyze_flamegraph_json.py"
)


def frame(name, duration, *children):
    terminal = {"name": "", "duration": 0, "children": []}
    nodes = list(children)
    if sum(c["duration"] for c in nodes) < duration:
        nodes.append(terminal)
    return {"name": name, "duration": duration, "children": nodes}


def summarize(*frames):
    root = frame("<root>", sum(f["duration"] for f in frames), *frames)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "output_main.json"
        path.write_text(json.dumps({"nodes": root}), encoding="utf-8")
        report = subprocess.check_output([sys.executable, str(ANALYZER), str(path)], text=True)
    _, frames = report.split("Top active self frames")
    self_rows, inclusive_rows = frames.split("Top inclusive frames")

    def percentages(rows):
        return {name: pct for _, pct, name in (row.split() for row in rows.strip().splitlines())}

    return percentages(self_rows), percentages(inclusive_rows)


class InclusiveFramesTest(unittest.TestCase):
    def test_recursive_frame_is_counted_once_per_sample(self):
        summary, inclusive = summarize(frame("walk", 8, frame("walk", 6)), frame("draw", 2))
        self.assertEqual(summary["walk"], "80.00%active")
        self.assertEqual(inclusive["walk"], "80.00%active")
        self.assertEqual(inclusive["draw"], "20.00%active")

    def test_mutual_recursion_still_propagates_active_time(self):
        inner = frame("walk", 4, frame("poll", 1), frame("<unattributed>", 1))
        summary, inclusive = summarize(
            frame("walk", 8, frame("visit", 6, inner)), frame("visit", 2), frame("walk", 2)
        )
        self.assertEqual(summary, {"walk": "60.00%active", "visit": "40.00%active"})
        self.assertEqual(inclusive["walk"], "80.00%active")
        self.assertEqual(inclusive["visit"], "60.00%active")

    def test_separate_calls_to_same_frame_still_add_up(self):
        _, inclusive = summarize(frame("walk", 2), frame("draw", 3), frame("walk", 5))
        self.assertEqual(inclusive["walk"], "70.00%active")


if __name__ == "__main__":
    unittest.main()
