# Status

## Project State

The scorer is now a working `uv`-managed Python project with:

- CLI analysis pipeline
- interactive calibration for hubs and outposts
- interactive saved field-polygon selection
- HSV tuner
- debug frame and debug video output
- single-frame inspect mode
- period-based analysis windows

Core package layout lives under `frc_scorer/`, with `main.py` as the CLI entrypoint.

## Major Changes Implemented

### Project / Environment

- Switched dependency management to `uv`
- Added `pyproject.toml`
- Added `README.md`
- Added `KNOWN_ISSUES.md`

### Calibration / Setup

- Calibration now defaults to opening at `15s` instead of frame `0`
- Added `--calibration-frame-seconds`
- Added saved field-polygon selection in addition to hub/outpost calibration
- Field polygon is saved as `*.field.json`
- Calibration is saved as `*.calib.json`
- Crop compatibility checks were added so saved calibration and field polygon must match the active `--crop`

### HSV Tuner

- Added better on-screen guidance in `frc_scorer.utils.hsv_tuner`
- Switched target cycling from `Tab` to `Enter`
- Added support for `--crop`
- Added a visible slider-order legend because OpenCV/Qt labels were missing on this machine

### Performance / Workflow

- Added `--crop`
- Added `--field-polygon`
- Added `--analysis-start`
- Added `--analysis-end`
- Added `--frame-stride`
- Added `--period` selector
- Added `--inspect-frame`
- Added `--inspect-frame-context`
- Reduced OCR frequency so EasyOCR is no longer run on every frame

### Period / Timing Model

Current timing model:

- auto: `0-20`
- freeze: `20-25`
- transition: `25-35`
- shift1: `35-60`
- shift2: `60-85`
- shift3: `85-110`
- shift4: `110-135`
- endgame: `135-165`

Important notes:

- `freeze` exists internally but is not a selectable scoring period
- `--period` accepts:
  - `1..7`
  - `auto`
  - `transition`
  - `shift1`
  - `shift2`
  - `shift3`
  - `shift4`
  - `endgame`
- period-based analysis windows now include the `3s` post-period grace

Example:

- with `--match-start=5`, `--period shift1` now analyzes `40s -> 68s`

### Robot Detection

Robot detection was the weakest early subsystem. The following refinements were made:

- motion-gated robot detection to suppress static red/blue field elements
- more aggressive mask merging
- looser contour acceptance for fragmented bumpers
- minimum bbox filters for tiny false positives
- same-alliance fragment merging
- limit to the best `3` detections per alliance

Result:

- robot detection is now much more usable
- latest inspect results were approximately:
  - red: `3` boxes, all correct
  - blue: `4` boxes, `1` false positive

### Ingress / Scoring Detection

Ingress detection was the main scoring blocker. Changes made:

- eligible recent-in-flight fallback so tracks can still score shortly after leaving `in_flight`
- diagnostics split for active vs inactive hub hits
- 3-second grace now applies after auto and transition too, not just shifts
- added a larger near-hub scoring gate as a fallback to the strict ingress polygon

This substantially improved scoring:

- originally: `0` ingress events
- then: `4` ingress events
- after extending period window with grace: `7` ingress events
- blue alliance total moved from `0` to `6` in the tested `shift1` window

## Diagnostics / Debugging Added

The CLI now supports:

- `--debug`
- `--debug-video`
- `--debug-stage all|fuel|robot|ingress`
- `--inspect-frame`
- `--inspect-frame-context`

Generated artifacts include:

- annotated debug frames
- `debug/annotated.mp4`
- inspect-frame raw JPEG
- inspect-frame annotated JPEG
- fuel mask JPEG
- red robot mask JPEG
- blue robot mask JPEG
- robot motion mask JPEG

Diagnostics now include counters such as:

- `fuel_candidates`
- `fuel_in_flight`
- `robot_red_detections`
- `robot_blue_detections`
- `ingress_events`
- `ingress_blue_inside_active`
- `ingress_blue_inside_inactive`
- `ingress_red_inside_active`
- `ingress_red_inside_inactive`
- `ingress_blue_gate_active`
- `ingress_red_gate_inactive`

## Most Recent Observations

Using:

```bash
uv run python main.py \
  --video dl/2026-mibat-q03.mkv \
  --blue 8126 11407 5577 \
  --red 7211 10654 6002 \
  --match-start=5 \
  --auto-winner red \
  --period shift1 \
  --frame-stride 1 \
  --debug-video \
  --debug-stage ingress \
  --hsv events/mibat.hsv.json
```

Recent results:

- `ingress_blue_gate_active: 58`
- `ingress_events: 7`
- `BLUE ALLIANCE - 6 fuel scored`

Expected blue total for this tested window is believed to be `8`, so the scorer is now undercounting by a smaller margin rather than failing completely.

The red inactive-hub hits also made sense diagnostically:

- `ingress_red_inside_inactive` and `ingress_red_gate_inactive` were nonzero
- this likely reflects red intentionally banking balls into an inactive zone for later retrieval
- these should not count, so that behavior now appears correct

## What’s Next

### Highest-Value Next Fix

Refine ingress triggering to reduce the remaining undercount.

Current likely issue:

- the larger scoring gate is recovering real makes
- but the event trigger still uses hub-wide debounce and simple gate entry
- this can miss closely spaced successive makes

Recommended next change:

1. Replace or reduce hub-wide debounce
2. Add per-track duplicate suppression
3. Keep the large gate as a candidate region, but require a scoring-like approach:
   - ball crosses into gate
   - ball is moving toward hub center
   - recent upward/scoring trajectory

### Secondary Next Step

Once ingress is closer to expected counts, shift attention to:

- robot track persistence
- per-robot attribution stability
- whether the remaining `1-2` missing balls are lost before attribution or during attribution

### Practical Debugging Loop

For continued iteration:

1. run one scoring period at `--frame-stride 1`
2. write `--debug-video --debug-stage ingress`
3. compare obvious makes against:
   - `ingress_blue_gate_active`
   - `ingress_events`
4. only after ingress is close, tune attribution further

