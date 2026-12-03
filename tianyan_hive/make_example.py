"""Build a synthetic oblique RX marker image and its known calibration."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from .detect_rx_rings import SPEC_PATH, save_image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('synthetic_out'), help='New output directory')
    directory = parser.parse_args().out
    directory.mkdir(parents=True, exist_ok=False)
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    ppm = 7
    width = 448
    center = (224, 224)

    plane = np.full((width, width, 3), 255, dtype=np.uint8)
    for radius_mm in spec["ring_centerline_radii_mm"]:
        cv2.circle(
            plane,
            center,
            round(radius_mm * ppm),
            (0, 0, 0),
            thickness=round(spec["line_width_mm"] * ppm),
            lineType=cv2.LINE_AA,
        )

    corners = np.float32([[0, 0], [447, 0], [447, 447], [0, 447]])
    projected = np.float32([[24, 8], [428, 24], [440, 430], [12, 445]])
    plane_pixels_to_raw = cv2.getPerspectiveTransform(corners, projected)
    raw = cv2.warpPerspective(
        plane,
        plane_pixels_to_raw,
        (width, width),
        borderValue=(210, 210, 210),
    )
    plane_pixels_to_mm = np.diag([1 / ppm, 1 / ppm, 1.0])
    raw_to_plane_mm = plane_pixels_to_mm @ np.linalg.inv(plane_pixels_to_raw)

    save_image(directory / "synthetic_marker.png", raw)
    data = {
        "sample": "synthetic oblique projection; no hardware calibration",
        "H_raw_to_plane_mm": raw_to_plane_mm.tolist(),
        "expected_center_plane_mm": [coordinate / ppm for coordinate in center],
    }
    (directory / "calibration.json").write_text(
        json.dumps(data, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
