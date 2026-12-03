"""Compute an offline docking target in a common board coordinate plane."""

from argparse import ArgumentParser
from json import JSONDecodeError, dumps, loads
from math import hypot, isfinite
from pathlib import Path


def point(value, name):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} must be a two-element [x, y] array")
    if any(type(component) not in (float, int) or not isfinite(component) for component in value):
        raise ValueError(f"{name} must contain two finite numbers")
    return tuple(value)


def subtract(a, b):
    return a[0] - b[0], a[1] - b[1]


def docking_target(binding, detection):
    if detection.get("accepted") is not True:
        raise ValueError("Detection report has no accepted candidate")
    candidate = detection.get("best_candidate")
    if not isinstance(candidate, dict):
        raise ValueError("Detection report is missing its best candidate")

    camera_at_alignment = point(binding["camera_aligned_plane_mm"], "camera_aligned_plane_mm")
    receiver_at_reference = point(binding["receiver_reference_plane_mm"], "receiver_reference_plane_mm")
    receiver = point(candidate.get("center_plane_mm"), "center_plane_mm")
    effective_offset = subtract(receiver_at_reference, camera_at_alignment)
    camera_target = subtract(receiver, effective_offset)
    result = {
        "coordinate_system": "common calibrated board plane",
        "receiver_plane_mm": receiver,
        "effective_offset_plane_mm": effective_offset,
        "camera_target_plane_mm": camera_target,
    }
    if "camera_observed_plane_mm" in binding:
        observed = point(binding["camera_observed_plane_mm"], "camera_observed_plane_mm")
        remaining = subtract(camera_target, observed)
        result["target_minus_observed_plane_mm"] = remaining
        result["distance_to_target_plane_mm"] = hypot(*remaining)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--binding", type=Path, required=True, help="Camera and receiver reference points")
    parser.add_argument("--detection", type=Path, required=True, help="Offline RX circle detection report")
    args = parser.parse_args()

    try:
        binding = loads(args.binding.read_text(encoding="utf-8"))
        detection = loads(args.detection.read_text(encoding="utf-8"))
        if not isinstance(binding, dict) or not isinstance(detection, dict):
            raise ValueError("Binding and detection must be JSON objects")
        result = docking_target(binding, detection)
    except (OSError, JSONDecodeError, KeyError, ValueError, OverflowError) as error:
        parser.error(str(error))

    print(dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
