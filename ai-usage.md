# AI usage

## Model

Claude Opus 5.5 (Anthropic), working through Claude Code. It did all of the following, in one working session
directed by the repository owner:

- extracting and rendering the CAD (later sessions, also Claude Opus 5.5, added tabs, including Calibration);
- reading the AFC source and config to build the sequence;
- the heat model;
- writing the page, the scripts and these docs.

## Constraints

- **The owner directed the work and made the decisions:**
  - what to show and what the page is for;
  - the corrections to the mechanism, including that the blade inserts are real, the PTFE liner and its chamfer, the
    preloaded and bent cutter spring, and which parts move;
  - the licensing split;
  - the parts left out of the drawing.
- **Downloads:** the AI downloaded third-party CAD only with the owner's approval per file. It did not use the
  toolhead board vendor's unlicensed model; it used Voron's GPL-3.0 reference board instead.
- **Printer changes:** the AI could not change the modeled printer without the owner's go-ahead.
- **Content:** no personal data, network addresses or local paths are in the repository.

## Checks

- **The sequence:** every extruder move was traced in AFC v1.2.0-5's Python source (`TOOL_UNLOAD`,
  `unload_sequence`) and its `AFC_CUT` macro, and in the printer's config, which was compared with its backup. The
  slicer's toolchange retract was checked against a real multi-color G-code file.
- **Geometry:** measured from the CAD meshes. The measurements include:
  - bores along the filament path;
  - the heatsink step where the PTFE liner seats;
  - gear tip and root radii;
  - the cutter-arm pivot and pin contact;
  - the spring pockets;
  - the mounting holes used to place the board, which match to 0.02 mm.
- **Liner length:** from the FilamATrix cutting jig list.
- **Variants:**
  - All 45 body and hotend combinations were rendered by the same pipeline; four were spot-checked as still images.
  - Every hotend was simulated headless with the dual-switch and no-switch bodies.
  - The FilamATrix 2.5 bodies were placed by a best fit against Voron's CW2.5 bodies (median 0.23 mm; the difference is
    the cutter slot).
  - Hotend heat zones come from part positions. Where the CAD has a hotend as one solid, they are estimated, and the page
    says so.
- **Buffer:** the TurtleNeck PTFE layout is inferred from the CAD bores. The fixed tube end is chosen so it stays inside
  the slide over the full 30 mm travel. The switch trigger points (2.5 mm before each stop, 25 mm apart) are from the
  TurtleNeck README.
- **BoxTurtle hub/buffer combo:** which parts move came from the owner: the hub is fixed; the outlet block, its barrels
  and trigger slide; the PTFE wear tube, its retainer ring and the bushings stay in the hub. The 10 mm travel is the
  owner's figure and matches the trigger moving from one switch to the other in the CAD. The trigger points (2 mm from
  each stop) are an estimate. Both end positions were composited and checked as still images.
- **Load, jam and spool timelines:** every move was traced in AFC v1.2.0-5's source (`TOOL_LOAD` and `load_sequence`,
  `AFC_buffer.py`'s fault check and multipliers, `prep_load`, `prep_post_load`, `eject_lane`, `unload_sequence`) by a
  separate AI agent, with file and line references, and its report was checked against the source where the page
  depends on it. Shipped template values are used where they differ from code defaults, and the page says which. Every
  tab was run headless for every body and buffer, and played in a browser.
- **Hubs:** the load-only hub's body in the STEP release has no filament channels, so Armored Turtle's printable STL is
  used instead (same size; it is turned 180° to match and placed by its bounding box). The channel centerlines are traced
  from a cross-section of each hub body; PTFE in the inlets and outlet is inferred and runs on each inlet socket's axis
  to its floor. The load-only hub's sockets were checked against the combo's by fitting their walls in the mesh: same
  directions within about 1 degree, different positions, so the combo's ECAS04 collets are moved onto them. The
  combo's barrel springs are drawn by the page (turns, diameter and free length measured from the CAD), compressed
  between the barrel head and the washer as the outlet block moves. Which parts move, the 10 mm travel,
  the choice of hubs and the hub sensor bearing being lifted by the filament came from the owner; the lift (2.38 mm on the
  combo, 2.48 mm on the load-only hub) is measured from the CAD.
- **PTFE and fittings:** every fitting is set coaxial with the socket it rides in. Each socket and the PTFE counterbore
  behind it are fitted as one axis from a section of the body (or, where the mesh does not slice cleanly, by ray casting
  along the axis), and the collets' own axes are fitted from their cylindrical faces; the hubs' own collets were within
  about 1 degree of their sockets. Tubes are inserted to the shoulder past the fitting (the owner's rule), except the
  TurtleNeck's inlet tube, which reaches into the slide to just short of its bevel with the neck closed (also the owner's).
  Chamfers follow the BoxTurtle build guide's PTFE table (extruder-to-hub and hub-to-TurtleNeck tubes, both ends).
- **Lanes:** a separate AI agent surveyed one lane of each BoxTurtle version in the CAD (filament path, which switch is
  prep and which is load, gear trains, section planes), and a second one built the lane renderer from that survey.
  Their geometry was checked by compositing every layer at its empty and loaded positions against the full render.
  Inferred: the v1.1 spooler-to-extruder tube (not in the v1.1 CAD; a smooth curve between the fittings) and the
  extruder-to-hub tube lengths (171 mm outer lanes, 101 mm inner, from the BoxTurtle build guide). The prep switch is SPDT, so which state change reads as triggered is set by its wiring (NO or NC)
  and the config, not by the mechanism (the owner, issue #47).
- **tool_stn cutaways** (`tools/tool_stn_cutaways.py`, `tools/guidler_stop.py`): written by Claude Opus 5.5 for the AFC
  documentation, with an AI agent doing the drawing. The owner set what each panel shows, the "verge of extruding"
  definition (confirmed by AFC's developers) and the rule that a setup's missing sensors are not drawn. The script
  asserts the labeling rules (no label over a part section, the filament, another label or a leader line) before it
  writes. The predicted values were tested on the owner's printer; both switch setups measured 1.5 mm longer and
  ramming about 5 mm longer, and the images say so in a footnote.
- **v1.0 hub:** taken from the `BT-1.0` release's assembly and moved into the v1.1 hubs' frame by a rigid fit of the
  hardware the two share (bearing, switch body and levers, screw): residuals under 0.001 mm. Its own ECAS04 collets give
  its socket axes. They also agree with the socket position fitted for the load-only hub to 0.34 mm.
- **Rendering:** every layer was composited at rest and compared with the full render. Visual problems the owner
  reported were fixed and checked again, among them a rotating part that should not rotate, holes in a layer, and the
  spring's shape.
- **Printed-part colors:** the defaults are the green and gold of Armored Turtle's documentation theme
  (`docs/stylesheets/extra.css` in AT-Documentation); AT publishes no official part colors, so this is the owner's "AT
  green/gold" taken from the closest published source. The recolor masks come from the same pipeline run with `MASK=1`,
  so they match each image's crop exactly; recolored drawings were compared with the default ones in a browser.
- **Calibration tab:** the routines were read in AFC's DEV branch (`AFC_functions.py`: `CALIBRATE_AFC`,
  `AFC_TOOLHEAD_CALIBRATION`, `AFC_TOOL_STN_CALIBRATION`, `AFC_TOOL_STN_UNLOAD_CALIBRATION`, `AFC_CUTTER_CALIBRATION`;
  `AFC_BoxTurtle.py`: `calibrate_lane`, `calibrate_bowden`, `calibrate_hub`; `AFC.py`: `load_sequence` with
  `load_to_gears`; `AFC_CUT`), and compared with v1.2.0-5 to say what DEV changed. Every routine was run headless for
  every body and hub, checking the narration for missing values; the other tabs were rerun the same way. The cutter
  routine was checked press by press against the blade position. A first version took the blade as free once the
  formerly liquid plastic was above it; checking the model showed 1.1 to 1.5 mm of cold plastic still at the blade, so
  the routine now states its assumption (the melt stays in the hotend) instead. The owner's PR #929 (buffer multiplier
  from the live switch state) is reflected in the Toolhead load tab's last step.
- **Page:** the script was syntax-checked, and the heat model was run headless (`tools/sweep/`) to confirm the
  numbers in the README. The page was loaded in a browser to check for console errors.

## Known limits

- The heat model's wall temperatures and time constant are estimates and have not been validated against
  measurements.
- Melt behavior is a simple volume-keeping stretch rule.
- Head travel times are estimates.
- Some vendor geometry was identified by shape, not by name.
- The Calibration tab follows AFC's DEV branch as of 2026-11-27, which can change before a release. Its press counts
  assume a person who presses the coarse button until something happens, backs up once and goes on in fine steps; the
  1.5 s between presses is an estimate. The cutter routine rests on the stated melt assumption.
- The jam timeline uses a steady 2.5 mm/s print rate; the spool timeline's prep-to-load distance and the no-switch load's
  gap at the gears are examples, marked as such on the page.
