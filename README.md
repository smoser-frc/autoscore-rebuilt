# FRC 2026 REBUILT Match Ball Scoring Analyzer

Python CLI for estimating alliance and per-robot fuel scoring from match video.

## Setup

```bash
uv sync
```

## HSV Tuning

Before analyzing matches from a new event, tune the HSV thresholds for that event's lighting.

Example:

```bash
uv run python -m frc_scorer.utils.hsv_tuner \
  --video dl/2026-mibat-q03.mkv \
  --frame 600 \
  --output events/mibat.hsv.json
```

If you already know a field crop rectangle, you can tune only that portion of the image:

```bash
uv run python -m frc_scorer.utils.hsv_tuner \
  --video dl/2026-mibat-q03.mkv \
  --frame 600 \
  --crop 160,120,1600,900 \
  --output events/mibat.hsv.json
```

How to use the tuner:

- The left panel is the source frame.
- The middle panel is the binary mask for the current target.
- The right panel shows the current HSV values and key bindings.
- Use `Enter` to cycle between `fuel`, `red`, and `blue`.
- Adjust the sliders until the target object is bright in the mask and most of the background is dark.
- Press `W` to save the current thresholds.
- Press `R` to reset the current target to defaults.
- Press `Q` to quit.

What each target means:

- `fuel`: yellow balls should appear in the mask.
- `red`: red bumpers should appear in the mask.
- `blue`: blue bumpers should appear in the mask.

Practical tuning advice:

- Pick a frame where balls and robots are clearly visible.
- Tune `fuel` first, since ball detection drives scoring events.
- For `red` and `blue`, aim to isolate the bumper fabric, not the whole robot.
- Expect to retune between events if lighting changes.

The tuner saves a JSON file you can pass to the main scorer with `--hsv`.

## Calibration

On the first scoring run for a video, the tool opens the frame at 15 seconds by default and asks you to click 4 points in order:

1. Blue hub center
2. Red hub center
3. Blue outpost
4. Red outpost

Those clicks are saved in a `*.calib.json` file next to the video. Later runs reuse that file automatically.

If you use `--crop`, calibration is performed within the cropped view, and the saved calibration is tied to that crop rectangle.

If 15 seconds is still not a good frame for calibration, override it with:

```bash
--calibration-frame-seconds 22.5
```

## Run Analysis

```bash
uv run frc-scorer \
  --video dl/2026-mibat-q03.mkv \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 0 \
  --auto-winner blue \
  --hsv events/mibat.hsv.json \
  --output results.json \
  --debug
```

You can also run:

```bash
uv run python main.py ...
```

If you want to limit processing to the field area, add:

```bash
--crop x,y,width,height
```

If you do not pass `--field-polygon`, the scorer now opens a one-time field-polygon picker for that video and saves the result next to the video as `*.field.json`. On later runs it reuses that saved polygon automatically.

## Faster Iteration

The full pipeline is expensive on older laptops, especially because robot OCR is still one of the slowest stages. The recommended workflow is to start narrow, tune until you see nonzero detections, and only then run longer windows.

Use these controls to make runs much faster:

- `--period <selector>`: analyze one scoring period relative to `--match-start`.
- `--analysis-start <seconds>`: start partway into the file.
- `--analysis-end <seconds>`: stop early and test only one scoring period.
- `--frame-stride <N>`: process every Nth frame. The default is `2`. Larger values are faster.
- `--crop x,y,width,height`: remove dead screen area and overlays.
- `--field-polygon x1,y1,x2,y2,x3,y3,x4,y4`: restrict robot detection to the field travel area. Ball detection is also restricted to a derived region above that polygon.

Scoring periods:

- `1` or `auto`: autonomous, 20 seconds
- post-auto freeze: 5 seconds, no robot motion, not selectable as a scoring period
- `2` or `transition`: transition, 10 seconds
- `3` or `shift1`: shift 1, 25 seconds
- `4` or `shift2`: shift 2, 25 seconds
- `5` or `shift3`: shift 3, 25 seconds
- `6` or `shift4`: shift 4, 25 seconds
- `7` or `endgame`: end game, 30 seconds

Example: test only shift 1 instead of the full match:

```bash
uv run python main.py \
  --video dl/2026-mibat-q03.mkv \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 0 \
  --auto-winner blue \
  --hsv events/mibat.hsv.json \
  --period 3 \
  --frame-stride 3
```

Example: add both a crop and a field polygon:

```bash
uv run python main.py \
  --video dl/2026-mibat-q03.mkv \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 0 \
  --auto-winner blue \
  --crop 160,120,1600,900 \
  --field-polygon 120,640,1480,640,1600,860,40,860 \
  --period 3 \
  --frame-stride 3 \
  --hsv events/mibat.hsv.json
```

If you omit `--field-polygon`, the tool will ask you to click the four field travel corners on the calibration frame and save them for reuse.

During a run, the tool now prints progress with:

- processed frame count
- cumulative fuel detections
- ingress event count
- attributed score count

If all of those stay at zero, the fastest next step is usually:

1. Verify the crop and field polygon are not excluding the hubs or ball flight area.
2. Re-check the HSV tuning on a frame from the exact period you are testing.
3. Run a short window with `--debug` and inspect the written debug frames.

## Diagnostics

When results are unreasonable, do not rerun the full match immediately. Use one short period and inspect the intermediate artifacts.

Useful options:

- `--debug`: write annotated debug frames to `debug/`
- `--debug-video`: write an annotated video for the processed window to `debug/annotated.mp4`
- `--debug-stage all|fuel|robot|ingress`: choose which stage to emphasize in the overlays
- `--inspect-frame <frame_index>`: write masks and overlays for one frame and exit

Example: inspect only one period and write an annotated video:

```bash
uv run python main.py \
  --video dl/2026-mibat-q03.mkv \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 0 \
  --auto-winner blue \
  --period shift1 \
  --frame-stride 1 \
  --debug-video \
  --debug-stage fuel \
  --hsv events/mibat.hsv.json
```

Example: inspect one frame and write masks plus an annotated JPEG:

```bash
uv run python main.py \
  --video dl/2026-mibat-q03.mkv \
  --blue 1234 5678 9012 \
  --red 3456 7890 1122 \
  --match-start 0 \
  --auto-winner blue \
  --inspect-frame 3200 \
  --debug-stage all \
  --hsv events/mibat.hsv.json
```

This writes files like:

- `debug/inspect_003200_raw.jpg`
- `debug/inspect_003200_annotated.jpg`
- `debug/inspect_003200_fuel_mask.jpg`
- `debug/inspect_003200_robot_red_mask.jpg`
- `debug/inspect_003200_robot_blue_mask.jpg`

How you can help:

1. Run one short period with `--debug-video --frame-stride 1`.
2. Tell me whether the yellow mask is finding real balls.
3. Tell me whether any circles are being drawn on balls that should score.
4. Tell me whether the hub polygons look correctly placed.
5. If the masks look wrong, send me the exact frame number or the generated inspect JPEG names so I can tune the heuristics against a concrete failure.
