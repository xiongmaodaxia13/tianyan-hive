import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from tianyan_hive.detect_rx_rings import read_image, save_image


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'


class OfflineDemoTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.output = self.scratch / '演示结果'

    def run_demo(self, *options):
        return subprocess.run([sys.executable, '-B', '-m', 'tianyan_hive', '--out',
                               str(self.output), *map(str, options)], cwd=ROOT,
                              capture_output=True, text=True, encoding='utf-8', timeout=60)

    def read_report(self, name):
        return json.loads((self.output / name).read_text(encoding='utf-8'))

    def test_default_demo_detects_ring_and_computes_target(self):
        process = self.run_demo()
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)['status'], 'accepted_provisional')
        detection = self.read_report('detection.json')
        self.assertTrue(detection['accepted'])
        for value in detection['best_candidate']['center_plane_mm']:
            self.assertAlmostEqual(value, 32, delta=.5)
        self.assertEqual(detection['source_image'], 'synthetic_marker.png')
        self.assertEqual(detection['source_sha256'], hashlib.sha256(
            (EXAMPLES / 'synthetic_marker.png').read_bytes()).hexdigest())
        target = self.read_report('docking_target.json')
        self.assertEqual(target['effective_offset_plane_mm'], [4, -3])
        for actual, expected in zip(target['camera_target_plane_mm'], (28, 35)):
            self.assertAlmostEqual(actual, expected, delta=.5)
        self.assertGreater(read_image(self.output / 'detection_rectified.png').size, 0)

    def test_missing_ring_produces_report_without_target(self):
        image = self.scratch / '无圆环.png'
        save_image(image, np.full((448, 448, 3), 127, dtype=np.uint8))
        process = self.run_demo('--image', image)
        self.assertEqual(process.returncode, 1, process.stderr)
        self.assertIsNone(json.loads(process.stdout)['camera_target_plane_mm'])
        self.assertFalse(self.read_report('detection.json')['accepted'])
        self.assertFalse((self.output / 'docking_target.json').exists())

    def test_invalid_homography_rejected_before_output(self):
        calibration = self.scratch / 'invalid.json'
        calibration.write_text('{"H_raw_to_plane_mm": [[0,0,0],[0,0,0],[0,0,0]]}', encoding='utf-8')
        process = self.run_demo('--calibration', calibration)
        self.assertEqual(process.returncode, 2)
        self.assertIn('Invalid homography', process.stderr)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
