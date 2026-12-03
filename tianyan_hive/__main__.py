"""Detect a receiver ring and compute a docking target from local files."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2

from .detect_rx_rings import analyze, read_image, save_image
from .dock_geometry import docking_target


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def read_object(path):
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError(f'{path.name} must contain a JSON object')
    return value


def write_object(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def offline_demo(image, calibration, binding, output):
    matrix = read_object(calibration)['H_raw_to_plane_mm']
    binding_data = read_object(binding)
    detection, overlay = analyze(read_image(image), matrix)
    detection.update(source_image=image.name,
                     source_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                     calibration_file=calibration.name,
                     calibration_sha256=hashlib.sha256(calibration.read_bytes()).hexdigest())
    target = docking_target(binding_data, detection) if detection['accepted'] else None
    output.mkdir(parents=True, exist_ok=False)
    write_object(output / 'detection.json', detection)
    save_image(output / 'detection_rectified.png', overlay)
    if target is not None:
        write_object(output / 'docking_target.json', target)
    return detection, target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, default=EXAMPLES / 'synthetic_marker.png')
    parser.add_argument('--calibration', type=Path, default=EXAMPLES / 'calibration.json')
    parser.add_argument('--binding', type=Path, default=EXAMPLES / 'binding.json')
    parser.add_argument('--out', type=Path, default=Path('demo_out'), help='New output directory')
    args = parser.parse_args(argv)
    try:
        detection, target = offline_demo(args.image, args.calibration, args.binding, args.out)
    except (OSError, KeyError, TypeError, ValueError, OverflowError, cv2.error) as error:
        parser.error(str(error))
    print(json.dumps({'status': detection['status'],
                      'camera_target_plane_mm': target['camera_target_plane_mm'] if target else None},
                     ensure_ascii=False))
    return int(target is None)


if __name__ == '__main__':
    raise SystemExit(main())
