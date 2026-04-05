from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import cv2
import numpy as np

from frc_scorer.config import HSV_BLUE_BUMPER_DEFAULT, HSV_RED_BUMPER_DEFAULT, OCR_LOCK_THRESHOLD, ROBOT_MIN_CONTOUR_AREA
from frc_scorer.config import (
    ROBOT_FRAGMENT_MERGE_DISTANCE_PX,
    ROBOT_MAX_DETECTIONS_PER_ALLIANCE,
    ROBOT_MERGE_GAP_PX,
    ROBOT_MASK_CLOSE_KERNEL,
    ROBOT_MASK_CONNECT_KERNEL_H,
    ROBOT_MASK_CONNECT_KERNEL_W,
    ROBOT_MASK_OPEN_KERNEL,
    ROBOT_MAX_CONTOUR_AREA,
    ROBOT_MIN_BBOX_HEIGHT,
    ROBOT_MIN_BBOX_WIDTH,
    ROBOT_MOTION_DILATE_KERNEL,
    ROBOT_MOTION_THRESHOLD,
)
from frc_scorer.models import RobotDetection

try:
    import easyocr
except Exception:  # pragma: no cover
    easyocr = None


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = curr
    return prev[-1]


def _bbox_union(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x0 = min(ax, bx)
    y0 = min(ay, by)
    x1 = max(ax + aw, bx + bw)
    y1 = max(ay + ah, by + bh)
    return x0, y0, x1 - x0, y1 - y0


def _bbox_should_merge(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ax1, ay1 = ax + aw, ay + ah
    bx1, by1 = bx + bw, by + bh
    horizontal_gap = max(0, max(ax, bx) - min(ax1, bx1))
    vertical_gap = max(0, max(ay, by) - min(ay1, by1))
    return horizontal_gap <= ROBOT_MERGE_GAP_PX and vertical_gap <= ROBOT_MERGE_GAP_PX


def _centroid_distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


class RobotDetector:
    def __init__(
        self,
        red_teams: list[int],
        blue_teams: list[int],
        red_ranges: list[dict[str, tuple[int, int, int]]] | None = None,
        blue_range: dict[str, tuple[int, int, int]] | None = None,
        roi_mask: np.ndarray | None = None,
    ) -> None:
        self.red_teams = [str(team) for team in red_teams]
        self.blue_teams = [str(team) for team in blue_teams]
        self.red_ranges = red_ranges or HSV_RED_BUMPER_DEFAULT
        self.blue_range = blue_range or HSV_BLUE_BUMPER_DEFAULT
        self.roi_mask = roi_mask
        self.reader = easyocr.Reader(["en"], gpu=False) if easyocr else None
        self._ocr_votes: dict[int, Counter[str]] = defaultdict(Counter)
        self.last_masks: dict[str, np.ndarray] = {}
        self.last_stats: dict[str, Any] = {}
        self.last_motion_mask: np.ndarray | None = None
        self._prev_gray: np.ndarray | None = None

    def detect(self, frame: np.ndarray, enable_ocr: bool = True) -> list[RobotDetection]:
        motion_mask = self._motion_mask(frame)
        self.last_motion_mask = motion_mask
        detections: list[RobotDetection] = []
        red = self._select_best_detections(self._merge_detections(self._detect_color(frame, "red", motion_mask=motion_mask, enable_ocr=enable_ocr)))
        blue = self._select_best_detections(self._merge_detections(self._detect_color(frame, "blue", motion_mask=motion_mask, enable_ocr=enable_ocr)))
        detections.extend(red)
        detections.extend(blue)
        self.last_stats = {
            "robot_red_detections": len(red),
            "robot_blue_detections": len(blue),
            "robot_total_detections": len(detections),
            "robot_ocr_enabled": enable_ocr,
            "robot_motion_pixels": int(np.count_nonzero(motion_mask)),
        }
        return detections

    def lock_team_number(self, track_id: int, alliance: str, raw_text: str | None) -> tuple[int | None, float]:
        if not raw_text:
            return None, 0.0
        candidates = self.red_teams if alliance == "red" else self.blue_teams
        if not candidates:
            return None, 0.0
        best = min(candidates, key=lambda candidate: _edit_distance(raw_text, candidate))
        confidence = 1.0 - (_edit_distance(raw_text, best) / max(len(best), 1))
        self._ocr_votes[track_id][best] += 1
        team, votes = self._ocr_votes[track_id].most_common(1)[0]
        if votes >= OCR_LOCK_THRESHOLD:
            return int(team), max(0.0, confidence)
        return None, max(0.0, confidence)

    def _detect_color(self, frame: np.ndarray, alliance: str, motion_mask: np.ndarray, enable_ocr: bool) -> list[RobotDetection]:
        mask = self._color_mask(frame, alliance, motion_mask)
        self.last_masks[alliance] = mask
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        results: list[RobotDetection] = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < ROBOT_MIN_CONTOUR_AREA or area > ROBOT_MAX_CONTOUR_AREA:
                continue
            x, y, w, h = cv2.boundingRect(contour)
            if h <= 0:
                continue
            if w < ROBOT_MIN_BBOX_WIDTH or h < ROBOT_MIN_BBOX_HEIGHT:
                continue
            aspect = w / h
            if aspect < 0.35 or aspect > 10.0:
                continue
            extent = area / max(1, w * h)
            if extent < 0.08:
                continue
            centroid = (x + w // 2, y + h // 2)
            crop = frame[y:y + h, x:x + w]
            raw_text, confidence = self._ocr_crop(crop) if enable_ocr else (None, 0.0)
            results.append(RobotDetection(bbox=(x, y, w, h), centroid=centroid, alliance=alliance, ocr_text=raw_text, ocr_confidence=confidence))
        return results

    def _merge_detections(self, detections: list[RobotDetection]) -> list[RobotDetection]:
        merged: list[RobotDetection] = []
        pending = list(detections)
        while pending:
            current = pending.pop(0)
            combined_bbox = current.bbox
            combined_confidence = current.ocr_confidence
            texts = [current.ocr_text] if current.ocr_text else []
            changed = True
            while changed:
                changed = False
                for idx, other in enumerate(list(pending)):
                    if other.alliance != current.alliance:
                        continue
                    combined_centroid = (combined_bbox[0] + combined_bbox[2] // 2, combined_bbox[1] + combined_bbox[3] // 2)
                    if not _bbox_should_merge(combined_bbox, other.bbox) and _centroid_distance(combined_centroid, other.centroid) > ROBOT_FRAGMENT_MERGE_DISTANCE_PX:
                        continue
                    combined_bbox = _bbox_union(combined_bbox, other.bbox)
                    combined_confidence = max(combined_confidence, other.ocr_confidence)
                    if other.ocr_text:
                        texts.append(other.ocr_text)
                    pending.pop(idx)
                    changed = True
                    break
            x, y, w, h = combined_bbox
            merged.append(
                RobotDetection(
                    bbox=combined_bbox,
                    centroid=(x + w // 2, y + h // 2),
                    alliance=current.alliance,
                    ocr_text=max(texts, key=len) if texts else None,
                    ocr_confidence=combined_confidence,
                )
            )
        return merged

    def _select_best_detections(self, detections: list[RobotDetection]) -> list[RobotDetection]:
        def score(detection: RobotDetection) -> float:
            _, _, w, h = detection.bbox
            area_score = float(w * h)
            aspect = w / max(1, h)
            bumper_like_bonus = 5000.0 if 1.0 <= aspect <= 5.5 else 0.0
            ocr_bonus = 2000.0 * detection.ocr_confidence
            return area_score + bumper_like_bonus + ocr_bonus

        ranked = sorted(detections, key=score, reverse=True)
        return ranked[:ROBOT_MAX_DETECTIONS_PER_ALLIANCE]

    def _color_mask(self, frame: np.ndarray, alliance: str, motion_mask: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        if alliance == "red":
            mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
            for threshold in self.red_ranges:
                mask |= cv2.inRange(hsv, np.array(threshold["lower"], dtype=np.uint8), np.array(threshold["upper"], dtype=np.uint8))
        else:
            mask = cv2.inRange(hsv, np.array(self.blue_range["lower"], dtype=np.uint8), np.array(self.blue_range["upper"], dtype=np.uint8))
        if self.roi_mask is not None:
            mask = cv2.bitwise_and(mask, self.roi_mask)
        mask = cv2.bitwise_and(mask, motion_mask)
        open_kernel = np.ones((ROBOT_MASK_OPEN_KERNEL, ROBOT_MASK_OPEN_KERNEL), dtype=np.uint8)
        close_kernel = np.ones((ROBOT_MASK_CLOSE_KERNEL, ROBOT_MASK_CLOSE_KERNEL), dtype=np.uint8)
        connect_kernel = np.ones((ROBOT_MASK_CONNECT_KERNEL_H, ROBOT_MASK_CONNECT_KERNEL_W), dtype=np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, open_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, close_kernel)
        mask = cv2.dilate(mask, connect_kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, connect_kernel)
        return mask

    def _motion_mask(self, frame: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if self._prev_gray is None:
            self._prev_gray = gray
            motion = np.full(gray.shape, 255, dtype=np.uint8)
        else:
            diff = cv2.absdiff(gray, self._prev_gray)
            _, motion = cv2.threshold(diff, ROBOT_MOTION_THRESHOLD, 255, cv2.THRESH_BINARY)
            kernel = np.ones((ROBOT_MOTION_DILATE_KERNEL, ROBOT_MOTION_DILATE_KERNEL), dtype=np.uint8)
            motion = cv2.dilate(motion, kernel, iterations=1)
            self._prev_gray = gray
        if self.roi_mask is not None:
            motion = cv2.bitwise_and(motion, self.roi_mask)
        return motion

    def _ocr_crop(self, crop: np.ndarray) -> tuple[str | None, float]:
        if self.reader is None or crop.size == 0:
            return None, 0.0
        results = self.reader.readtext(crop, detail=1, paragraph=False, allowlist="0123456789")
        if not results:
            return None, 0.0
        text = "".join(ch for ch in results[0][1] if ch.isdigit())
        confidence = float(results[0][2])
        return (text or None), confidence
