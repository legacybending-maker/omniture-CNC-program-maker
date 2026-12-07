# OmniTurn G4 — post-processor rules

Summarised from the OmniTurn Operator and Maintenance Manual (G4 control, 2023 and Sep 2026 editions, available from omniturn.com). Page refs are manual pages. Items marked **VERIFY** couldn't be read cleanly from the PDF text and need a check against the printed pages or on the machine. Items marked **CONFIRMED** were checked by a machinist against the printed manual.

## Target machine
The reference machine is a **Hardinge HLV-H toolroom lathe retrofitted with the OmniTurn G4 control and CNC package**, not a factory OmniTurn GT-75. The control and G-code dialect are the same, but the iron is different:
- Spindle on the OmniTurn VFD: 4000 rpm max. 5C collets, 1-1/16" round capacity.
- Travel: about 10" X and 9" Z (to be confirmed on the machine). The post warns when a program's moves span more than that. It can't do a true limit check, because where the travel sits relative to the part depends on the tool offsets.
- Control firmware is as shipped, about 5 years old and never updated. The June 2023 manual that came with the control is the reference. The Sep 2026 manual has the same "Codes Honored" list apart from M86 (vision system). Its G33 pages read cleanly and were used to fill in text that is garbled in the 2023 PDF. Where only the 2026 text documents a detail (e.g. `C` alone = 29°), the post avoids relying on it. Machine-specific limits live in `machine.toml` (see `examples/machine.toml`). Every program header names the machine it was posted for.

## File format
- Plain text, filename max 8 characters, extension .txt, .cnc, or none (2.8)
- Header comments: job name, description, units, modes, the machine name, and which omniturn-cam version wrote the program, e.g. `(OMNITURN CAM 0 2 0)` (issue #9). Comments may hold only letters, digits and spaces (2.6), so the version's dots become spaces. The version line is never cut to `max_comment`: a cut version would name the wrong release.
- Header block: `g90g72g94f300` (absolute, diameter mode, IPM, rapid feed) (2.6). X defaults to RADIUS mode (G73) unless G72 is given (2.10, 2.37)
- G70 inch is the default; G71 metric is modal and survives until G70 or power-off, so put G70/G71 at the start of every program (2.37). In G71 the F words are mm/min or mm/rev, so the "rapid" feed is F7620, not F300.
- Lowercase letters recommended to avoid O-vs-0 mistakes (2.6)
- NO N sequence numbers (2.6)
- NO commas anywhere in the program (2.6)
- Comments in parentheses, text only — no periods, commas or symbols; keep short; never inside a loop; `()` clears the displayed comment. Good place: on the tool call line, e.g. `t1(LH turn tool)` (2.6)
- G and M codes must be two digits: `g02` not `g2` (2.6)
- One M code per line; one one-shot G code per line; S and F can go on any line (2.6)
- Decimal-point programming; leading/trailing zeros optional. Diameter mode X resolution .0001 (2.6). Metric display is four-place (2.37)
- Block skip: `/` at the start of a line (2.6)
- A word is a letter and its number (2.6). Lint refuses (issue #36), as following from that rather than from a separate manual rule: characters that aren't part of any word (`;`, a degree sign), anything that isn't ASCII, a number that can't be read (`x1.2.3`, `x-`), a letter that needs a number but has none (`x`, `g`, `t`...), and a negative F or S. Bare letters the manual itself uses stay legal: `P` at the end of a move (2.11, 2.30), `O` and `C` in a G33 (2.23–2.29), `RF`, `LF`, `LS`. Before this, the readers skipped what they couldn't match, so a typo could be ignored by the backplot and the post's handoff reader while the control read something else.

## Modal vs one-shot (2.6)
- Modal: all M codes, G10 G70 G71 G72 G73 G76 G77 G90 G91 G94 G95 G96 G97
- One-shot: G02 G03 G04 G33 G34 G81 G83 G92

## Axes and arc direction (2.5, 2.16–2.19)
- X: up (or away on attachments) is minus, down/toward operator is plus
- Z: toward spindle is minus
- **Arc direction (CONFIRMED):** the manual's I/K examples fix it, and the p2.43 drawing shows a raised bead that matches. A convex face-to-OD corner from X.2 Z0 to X.5 Z-.15 with centre at X.2 Z-.15 is `G02X.5Z-.15I0K-.15`; on a print (face right, X+ up) that arc runs counter-clockwise. So **print-CCW = G02, print-CW = G03**, consistent with the OmniTurn's X+ pointing down. omniturn-cam stores arcs in print terms and maps them in `MachineConfig.arc_codes`. Still worth one look on the F4 Verify screen.
- I and K are incremental from the arc START to the centre; I is a radial distance even in G72 diameter mode (2.19 G03 example: X.2→X.4 with I.1).
- `arc_format` in machine.toml picks R or I/K output. The post writes R arcs as the minor (≤ 180°) arc. The backplot (and so the travel check) reads both formats back (issue #36): R as that minor arc; I/K around centre = start + (K, I), drawn exactly round the written centre, any sweep. An I/K arc needs both I and K (`I0`/`K0` for a zero offset); the manual's examples always write both, and whether the control treats a missing one as 0 isn't stated (**VERIFY**), so the backplot doesn't assume it. A negative R isn't drawn (the manual doesn't say what it means, **VERIFY**).
- Reading an arc back allows for rounding: numbers written to *d* decimals can each be off by half a step, so an R arc's chord may exceed 2R, or an I/K centre may sit unequal distances from the two ends, by the sum of those half-steps (worked out in `backplot._arc`). Anything beyond that is an arc that can't exist and is refused. The shape itself is checked at full precision before any code is written (`Profile.issues`), so this allowance only ever covers the post's own rounding, never a bad shape.

## Tool calls (2.9)
- Two blocks: `tN` (1–32), then a line with BOTH X and Z. Call to a safe Z first, then approach.

## Feeds and speeds (2.11–2.12, 2.51–2.52)
- G94 = IPM (F300 = rapid, also max feed). G95 = IPR (max feed limited to 300 IPM equivalent)
- G00 switches to rapid; G01 returns to the last-programmed feed; `G95Fn` on a move also switches from rapid to feed
- M03Sn / M04Sn spindle, M05 stop. G97 RPM (default), G96Sn CSS with G76Sn min / G77Sn max. Turn CSS on after positioning for the cut and back to G97 after (2.52)
- **CSS line order.** The post writes `g96s..`, then `g76s..` (if a minimum is set), then `g77s..`: the order of the manual's own example on p2.52 (`G96S250`, `G76S500`, `G77S2500`). The manual doesn't say whether the order matters or whether G76/G77 may come before G96. Whether the control briefly runs unclamped between the G96 and G77 lines is **VERIFY**; the post keeps the manual's order until that's checked (docs/machine-verification.md, test 3), and `tests/test_machine_safety.py` pins it.
- Adding P to the end of a move starts it in sync with the spindle (2.11, 2.30), e.g. `g95f.05z-.5p`. Used for die heads
- G04Fn dwell in seconds, minimum .1 (2.20). The manual's tapping example feeds out after a dwell without restating F; omniturn-cam restates it anyway. Never use a dwell for loading or unloading (manual: unsafe).

## Geometry helpers
- Auto chamfer/radius on line-to-line corners: `C` or `R` with the absolute size on the move to the theoretical sharp corner. Lines only, not arcs (2.14)
- Tool nose radius comp: G41/G42/G40, radius value stored in secondary offset `Dn`; turn on with a move carrying Dn; lead off the part by more than 2× TNR before G40 (2.31–2.36). Manual's OD example cutting toward the chuck uses G41.
- Comp rules from the bullet list on p2.31–2.32 (Stage 5, issue #40). That list is set in an embedded font that the PDF text copy garbles; it was decoded for this issue. **Check the wording against the printed p2.31–2.32** before marking it CONFIRMED:
  - G41/G42 goes on a line by itself, before a linear move; the D word goes on the linear move after it (2.31).
  - G40 goes on a line by itself after the move that clears the work; the move off the work must be larger than the nose radius (2.31). The p2.36 example comments that comp turns off "on the Z2 move", the move before the G40.
  - Comp must be off before it is turned on again; to go from right to left you need a move off the part in between (2.31). Tool changes turn comp off (2.32).
  - **Lead-in:** when comp is turned on or off, the tool must be off the part by "no less than the size of the radius" (2.32). The finish operation refuses a D-word move shorter than the nose radius (`finish.validate_machine`; the move is in Z alone, approach Z to the shape's start). This is a necessary condition, not proof: material the shape doesn't describe isn't modelled. The p2.36 example leads in .05 with a .015 radius. OD and ID use the same rule; the manual doesn't distinguish them.
  - **Lead-off:** "The clearance move off the part must be ... at least twice the TNR value" (2.32). The post leads off 3× the nose radius (6× on diameter), at least .01 in / .25 mm radial, as before.
- **ID lead-off and the centreline.** An ID finish leads off toward the centre, and in a bore smaller than the lead-off it now stops at X0 instead of crossing (with a warning). This is geometry, not a control rule: in a round hole the clearance from the wall is greatest at the centre and shrinks again past it. With comp on, a bore under 4× the nose radius in diameter can't give the 2× clearance at all, so the post refuses (`finish.validate`). A shape that ends on the centreline itself is left alone (like Face, which runs just past centre on purpose). Negative X is not refused in general.
- Secondary offsets `Dn` = operator-adjustable corrections added to moves (2.59)

## Canned cycles (the controller does the roughing)
- G75 `G75InUnFnPn` box contour roughing (2.41–2.45): straight passes parallel to Z, depth ≤ I per side. **U = material left per side** after roughing (CONFIRMED). Area bounded by lines through the start point and the contour A→B. Tool returns to start.
- G78 `G78UnFnPn` rough contour (2.46–2.47): passes follow the contour. **U = stock left over the entire contour** for finishing (CONFIRMED).
- Contour follows the cycle line ending in `RF` on its own line, or lives in a subroutine called with Pn
- TNR comp cannot be active during roughing cycles; the comp'd finish pass must be written inline, not in the subroutine
- Contour start A and end B must be in the same quadrant relative to the cycle start S, or the control errors (2.42)
- G74 `G74XnZnInUnFn` box roughing, rectangular (2.38–2.40). X/Z = corner of the box, I = depth per side. **U is ignored but must be present** (CONFIRMED). Leave finish stock by adjusting X and Z themselves.
- G81 `G81ZnFn` drill: feed to Z, rapid back to start (2.48)
- G83 `G83ZnKnFnRnCnLn` peck: K peck depth, R rapid-out plane, C clearance on return, L retract feed (2.49–2.50). Example `G83Z-.5K.1F.003R.5C.05L300`
- G33 threading `G33XnZnInKnAnCnPO` (2.23–2.29, CONFIRMED from the printed pages):
  - X = finished diameter (OD: minor; ID: major), Z = end of thread
  - I = depth of the FIRST pass, 2× depth of cut in diameter mode. The control keeps the material removed per pass constant, so passes ≈ (total depth / I)². Start X = major − I (OD), so the first pass is a full I
  - K = lead. Multi-start: K = lead × starts, one G33 per start, each start's Z offset by the pitch (2.28)
  - A = taper, X travel over the whole Z travel including the run-up; the start X must be corrected for the taper (2.29)
  - C = angle infeed; `c` alone = 29° (2026 manual), `c27` = 27°, range 0–30°. The post always writes the angle explicitly
  - P = keep moving forward in Z while pulling out (no undercut); overshoots Z by as much as the X retract
  - O = single pass at finished depth; pulls out to 3×I. To re-pick a thread: part not moved in the collet, same start X and Z, same spindle speed, same P/C
  - Retracts between passes to start + 2×I (2.24: "back away from the starting position plus two times the amount of I"); returns to the start point at the end. For an ID thread the manual doesn't show which way that is (**VERIFY**). If it is toward the centre and start − 2×I would pass X0, the post warns: it's the control's own move, so the post can't change it.
  - The post's own ID clearance X (where the tool waits between starts and leaves from) is two first passes inside the smaller of the start X and the minor diameter. In a small bore that can come out negative; it now stops at X0, with a warning (same reasoning as the ID lead-off above). `thread.thread_clear_x`
  - Start at least .1" in front of the thread so the slide is up to speed (the ball screw needs about ½ rev); rpm × K must stay under 300 ipm
- "Do-it-yourself" threading / thread milling: `p` alone at the end of any move starts it in sync with the spindle, e.g. `z-.25p` (2.30, CONFIRMED)

## Taps and dies
- G84, G86 and G89 are **not** in the G4 "Codes Honored" list (p2.1–2.2), CONFIRMED on the machine: tapping and die cycles are written out long-hand. The manual's tapping method (p2.58) uses ordinary moves and needs a floating or self-releasing holder: `g95f(pitch × .95)z(depth)` → `m04` → `g04f(dwell)` → feed out → `m03`. omniturn-cam uses this for taps, solid die holders and acorn dies.
- Releasing die heads (geometric): feed at the pitch, spindle-synced (P), to the trip point → short dwell → rapid out → `m05` → `m09` → `m01` so the operator can reset the head. M01 only stops if optional stop is switched ON at the control ("O" in Automatic mode, p2.53); use M00 if the stop must always happen.
- **Coolant at operator stops (Stage 5).** M00 "does not cancel active M functions" (Codes Honored list, p2.53), so coolant kept running while the operator reached in. Axial pass now writes `m09` before its stop (*Coolant off for the stop*, on by default, independent of *Stop spindle for the stop*). The post records the M09, so the next operation that uses coolant writes `m08` again. With optional stop OFF the M01 is skipped but the M05/M09 still run; the next tool restarts both. Whether coolant really keeps running through an M00/M01 on this control: **VERIFY** (docs/machine-verification.md, test 9).

## Subroutines (2.55; "Using External Sub-routines", Dec 2024)
- `}n` begins subroutine n and `m99` ends it, each alone on its line. `m98Pn` calls it. Subroutines go after M30, and each number may be defined only once.
- A comment may follow on the `}n` line, e.g. `}1 (LOADER)`: comments may sit on any line (2.6), and lint has always read it as subroutine 1. Since issue #36 every reader (lint, the backplot, the include-file reader, the handoff analyser) uses the same function, `gcode.subroutine_start`, so they agree. Whether the control itself accepts a comment there isn't shown in the manual's examples (**VERIFY**); the post never writes one.
- Subroutine numbers are compared as numbers: `}01` is subroutine 1 and `m98p01` calls it. omniturn-cam never writes a leading zero, and lint warns about one, because the manual only shows `}n` (**VERIFY** what the control does with `}01`). Treating them as equal is the safe side: the post won't number a contour onto `}01`, and two subroutines that might be the same number are reported as a duplicate.
- Lint errors: a subroutine that starts before the previous one's `m99`, and one that never ends. A bare `m99` with no subroutine open is a warning: what it does in the main program isn't in the manual (**VERIFY**), and the post never writes one.
- **Subroutine 1 is special:** `M95` jumps to subroutine 1 when loader input HDR112 is shorted. M97InCnPn (PLC option) jumps conditionally to any subroutine.
- Shops keep reusable subroutine files (ZipLoader / bar-load routines), usually numbered from 1, and paste them below M30 with the control's editor (Alt-E, "Paste From"). omniturn-cam can copy such a file in itself (job setting `include_subs`). Its own contour subroutines are numbered past any number the file uses, starting at `first_sub` in machine.toml.
- If a subroutine file will be pasted on the control instead, set `first_sub` above its numbers so they don't clash. The linter flags duplicate subroutine numbers, and M95 with no subroutine 1.
- Pattern used by omniturn-cam: each finish contour in its own subroutine, called from G75/G78.

## Handing control to code the post didn't write
Raw program lines and Call subroutine (M98) run code the post didn't generate. The post keeps a record of every mode it relies on and of the slide position (`post/state.py`, `MachineState`), and each entry can be **unknown**. The contract (issue #27):

1. **Before the handoff** the post rapids to the tool-change Z, in Z alone, only if it knows where the slide is. From an unknown position it doesn't move.
2. **After it**, the post forgets everything the code could have changed. `post/external.py` reads the lines (and, for M98, the subroutine itself when it is in the job's include file, following any M98 inside it) and lists what each word can affect. It only ever *forgets*: it never works out a new value, a new position or where the slide ended up. Any word it can't account for makes it forget everything. The tool, spindle, rpm, coolant, F and G00/G01 are forgotten after every handoff whatever the code says (cheap to restate; spindle and coolant are physical outputs a loader routine or the operator commonly changes).
3. **The slide is never moved from an unknown position.** If the code can move the slide (any X/Z/U/I/K/R/C/A/O/L/P word, a move or cycle G code, a T or D word, an M98 the post can't read, a stop, a jump, anything unrecognised), the next automatic move is refused with a `PostError` that names the operation. The end-of-program retract is skipped (with a warning) instead of guessed.
4. **Operator declaration.** Raw code and Call subroutine have *Slide position afterwards* (`ends_at`): `check` (default: nothing declared, nothing assumed) or `tool_change_z` (the operator declares the code always finishes with the slide back at the tool-change Z, clear of the work). With the declaration the post calls the next tool from there, the same precondition as every tool change, and warns every time it relies on it. It's never a default, and a value other than these two is refused.
5. **The next operation re-establishes what it needs**, writing a mode only when the post doesn't *know* it's already set:
   - G40, G70/G71, G90 and G72 before the tool call line (the line after it must be the X/Z move, p2.9). Same lines as the header. A G41/G42 left by external code is cancelled with G40 at the tool-change Z; nothing the post writes leaves comp on between operations.
   - G97 before the spindle S word (in G96, S is a surface speed, p2.52); CSS operations then switch to G96 themselves.
   - M03/M04 with S, and M08 *or* M09: coolant is on, off or unknown, so both directions are written when it's unknown.
   - G95 before G81/G83 and before any feed (the F is per rev only in G95, p2.11).
6. **Program start.** Every program starts with position, spindle, coolant and tool unknown, and the modes the header sets known. The operator starts the program with the slide clear at the tool-change position; the first tool call's X/Z approach relies on that, as it always has. Coolant is unknown at the start (the last program may have ended with M02, which leaves M functions on), so a first operation without coolant writes M09.

Codes `post/external.py` treats as changing nothing the post tracks: M10/M11 and M40–M59 (loader), M91–M94 (input waits), M32/M33/M38 and M60–M65 (PLC outputs) (2.54–2.56); M84/M85 (override lock, 2.56); M12/M13 (collet, "Program end" below; page **VERIFY**); G76/G77 (CSS limits, not tracked; see below). LSn/LF loop markers and block-skip lines are read like any other line: whether a line runs once, ten times or not at all, "may change X" is the same.

**VERIFY** (couldn't be confirmed in the manual; the post takes the cautious side):
- Whether the G4 lets the operator jog or use MDI during M00/M01. The reader treats a stop in external code as "anything may have changed". The post's own M00/M01 (die-head reset, Axial pass *Stop after*) still assumes the slide isn't moved during the stop (issue #28).
- Whether G40 removes the offset on the next move (as the lead-off rule on 2.32 implies). The post only cancels unknown comp at the tool-change Z, where that move is in free air.
- The G00/G01 modal after a canned cycle (G74/G75/G78/G81/G83/G33). Treated as unknown, so the next move states G00 or G01.
- Whether G76/G77 limits persist between operations. Not tracked: a CSS operation with no min rpm could inherit a G76 from raw code (issue #29).
- Whether a D word (2.59) stays in effect after the move that carries it. Not tracked; a D word in external code makes the post forget comp and the position (issue #29).

## Input limits the post enforces (issue #32)
Checked before any code is written (docs/ARCHITECTURE.md, "Validation"). Only limits the manual states, or that follow from what a word means, are enforced; the rest is left to the operator.
- **Feed range (2.51, 2.11):** slowest .00005 in/min or in/rev (metric: the same converted, .00127 mm), fastest 300 ipm. In G95 the fastest feed per rev is 300 ipm ÷ rpm ("at 4000 rpm the fastest G95 setting is F.075", 2.11). At a fixed rpm a feed over that is refused; under CSS, where the rpm depends on the diameter, it's a warning. The peck retract feed L (an ipm value) must not exceed `rapid_feed`. A feed that would round to `f0` at `feed_decimals` is refused.
- **`rapid_feed` in machine.toml** can't exceed 300 ipm / 7620 mm/min (2.11).
- **Tool numbers** T1–T32 (2.9). **Secondary offsets** D1–D32 (5.16); D0 turns the correction off (2.62), so it can't be a station's nose-radius offset.
- **G33** lead, first pass I and starts must be positive; infeed angle 0–30° (2.24); fixed rpm only; rpm × K ≤ `rapid_feed` (2.23); the start X must be on the uncut side of the finished X; a taper needs a start X (2.29). The post adds the run-up in +Z, so Z end must be below the start Z, for OD and ID. A run-up under .1 in / 2.5 mm is a warning (2.23).
- **G81/G83** feed toward the chuck from the start and rapid back (2.48–2.50): depth below the start Z, R above the depth, K > 0, C ≥ 0 (a negative C would rapid into uncut metal).
- **G74/G75/G78:** I > 0 (2.39, 2.41); G75/G78 U ≥ 0 (stock left); G74's start must differ from its corner in X and Z or there is no box.
- **C/R corners (2.14–2.15):** only between two lines (already a rule); now also > 0, a real corner (not collinear, not doubling back), and small enough for the lines: a chamfer uses its size along each line, a radius r / tan(angle/2); two corners sharing a line must fit together. Lengths are true lengths, so a step in X is half the X difference (X is a diameter).
- **CSS (2.52):** G76 min ≤ G77 max (op or machine). A G77 over the machine's `max_rpm` is a warning.
- **Decimals (G4 Diagnostics sheet):** `decimals` at least 4 inch / 3 metric, since the axes resolve .0001 in on diameter. **VERIFY:** how many decimal places the control reads; no upper limit is enforced.
- Not enforced on purpose: the sign of any X or Z, the direction of radial and axial passes (ID grooves feed out, back-boring feeds toward the face), rpm over `max_rpm` (a warning, as before: the control caps it at its own parameter).

## Loader, input and override codes (2.54–2.56)
- M91/M92 wait for HDR111 open/shorted, M93/M94 wait for HDR110 open/shorted. M10/M11 and M40–M59 are loader functions. M32/M33/M38, M60–M65 are PLC outputs.
- M84 locks the feed and spindle overrides at 100%; M85 unlocks them, and so do M30, M02 and any tool call. omniturn-cam brackets G33 with M84/M85 by default, so the spindle override can't change the rpm between passes.
- LSn / LF loop start/finish (2.20–2.21). No comments inside loops.

## Files on the control (External Sub-routines sheet)
- The control runs DOS. The USB stick is `D:`, programs live in `C:\PROGRAMS`, and saved subroutine files can go in `C:\RUNFILES`. File names are 8 characters. omniturn-cam writes CRLF line endings.

## Reading programs back (backplot.py, issue #36)
`post()` lints every program, then reads it back with the backplot interpreter for the travel check (lint first, so a malformed program gets lint's message rather than reaching the reader). `omniturn-cam plot` and F5 use the same reader. It never guesses:
- A move is drawn only from a position the program has given; the first X and Z just set it. In a G75/G78 contour subroutine, lines with no X or Z (an `m10`, a G code alone) are passed over, and the contour starts at the first line that gives both X and Z. A contour whose first move gives only one, or starts with an arc, is refused.
- Lines it can't read (see "File format"), malformed `}` lines, duplicate, unclosed or overlapping subroutines, a G75/G78 calling a subroutine that isn't there, and impossible arcs are `ProgramError`s with the line number. The post refuses the program; `plot` exits with an error.
- Legal code it can't follow (an X/Z move while G91 incremental or G73 radius mode is in effect, a negative R) is `UnsupportedProgram`. The travel check then warns "travel not checked" and the program is still made: the check is advisory, and these only come from raw code the operator wrote.
- M98 calls aren't followed in the drawing (the handoff analyser reads them for modal state).

## Resolution (G4 Diagnostics sheet)
- Axis encoders: 4000 counts per .2" of travel = .00005" per count, so .0001" on diameter. That matches the 4-place diameter output.
- Spindle encoder: 4000 counts per rev plus a marker. Everything per-rev (G95, G33, G83) depends on it. Ctrl-S in Jog mode checks it.

## Program start: the safe-start block (Stage 5)
The header writes `g40`, `g70`/`g71`, `g90g72g94g97f300` (or the metric rapid): comp cancelled, units, absolute, diameter, feed per minute, rpm mode, rapid feed. That is every mode the post relies on before the first tool call. It doesn't write M05 or M09, on purpose:
- A program can start right after one that ended with M02, which leaves the spindle and coolant on (2.58). Bar-feed and loader work uses that to keep the spindle running between parts; a stop and restart every cycle would change that workflow without the operator asking.
- The first operation writes its spindle (`m03s..`/`m04s..`) and coolant (`m08` *or* `m09`, since both are unknown at the start) before its first feed move. So nothing cuts in an unknown spindle or coolant state; only the tool call and the approach in free air happen first.
- A considered alternative block, `g40` / `g70` / `g90g72g94g97f300` / `m05` / `m09`, is **not** used. If Jeff wants it for this shop's workflow it's a one-line change, but it needs his decision and test 2 in docs/machine-verification.md first.
- **VERIFY:** whether the G4 resets any modes at cycle start or after Esc (Esc "will turn off M functions", p4.15). The post assumes nothing either way. `tests/test_machine_safety.py` pins the header so a change has to be argued for.

## Stock length and tool clearance (warnings only, Stage 5)
F1's *Length out of collet* (`Stock.length`) is now used. After the program is written, the travel check reads it back and warns when any tool's programmed Z reaches the collet face (`OmniTurnPost.check_stock_length`):
- **Known:** every programmed Z per tool, including canned cycles and contour subroutines (the backplot reads them).
- **Assumed:** the bar end is at Z0, or in front of it by the largest Face operation stock; the collet face is *length* behind the bar end. Each warning prints both.
- **Not modelled:** tool holders and boring bar shanks, the drill point, which side of a grooving or cutoff blade is its reference edge, tool offsets. A blade with a `width` gets a conditional warning ("if Z is the face-side edge..."). A program can pass and still hit, so this is never an error and never a collision check.
- Blank length: no check, no warning. Future work, if it's wanted: a tool/stock envelope model (holder length and diameter per tool, blade reference edge, collet nose diameter) as separate optional fields. Not built here.

## Operation exit contract
Every built-in operation ends where a Z-alone retract to the tool-change Z is in free air, with comp off (G40) and rpm mode (G97). The table and the reasons are in docs/ARCHITECTURE.md (invariant 8); `tests/test_machine_safety.py` checks each registered operation against it.

## Program end
- M30 ends and cancels active M functions; M02 ends without cancelling; M00 program stop, which "does not cancel active M functions" (Codes Honored list, 2.53)
- Collet: M12 clamp, M13 unclamp. Coolant M08/M09
