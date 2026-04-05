# notes
I had claude write me a plan.md file, and then iterated on it with codex using
gpt-5.4 medium.

this is what it came up with.

I did:
1. downloaded a video with yt-dlp from https://frc-eventsth.firstinspires.org/2026/MIBAT/qualifications/3
2. rename to 2026-mibat-q03.mkva
3. below is what I have for the calibration and field.

I chose an event with just the single camera view rather than the 3 cameras.

```
== dl/2026-mibat-q03.mkv.calib.json ==
{
  "video": "dl/2026-mibat-q03.mkv",
  "crop_rect": null,
  "blue_hub_center": [ 642, 728 ],
  "red_hub_center": [ 1261, 735 ],
  "blue_outpost": [ 62, 866 ],
  "red_outpost": [ 1603, 690 ],
  "hub_ingress_radius_px": 30,
  "hub_approach_radius_px": 120,
  "outpost_radius_px": 60,
  "frame_width": 1920,
  "frame_height": 1080,
  "created_at": "2026-04-04T23:38:17.223473+00:00"
}

== dl/2026-mibat-q03.mkv.field.json ==
{
  "video": "dl/2026-mibat-q03.mkv",
  "crop_rect": null,
  "points": [
    [ 368, 744 ],
    [ 1538, 750 ],
    [ 1838, 1000 ],
    [ 63, 992 ]
  ],
  "frame_width": 1920,
  "frame_height": 1080,
  "calibration_frame_seconds": 15.0,
  "created_at": "2026-04-04T23:38:39.167342+00:00"
}
```


## things that need work
1. counting misses some (a lot), and I have only pointed it at "shift2" and "shift1" of
the mibat-q03 video listed.  Those are very low scoring in general.
2. there is no attribution to robot at all.
3. ocr attempts on all frames made it terribly slow and I don't know if it
   worked or not.  numbers are not _easy_ to read, but not impossible either.
4. ui/selection for calibration or field selection is terrible you can't read
   the README.md has info on the order of clicks.

## example
here is an example command and output that I got.
In this stage1 (first scoring period for blue), blue actually scored 8.
When I ran the same with stage2, it counted red at 32 - red actually scored
like 60.

```
$ uv run python main.py \
    --video dl/2026-mibat-q03.mkv  \
    --blue 8126 11407 5577 \
    --red 7211 10654 6002 
    --match-start=5 \
    --auto-winner red \
    --period shift1  \
    --frame-stride 1  \
    --debug  --debug-video  --debug-stage ingress  \
    --hsv events/mibat.hsv.json
Using CPU. Note: This module is much faster with a GPU.
[analysis-window] source=period=3 video_start=40.00s video_end=68.00s duration=28.00s match_start=5.00s
/home/smoser/src/frc-vid/.venv/lib/python3.12/site-packages/torch/utils/data/dataloader.py:775: UserWarning: 'pin_memory' argument is set as true but no accelerator is found, then device pinned memory won't be used.
  super().__init__(loader)
[progress] t= 40s processed_frames=1 fuel_detections=55 ingress_events=0 attributed_scores=0
[progress] t= 45s processed_frames=301 fuel_detections=17736 ingress_events=0 attributed_scores=0
[progress] t= 50s processed_frames=601 fuel_detections=38388 ingress_events=0 attributed_scores=0
[progress] t= 55s processed_frames=901 fuel_detections=59708 ingress_events=0 attributed_scores=0
[progress] t= 60s processed_frames=1201 fuel_detections=78780 ingress_events=0 attributed_scores=0
[progress] t= 65s processed_frames=1501 fuel_detections=97699 ingress_events=4 attributed_scores=4
FRC REBUILT 2026 - Match Analysis
Video: dl/2026-mibat-q03.mkv

BLUE ALLIANCE - 6 fuel scored
  Team 8126:   0 balls (raw 0, +/-0) confidence: low
  Team 11407:   0 balls (raw 0, +/-0) confidence: low
  Team 5577:   0 balls (raw 0, +/-0) confidence: low
  Human player: 0
  Unattributed: 6

RED ALLIANCE - 1 fuel scored
  Team 7211:   0 balls (raw 0, +/-0) confidence: low
  Team 10654:   0 balls (raw 0, +/-0) confidence: low
  Team 6002:   0 balls (raw 0, +/-0) confidence: low
  Human player: 0
  Unattributed: 1

Per-period breakdown:
  auto       blue=  0 red=  0 active=both off_blue=- off_red=-
  transition blue=  0 red=  0 active=both off_blue=- off_red=-
  shift_1    blue=  6 red=  0 active=blue off_blue=- off_red=-
  shift_2    blue=  0 red=  1 active=red off_blue=- off_red=-
  shift_3    blue=  0 red=  0 active=blue off_blue=- off_red=-
  shift_4    blue=  0 red=  0 active=red off_blue=- off_red=-
  endgame    blue=  0 red=  0 active=both off_blue=- off_red=-

Diagnostics:
  fuel_candidates: 109615
  fuel_contours: 183047
  fuel_free: 38180
  fuel_in_flight: 752
  fuel_unknown: 70683
  ingress_blue_gate: 58
  ingress_blue_gate_active: 58
  ingress_blue_gate_inactive: 0
  ingress_blue_inside: 0
  ingress_blue_inside_active: 0
  ingress_blue_inside_inactive: 0
  ingress_eligible_checked: 1370
  ingress_events: 7
  ingress_recent_in_flight_used: 618
  ingress_red_gate: 221
  ingress_red_gate_active: 1
  ingress_red_gate_inactive: 220
  ingress_red_inside: 13
  ingress_red_inside_active: 0
  ingress_red_inside_inactive: 13
  processed_frames: 1681
  robot_blue_detections: 4291
  robot_motion_pixels: 63280187
  robot_red_detections: 5019
  robot_total_detections: 9310
```
