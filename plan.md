# FRC 2026 REBUILT — Match Ball Scoring Analyzer
## Plan for Claude Code

---

## Project Overview

Build a Python command-line tool that processes a downloaded video of an FRC 2026 REBUILT match and outputs how many fuel balls each robot scored, broken down by team number. Alliance-level totals are high-confidence. Per-robot attribution is best-effort with uncertainty ranges.

---

## The Game (What You Need to Know)

**REBUILT 2026** is an FRC game where two alliances (blue and red, 3 robots each) shoot foam balls called **FUEL** into their alliance's **HUB**. Each ball scored = 1 point.

Key facts:
- FUEL balls are ~5.91 inches diameter, yellow foam
- The HUB opening is 6 feet off the ground
- Robots are max 40 inches tall — every robot **shoots** balls in an upward arc into the hub
- All 4 bumper faces on each robot display the team number
- Human players (HP) can also throw balls directly into the hub from the outpost along the alliance wall
- Both hubs are on opposite ends of the field — one per alliance

**Match structure (total ~2 min 40 sec):**

| Period | Duration | Both Hubs Active? |
|---|---|---|
| AUTO | 15 sec | Yes — both active |
| TRANSITION SHIFT | 10 sec | Yes — both active |
| SHIFT 1 | 25 sec | No — one alliance only |
| SHIFT 2 | 25 sec | No — opposite alliance |
| SHIFT 3 | 25 sec | No — same as shift 1 |
| SHIFT 4 | 25 sec | No — same as shift 2 |
| ENDGAME | 30 sec | Yes — both active |

During shifts 1–4, only one hub is active at a time and alternates every 25 seconds. Which alliance's hub is inactive first in Shift 1 is determined by which alliance scored more points in AUTO (the AUTO winner's hub goes inactive first in Shift 1).

**Scoring rule:** Balls scored into an **inactive** hub do not count. There is a 3-second grace period at the end of each shift — balls that entered the hub within 3 seconds after a shift ends still count.

---

## Inputs

```bash
python main.py \
  --video qual_3.mp4 \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 14.5 \
  --auto-winner blue \
  --hsv events/MIBAT.hsv.json \        # optional, falls back to config.py defaults
  --shift-totals shifts.json \         # optional, improves per-robot accuracy
  --use-saved-cal \                    # optional, skip recalibration
  --output results.json                # optional, also always prints human-readable
```

| Argument | Required | Description |
|---|---|---|
| `--video` | Yes | Path to local video file |
| `--blue` | Yes | 3 team numbers on blue alliance |
| `--red` | Yes | 3 team numbers on red alliance |
| `--match-start` | Yes | Seconds into the video where AUTO begins |
| `--auto-winner` | Yes | `blue` or `red` — which alliance won AUTO |
| `--hsv` | No | Path to per-event HSV calibration JSON |
| `--shift-totals` | No | Path to JSON file with official per-shift fuel totals (see below) |
| `--use-saved-cal` | No | Skip interactive calibration, reuse saved `.calib.json` |
| `--output` | No | Path to write JSON output |

---

## Shift Totals Input (Optional)

Official per-shift fuel counts can be obtained from the match results page at `https://frc-events.firstinspires.org/2026/<EVENT>/qualifications/<N>`. If the page only breaks down auto vs. teleop (not individual shifts), provide what is available and leave the rest as `null` — any non-null value provides a useful constraint.

Create a `shifts.json` file and pass it via `--shift-totals`:

```json
{
  "blue": {
    "auto": 12,
    "transition": 3,
    "shift_1": 0,
    "shift_2": 28,
    "shift_3": 0,
    "shift_4": 22,
    "endgame": 4
  },
  "red": {
    "auto": 8,
    "transition": 0,
    "shift_1": 31,
    "shift_2": 0,
    "shift_3": 24,
    "shift_4": 0,
    "endgame": 3
  }
}
```

If individual shift totals are not available but overall auto and teleop totals are, this is also valid:

```json
{
  "blue": {"auto": 15, "teleop": 54},
  "red":  {"auto": 8,  "teleop": 58}
}
```

When `--shift-totals` is provided, a reconciliation pass runs in `scoring/accumulator.py` after the main accumulation loop. See the reconciliation section under Step 10 for details.

---

## Calibration (Per Video, Interactive)

On first run against a video, the tool opens frame 0 in a window and prompts the user to click 4 points:

1. Center of the **blue hub opening** (where balls enter)
2. Center of the **red hub opening**
3. Location of the **blue outpost** (where the blue human player stands)
4. Location of the **red outpost**

From these 4 clicks, the tool computes:
- A small **ingress polygon** around each hub opening (for ball counting)
- A **hub approach zone** around each hub (larger region, for robot proximity context)
- An **outpost zone** around each outpost position (for human player attribution)

The calibration is saved to `<videoname>.calib.json` and reloaded automatically on re-runs (skipping the click step when `--use-saved-cal` is passed).

```json
{
  "video": "qual_3.mp4",
  "blue_hub_center": [412, 318],
  "red_hub_center": [867, 318],
  "blue_outpost": [105, 480],
  "red_outpost": [1175, 480],
  "hub_ingress_radius_px": 30,
  "hub_approach_radius_px": 120,
  "outpost_radius_px": 60,
  "frame_width": 1280,
  "frame_height": 720,
  "created_at": "2026-04-04T12:00:00"
}
```

---

## HSV Tuning Tool (Per Event)

Lighting varies between venues. Before processing matches from a new event, run the interactive tuner:

```bash
python utils/hsv_tuner.py --video qual_3.mp4 --frame 120
```

This opens a split window: raw frame on the left, HSV mask on the right. Sliders control the HSV range in real time. The user tunes three targets in sequence (TAB to cycle):

1. **Yellow fuel balls** — balls should light up white, field/robots should be black
2. **Red bumpers** — red robot bumpers light up, everything else dark
3. **Blue bumpers** — blue robot bumpers light up, everything else dark

Press W to save, Q to quit. Output is saved to a JSON file (e.g. `events/MIBAT.hsv.json`) and passed to the main pipeline via `--hsv`.

If no HSV file is provided, the pipeline uses defaults from `config.py`.

**Note:** Red wraps around in HSV space (hue ~0 and ~180 are both red). The red bumper detection uses two HSV ranges and ORs the masks together.

---

## Project Structure

```
frc_scorer/
│
├── main.py                      # CLI entry point, wires all modules together
├── config.py                    # Constants: default HSV ranges, zone sizes, etc.
├── requirements.txt
├── KNOWN_ISSUES.md              # See section below
│
├── calibration/
│   ├── setup.py                 # Interactive click UI for hub/outpost locations
│   ├── store.py                 # Save/load .calib.json
│   └── zones.py                 # Compute ingress polygon, approach zone, outpost zone from click points
│
├── detection/
│   ├── fuel_ball.py             # HSV yellow masking, contours, velocity, state classification
│   └── robot.py                 # HSV red/blue bumper detection + bounding boxes + OCR
│
├── tracking/
│   ├── ingress.py               # Detect balls crossing into hub ingress polygon, debounce
│   ├── ball_tracker.py          # Track ball trajectories, parabolic arc fit, launch point extrapolation
│   ├── robot_tracker.py         # Centroid tracking for 6 robots across frames
│   └── attribution.py           # Map scoring events to robot or human player
│
├── scoring/
│   ├── period.py                # Pure timestamp math: hub active state per frame
│   ├── accumulator.py           # Running totals by alliance, period, robot + reconciliation pass
│   ├── reconciler.py            # Rescale per-robot counts to match known shift totals
│   └── output.py                # Format human-readable table and JSON
│
└── utils/
    ├── video.py                 # Frame iteration, FPS, timestamp-to-frame conversion
    ├── hsv_tuner.py             # Interactive HSV slider tool
    └── viz.py                   # Debug visualization: draw zones, detections, trajectories
```

---

## Build Order

Build and test each module in this order. Each step has a testable output before moving on.

### Step 1 — `utils/video.py` + `utils/viz.py`
Frame iteration wrapper around OpenCV VideoCapture. Yields `(frame_index, timestamp_seconds, frame)` tuples. `viz.py` provides helper functions to draw colored polygons, circles, bounding boxes, and text onto frames for debug output.

**Test:** Print frame count, FPS, and duration of a test video. Render a frame with a test polygon drawn on it.

### Step 2 — `calibration/`
Interactive OpenCV window showing frame 0. User clicks 4 points in sequence with on-screen prompts. Compute zones from click points. Save/load JSON. On re-run with saved calibration, skip the click step and print the loaded zone locations.

**Test:** Run against a real match video, click 4 points, verify the saved JSON looks correct, reload it.

### Step 3 — `scoring/period.py`
Pure math, no CV. Given `match_start` (seconds), `auto_winner` (string), and a video timestamp, return the current period and which hubs are active. Include the 3-second grace period at shift boundaries — a ball scored up to 3 seconds after a shift ends still counts for that shift.

```python
def get_hub_state(video_ts: float, match_start: float, auto_winner: str) -> dict:
    # Returns: {"period": str, "blue_active": bool, "red_active": bool}
```

Match timing (seconds from match start):
- 0–15: AUTO (both active)
- 15–25: TRANSITION (both active)
- 25–50: SHIFT 1 (auto winner inactive)
- 50–75: SHIFT 2 (auto winner active)
- 75–100: SHIFT 3 (auto winner inactive)
- 100–125: SHIFT 4 (auto winner active)
- 125–160: ENDGAME (both active)

**Test:** Step through timestamps 0–160 in 1-second increments and print the hub state. Verify it matches the table above for both `auto_winner=blue` and `auto_winner=red`.

### Step 4 — `utils/hsv_tuner.py`
Interactive OpenCV window. Left half: raw frame. Right half: HSV mask. Six trackbars (H_low, H_high, S_low, S_high, V_low, V_high). TAB cycles through the three tuning targets (fuel, red bumper, blue bumper). W saves to JSON. R resets to defaults. Q quits.

**Test:** Run on a real match frame, tune yellow fuel detection until balls are clearly visible.

### Step 5 — `detection/fuel_ball.py`
Apply HSV yellow mask to the field portion of the frame (exclude overlay if present). Find contours. Filter by area corresponding to the expected ball radius range in pixels (`FUEL_RADIUS_MIN_PX` to `FUEL_RADIUS_MAX_PX` from config). For each valid contour, compute centroid and apparent radius.

Assign a **state** to each detection:
- `in_flight`: centroid is in the upper portion of the frame AND has upward velocity (negative dy in image coordinates where y increases downward)
- `free`: centroid is in the lower portion of the frame or has low/no velocity
- `unknown`: insufficient history to determine

Output a `FuelBallDetection` dataclass per detected ball:
```python
@dataclass
class FuelBallDetection:
    centroid: tuple[int, int]        # (x, y) pixel coords
    radius_px: int
    state: Literal["free", "in_flight", "unknown"]
    velocity: tuple[float, float]    # (dx, dy) pixels/frame
    track_id: int                    # persistent ID across frames
```

**Test:** Run on a sequence of frames, visualize detections with `viz.py`. Verify balls are detected and free vs in-flight classification looks correct.

### Step 6 — `tracking/ingress.py`
For each frame, check if any `in_flight` ball centroid has crossed into the hub ingress polygon. "Crossed into" means the centroid was outside the polygon in the previous frame and is inside it in the current frame (boundary crossing, not just presence).

Only count ingress events for the **active hub** at that timestamp (from `period.py`). Balls entering the inactive hub are ignored.

Debounce: after an ingress event fires for a given hub, suppress further events from that hub for 8 frames (~0.27 seconds at 30fps) to avoid double-counting a single ball.

Emit an `IngressEvent` per scoring ball:
```python
@dataclass
class IngressEvent:
    frame_index: int
    timestamp: float
    alliance: Literal["blue", "red"]
    period: str
    ball_track_id: int
```

**First testable milestone:** Run the full pipeline to this point and print a count of ingress events per alliance per period. Cross-check against the known match score from `frc-events.firstinspires.org` to validate detection accuracy.

### Step 7 — `detection/robot.py` + `tracking/robot_tracker.py`

**`robot.py`:** Apply HSV red/blue bumper masks (two ranges for red, one for blue). Find large contours (bumpers are big). Return bounding boxes with alliance color. For each robot detection, crop the bumper region and run easyocr on it.

Since we know the 6 possible team numbers in advance (3 per alliance), OCR is a classification problem not a transcription problem. After getting raw OCR text, find the closest match among the 3 known team numbers for that alliance using string edit distance. Once a robot has been identified with the same number 3+ times across frames, lock that track ID to that team number.

**`robot_tracker.py`:** Maintain persistent track IDs for all 6 robots across frames using centroid tracking (scipy `linear_sum_assignment` for Hungarian algorithm assignment). Output per frame: list of `RobotTrack` with position, bounding box, alliance, and team number (or None if not yet identified).

```python
@dataclass
class RobotTrack:
    track_id: int
    centroid: tuple[int, int]
    bbox: tuple[int, int, int, int]   # x, y, w, h
    alliance: Literal["blue", "red"]
    team_number: int | None           # None until OCR locks it
    ocr_confidence: float             # 0.0–1.0
```

**Test:** Visualize robot bounding boxes and team number labels on several frames. Verify OCR resolves to correct team numbers within the first ~30 seconds of match footage.

### Step 8 — `tracking/ball_tracker.py`
For each in-flight ball, maintain a trajectory history (list of centroid positions, oldest first). When an `IngressEvent` fires:

1. Retrieve the trajectory history for that ball's `track_id`
2. Fit a degree-2 polynomial (parabola) to the (x, y) positions using `numpy.polyfit`
3. Extrapolate the parabola backward to the y-coordinate corresponding to robot height (configurable, default ~robot_height_band_px from config)
4. The x-coordinate at that y gives the **estimated launch point**
5. Store the launch point in a `BallTrajectory` dataclass

```python
@dataclass
class BallTrajectory:
    track_id: int
    ingress_event: IngressEvent
    positions: list[tuple[int, int]]   # centroid history, oldest first
    launch_point: tuple[int, int] | None
    fit_quality: Literal["high", "medium", "low", "failed"]
      # high: 5+ points, low residual
      # medium: 3-4 points or moderate residual
      # low: 2 points only
      # failed: <2 points, use fallback
```

Fit quality drives the confidence rating in the final output.

**Test:** Visualize trajectory arcs and extrapolated launch points on frames around scoring events. Verify launch points land near the correct robot.

### Step 9 — `tracking/attribution.py`
Given a `BallTrajectory` with a `launch_point`, determine which robot or source scored it:

```
launch_point X, Y
    │
    ├── Falls within a robot bounding box?
    │     → credit that robot (use the RobotTrack at that frame)
    │
    ├── Falls within the outpost zone for the active alliance?
    │     → credit "human_player"
    │
    ├── Fit quality is "failed"?
    │     → credit "unattributed", flag in output
    │
    └── Falls near no known zone?
          → credit "unattributed", flag in output
```

Confidence per attribution:
- `high`: fit_quality=high AND launch point clearly inside one bounding box
- `medium`: fit_quality=medium OR launch point near edge of bounding box
- `low`: fit_quality=low OR ambiguous between two robots

Output an `AttributedScore`:
```python
@dataclass
class AttributedScore:
    ingress_event: IngressEvent
    team_number: int | None         # None for human_player or unattributed
    source: Literal["robot", "human_player", "unattributed"]
    confidence: Literal["high", "medium", "low"]
    uncertainty_balls: int          # ±N for output display
```

### Step 10 — `scoring/accumulator.py` + `scoring/reconciler.py` + `scoring/output.py`

**`accumulator.py`:** Collect all `AttributedScore` events. Aggregate into totals by team, alliance, and period. Compute per-robot uncertainty ranges based on confidence distribution.

**`reconciler.py`:** Runs after accumulation if `--shift-totals` is provided. For each period where an official total is known, compare the CV count to the official count and rescale per-robot attributions proportionally within that period.

Reconciliation logic per period:

```
cv_total    = sum of CV-attributed balls for this alliance in this period
known_total = official count from --shift-totals

if cv_total == known_total:
    no adjustment needed

if cv_total < known_total:
    # We missed some balls — distribute the difference proportionally
    shortfall = known_total - cv_total
    for each robot in period:
        robot.fuel += shortfall * (robot.fuel / cv_total)
    # Round to integers, ensure sum == known_total
    # Note in output that upward rescaling was applied

if cv_total > known_total:
    # We overcounted — scale down proportionally
    for each robot in period:
        robot.fuel = round(robot.fuel * known_total / cv_total)
    # Note in output that downward rescaling was applied
```

Important constraints on reconciliation:
- Rescaling is proportional, not arbitrary. A robot that scored 0 CV balls in a period gets 0 after rescaling.
- If `cv_total == 0` but `known_total > 0` (we detected nothing in a period that had scoring), flag as `detection_failure` for that period rather than attempting to distribute — we have no basis for attribution.
- Unattributed balls (human player or failed arc fit) are included in `cv_total` for the ratio calculation but excluded from robot rescaling. The reconciler distributes only the robot-attributed portion proportionally.
- The human player count for a period is not rescaled — it is kept as-is from CV detection.
- Always record both the raw CV count and the reconciled count in output so the user can see how much adjustment was made.

Reconciliation tightens uncertainty ranges: after rescaling to a known total, per-robot uncertainty is bounded by the proportional share of the official count rather than the full match variance.

**`output.py`:** Produce both output formats.

**Human-readable:**
```
═══════════════════════════════════════════════════════
  FRC REBUILT 2026 — Match Analysis
  Video: qual_3.mp4
═══════════════════════════════════════════════════════

BLUE ALLIANCE — 69 fuel scored  (official: 69 ✓)
  Team 1234:  28 balls  (±3)   confidence: high    [reconciled]
  Team 5678:  31 balls  (±4)   confidence: high    [reconciled]
  Team 9012:  10 balls  (±2)   confidence: medium  [reconciled]
  Human player: 0 balls

RED ALLIANCE — 66 fuel scored  (official: 66 ✓)
  Team 3456:  40 balls  (±4)   confidence: high    [reconciled]
  Team 7890:  18 balls  (±3)   confidence: high    [reconciled]
  Team 1122:   8 balls  (±2)   confidence: medium  [reconciled]
  Human player: 0 balls

Per-period breakdown:
  Period       Blue  Red  Active  Off(B)  Off(R)  Acc(B)   Acc(R)
  AUTO          12    8   Both    12      8       100%     100%
  TRANSITION     3    0   Both     3      0       100%     100%
  SHIFT 1        0   31   Red      0     31       100%     100%
  SHIFT 2       28    0   Blue    28      0       100%     100%
  SHIFT 3        0   24   Red      0     24       100%     100%
  SHIFT 4       22    0   Blue    22      0       100%     100%
  ENDGAME        4    3   Both     4      3       100%     100%

  [reconciled] = per-robot counts rescaled to match official shift totals
  Off = official count   Acc = CV detection accuracy before reconciliation

Attribution: parabolic arc trace-back + shift reconciliation
Unattributed balls: 0 blue, 0 red
═══════════════════════════════════════════════════════
```

**JSON:**
```json
{
  "meta": {
    "video": "qual_3.mp4",
    "match_start_ts": 14.5,
    "auto_winner": "blue",
    "shift_totals_provided": true,
    "processed_at": "2026-04-04T12:00:00"
  },
  "alliances": {
    "blue": {
      "total_fuel": 69,
      "total_fuel_official": 69,
      "robots": [
        {
          "team": 1234,
          "fuel_scored": 28,
          "fuel_scored_raw_cv": 27,
          "uncertainty": 3,
          "confidence": "high",
          "reconciled": true,
          "bumper_ocr_confidence": 0.94
        }
      ],
      "human_player_fuel": 0,
      "unattributed_fuel": 0
    },
    "red": {}
  },
  "periods": [
    {
      "period": "auto",
      "blue_fuel": 12, "blue_fuel_official": 12, "blue_cv_accuracy": 1.0,
      "red_fuel": 8,   "red_fuel_official": 8,   "red_cv_accuracy": 1.0,
      "active": "both"
    },
    {
      "period": "shift_1",
      "blue_fuel": 0,  "blue_fuel_official": 0,  "blue_cv_accuracy": null,
      "red_fuel": 31,  "red_fuel_official": 31,  "red_cv_accuracy": 1.0,
      "active": "red"
    }
  ],
  "attribution_stats": {
    "method": "parabolic_arc_traceback_with_reconciliation",
    "total_scoring_events": 135,
    "fit_quality": {"high": 115, "medium": 14, "low": 4, "failed": 2},
    "unattributed": 2,
    "periods_with_detection_failure": []
  }
}
```

### Step 11 — `main.py`
Wire all modules together. Parse CLI arguments. Load shift totals JSON if provided. Run calibration (or load saved). Process video frame by frame. Run reconciliation pass after accumulation if shift totals were provided. Print progress every 5 seconds of video. Write outputs.

---

## Per-Frame Processing Loop

```
For each frame (30fps):
│
├── 1. get_hub_state(timestamp, match_start, auto_winner)
│      → which alliance hub is active right now
│
├── 2. detect yellow fuel balls (detection/fuel_ball.py)
│      → list of FuelBallDetection with state + velocity
│
├── 3. detect robot bumpers + run OCR (detection/robot.py)
│      → update robot track IDs and team number assignments
│
├── 4. update ball trajectory histories (tracking/ball_tracker.py)
│      → for in_flight balls, append centroid to trajectory
│
├── 5. check for hub ingress events (tracking/ingress.py)
│      → did any ball cross into the active hub polygon?
│      → if yes: emit IngressEvent, trigger arc fit
│
├── 6. for each IngressEvent: fit parabola, find launch point
│      (tracking/ball_tracker.py)
│
├── 7. attribute to robot or human player
│      (tracking/attribution.py)
│      → emit AttributedScore
│
└── 8. accumulate score
       (scoring/accumulator.py)
```

---

## Key Configuration Constants (`config.py`)

```python
# HSV defaults (tunable per event via hsv_tuner.py)
HSV_YELLOW_FUEL_DEFAULT = {
    "lower": (20, 100, 100),
    "upper": (35, 255, 255)
}
HSV_RED_BUMPER_DEFAULT = [
    {"lower": (0,   120, 70), "upper": (10,  255, 255)},
    {"lower": (170, 120, 70), "upper": (180, 255, 255)}   # red wraps in HSV
]
HSV_BLUE_BUMPER_DEFAULT = {
    "lower": (100, 120, 70),
    "upper": (130, 255, 255)
}

# Ball sizing (pixels) — tune if camera distance varies significantly
FUEL_RADIUS_MIN_PX = 8
FUEL_RADIUS_MAX_PX = 35

# Ingress debounce
INGRESS_DEBOUNCE_FRAMES = 8      # ~0.27 sec at 30fps

# Shift grace period
SHIFT_GRACE_SECONDS = 3.0

# Trajectory fitting
MIN_POINTS_FOR_FIT = 3           # minimum frames of arc history for parabolic fit
ROBOT_HEIGHT_BAND_PX = 200       # y-pixel band where robots operate (bottom of frame)

# OCR identity locking
OCR_LOCK_THRESHOLD = 3           # number of consistent reads before locking team number

# Zone radii (pixels) — set during calibration, these are defaults
HUB_INGRESS_RADIUS_PX = 30
HUB_APPROACH_RADIUS_PX = 120
OUTPOST_RADIUS_PX = 60
```

---

## Dependencies (`requirements.txt`)

```
opencv-python>=4.9.0
numpy>=1.26.0
scipy>=1.12.0
easyocr>=1.7.0
torch>=2.2.0          # CPU by default, GPU via torch.cuda.is_available()
Pillow>=10.0.0
```

**GPU note:** PyTorch is included from day one. Use `device = torch.device("cuda" if torch.cuda.is_available() else "cpu")` wherever tensors are used. On CPU this runs fine but slowly. GPU support requires no code changes — only hardware.

---

## Known Issues and Edge Cases (`KNOWN_ISSUES.md`)

Create this file in the repo. It exists so future developers know what to expect.

**1. Simultaneous shots from multiple robots**
Two robots firing at the same time produce crossing arcs. The ball tracker should assign independent track IDs to each arc. Attribution will work correctly as long as the arcs don't fully overlap.

**2. Occluded launch point**
A robot shooting from behind another robot may have its launch obscured. The parabolic fit will use only the visible portion of the arc. Attribution confidence will be downgraded to `medium` or `low`. This is acceptable.

**3. Very short shots (robot very close to hub)**
A robot positioned directly under the hub has a very steep, short arc — possibly only 2–3 trackable frames. Parabolic fit is unreliable with so few points. Attribution falls back to whichever robot is nearest to the hub at that moment. Flag as `low` confidence.

**4. Human player throws**
Human players on the outpost can throw fuel directly into the hub. These arcs originate from the outpost zone rather than any robot bounding box. The attribution logic catches this case and labels it `human_player`. These are included in alliance totals but not in any robot's count.

**5. Ball-on-ball occlusion in flight**
At high fire rates (2–3 balls/sec), multiple balls may be in flight simultaneously and briefly overlap in the frame. The tracker may merge them temporarily. They typically re-separate before ingress. If they don't, one ingress event fires for two balls — this causes undercounting. Mitigate by tuning the debounce window.

**6. Balls scored into inactive hub**
Per the rules, these do not count. The pipeline ignores ingress events at the inactive hub. If a team scores into the wrong hub by mistake, it will correctly not appear in output.

**7. Lighting variation within a match**
If arena lighting changes significantly mid-match (e.g., spotlights during endgame), the HSV mask tuned at the start may degrade. If ball detection accuracy drops late in the match, re-tune HSV for a late-match frame and compare.

**8. Yellow field elements**
The FRC field may have other yellow elements (field borders, caution tape, etc.). The ball size filter (`FUEL_RADIUS_MIN_PX` / `FUEL_RADIUS_MAX_PX`) is the primary defense. Also, free balls on the ground are filtered out by state classification (only `in_flight` balls trigger ingress events). Run the HSV tuner and inspect carefully for false positives.

---

## Validation Strategy

Since we do not rely on the broadcast score overlay, use these methods to validate accuracy:

1. **Internal consistency check:** During shifts 1–4, only one hub should be active. Verify the pipeline counts zero (or near zero) balls for the inactive alliance during each shift. Nonzero counts indicate false ingress detections.

2. **Cross-check against published results:** After processing, compare alliance totals against the official match score at `https://frc-events.firstinspires.org/2026/<EVENT>/qualifications/<N>`. The official score includes fuel + tower climb points, so subtract known climb points (10/20/30 per robot). The remainder should match our fuel count within a small margin.

3. **Per-robot plausibility check:** No single robot should score more balls than is physically possible given the match duration and reasonable cycle times. Flag any robot attributed with more than ~150 balls (2.5/sec sustained for 60 active seconds) as a potential attribution error.

---

## Debug Visualization

Run with `--debug` flag to write annotated frames to a `debug/` folder:

```bash
python main.py --video qual_3.mp4 ... --debug
```

Each debug frame shows:
- Hub ingress polygons (blue/red outlines)
- Detected fuel balls (yellow circles, labeled with track ID and state)
- Robot bounding boxes (colored by alliance, labeled with team number)
- Ball trajectory arcs (dotted lines)
- Extrapolated launch points (X marker)
- Current period and active hub (top-left text overlay)

This is the primary tool for diagnosing detection problems.
