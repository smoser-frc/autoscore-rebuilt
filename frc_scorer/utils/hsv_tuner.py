from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from frc_scorer.config import HSV_BLUE_BUMPER_DEFAULT, HSV_RED_BUMPER_DEFAULT, HSV_YELLOW_FUEL_DEFAULT
from frc_scorer.models import CropRect
from frc_scorer.utils.video import read_frame


def _make_initial_state() -> dict[str, dict[str, list[int] | tuple[int, int, int]]]:
    return {
        "fuel": {"lower": list(HSV_YELLOW_FUEL_DEFAULT["lower"]), "upper": list(HSV_YELLOW_FUEL_DEFAULT["upper"])},
        "red": {"lower": list(HSV_RED_BUMPER_DEFAULT[0]["lower"]), "upper": list(HSV_RED_BUMPER_DEFAULT[0]["upper"])},
        "blue": {"lower": list(HSV_BLUE_BUMPER_DEFAULT["lower"]), "upper": list(HSV_BLUE_BUMPER_DEFAULT["upper"])},
    }


def _parse_crop_rect(value: str | None) -> CropRect | None:
    if not value:
        return None
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise ValueError("Crop must be x,y,width,height")
    return CropRect(parts[0], parts[1], parts[2], parts[3])


def _sync_trackbars(window: str, config: dict[str, list[int] | tuple[int, int, int]]) -> None:
    combined = list(config["lower"]) + list(config["upper"])
    for idx, name in enumerate(("H_low", "S_low", "V_low", "H_high", "S_high", "V_high")):
        cv2.setTrackbarPos(name, window, int(combined[idx]))


def _render_info_panel(height: int, width: int, target: str, config: dict[str, list[int] | tuple[int, int, int]], crop_rect: CropRect | None) -> np.ndarray:
    panel = np.zeros((height, width, 3), dtype=np.uint8)
    lines = [
        f"Target: {target}",
        "Slider order in the control window:",
        "  1. H low",
        "  2. S low",
        "  3. V low",
        "  4. H high",
        "  5. S high",
        "  6. V high",
        f"H low/high: {config['lower'][0]} / {config['upper'][0]}",
        f"S low/high: {config['lower'][1]} / {config['upper'][1]}",
        f"V low/high: {config['lower'][2]} / {config['upper'][2]}",
        "Controls:",
        "  ENTER: next target",
        "  W: save",
        "  R: reset current target",
        "  Q: quit",
    ]
    if crop_rect is not None:
        lines.append(f"Crop: x={crop_rect.x} y={crop_rect.y} w={crop_rect.width} h={crop_rect.height}")
    for idx, line in enumerate(lines):
        cv2.putText(panel, line, (18, 34 + idx * 30), cv2.FONT_HERSHEY_SIMPLEX, 0.68, (255, 255, 255), 2, cv2.LINE_AA)
    return panel


def run_hsv_tuner(video: str, frame_index: int, output: str, crop_rect: CropRect | None = None) -> int:
    frame = read_frame(video, frame_index, crop_rect=crop_rect)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    state = _make_initial_state()
    targets = ["fuel", "red", "blue"]
    current = 0
    window = "HSV Tuner"
    cv2.namedWindow(window, cv2.WINDOW_NORMAL)

    def rebuild_trackbars() -> None:
        config = state[targets[current]]
        for idx, name in enumerate(("H_low", "S_low", "V_low", "H_high", "S_high", "V_high")):
            cv2.createTrackbar(name, window, int((config["lower"] + config["upper"])[idx]), 255 if "S" in name or "V" in name else 180, lambda value: None)

    rebuild_trackbars()
    while True:
        config = state[targets[current]]
        config["lower"] = [cv2.getTrackbarPos(name, window) for name in ("H_low", "S_low", "V_low")]
        config["upper"] = [cv2.getTrackbarPos(name, window) for name in ("H_high", "S_high", "V_high")]
        mask = cv2.inRange(hsv, np.array(config["lower"], dtype=np.uint8), np.array(config["upper"], dtype=np.uint8))
        preview = np.hstack([frame, cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR), _render_info_panel(frame.shape[0], frame.shape[1], targets[current], config, crop_rect)])
        cv2.imshow(window, preview)
        key = cv2.waitKey(20) & 0xFF
        if key == ord("q"):
            break
        if key == ord("w"):
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            payload = dict(state)
            if crop_rect is not None:
                payload["crop_rect"] = [crop_rect.x, crop_rect.y, crop_rect.width, crop_rect.height]
            Path(output).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        if key == ord("r"):
            state[targets[current]] = _make_initial_state()[targets[current]]
            _sync_trackbars(window, state[targets[current]])
        if key in (10, 13):
            current = (current + 1) % len(targets)
            _sync_trackbars(window, state[targets[current]])
    cv2.destroyAllWindows()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--frame", type=int, default=0)
    parser.add_argument("--output", default="events/default.hsv.json")
    parser.add_argument("--crop", help="Optional crop rectangle as x,y,width,height")
    args = parser.parse_args()
    return run_hsv_tuner(args.video, args.frame, args.output, crop_rect=_parse_crop_rect(args.crop))


if __name__ == "__main__":
    raise SystemExit(main())
