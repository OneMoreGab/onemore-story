# David & Goliath: the scene set, Valley of Elah (Desert role)

Since 2026-12-05 the set is no longer a sand desert. The 3D Valley of Elah stands up out of the colouring sheet: across
the back, lavender mountains and two grassy camp hills, with the army of Israel (blue soldiers, two blue banners) on the
left and the Philistines (red soldiers, two red banners, two red tents) on the right. Limestone ledges with grassy tops
and rounded boulders stand behind David and behind Goliath, a few grass tufts carry tiny yellow flowers, and at the
front left a little waterfall drops over a limestone ledge into a clear turquoise pool with the five smooth stones in it
(David picks them up in S06). The binding brief is `CONTRACT.md` §14 (supersedes §12 where they differ). The role keeps
its old name and file names (`desert.glb`, `dg_desert.py`, design.json `desert.*`) so every loader keeps working.

| What | Where |
|---|---|
| Script | `pipeline/dg_desert.py` (Blender, headless) |
| Model | `assets/david-goliath/model/desert.glb` |
| As-built metadata | `assets/david-goliath/model/desert_lines.json` |
| Previews | `assets/david-goliath/model/desert_preview_*.png` (`_brook` = the waterfall and pool) |
| UV-space ID render (work file) | `$DG_WORK/desert_id.png` + `desert_id.json` |
| Verify report (work file) | `$DG_WORK/desert_verify.json` |
| Shaders | `unity/.../Shaders/DGGround.shader` (ground), `DGWater.shader` (pool), `DGWaterfall.shader` (fall) |

## Commands

Run from the repo root. `$DG_WORK` defaults to `/tmp/dg_work`. The design comes first: the scene section of
`docs/david-goliath/design/make_design.py` (`build_desert`) writes `design.json desert`.

```
DG_WORK=/tmp/dgscene python3 docs/david-goliath/design/make_design.py --quick                # design.json, mocks, ground mask
blender -b --factory-startup --python pipeline/dg_desert.py -- all       # build + verify + preview (about 20 s)
python3 tools/make_dg_sheet.py                                           # the sheet (needs $DG_WORK/id_2x.png from dg_build)
```

`DG_DESERT_CLOSEUPS=1` adds close-ups to `$DG_WORK` (`close_pano`, `close_ledgesL`, `close_ledgeR`, `close_s06`).
The build is deterministic (random choices are seeded by piece id).

## Pieces (design.json `desert.pieces`)

| Group (UV mapping) | Pieces | Kind / how it is built |
|---|---|---|
| `pano` (scale 2.5, sheetY 1.000) | `mountains` | height field, smooth, 0.455 tall, a thin backdrop at z −1.405…−1.476 |
| | `hillIsrael`, `hillPhil` | height fields with a rounded, meandering front foot and a wobbling crest; front slope from z −0.98 to the crest at −1.32 |
| | `armyIsrael` (8), `armyPhil` (7) | one bevelled cut-out per army (bodies, helmets, round shields fused, 0.026 deep) on the hill crest, plus a domed head and a domed shield per soldier (`_relief`) and a thin spear each (`_spears`, constant wood UV) |
| | `tentPhil1-2` | A-frame tents with a recessed door (as §12) |
| | `bannerIsrael`, `bannerIsrael2`, `bannerPhil`, `bannerPhil2` | pole + skinned swallow-tail cloth, looping 2 s wave clip `<id>Wave` each |
| `fall` (scale **0.5**, sheetX 0.640, sheetY 0.365) | `fallLedge` | two limestone blocks at the front left (x −0.556…−0.434, z −0.078…+0.006, 0.082 tall) |
| | `fallGrass` | three tufts and two flowers on and beside the ledge |
| | `waterfall` | the water ribbon (see below) + empty `waterfallFoam` |
| `ledgeL1`, `ledgeL2` (scale 1) | `ledgeL1`, `ledgeL1Grass`, `ledgeL2`, `ledgeL2Grass` | stepped limestone blocks and boulders behind David (0.16 and 0.21 tall) |
| `ledgeR` (scale 1) | `ledgeR`, `ledgeRGrass` | the valley wall behind Goliath (0.19) |
| `rocksM`, `rockFR1`, `rockFR2` (scale 1) | boulders (+ tufts) | valley floor (0.073) and right of Goliath's feet (≤ 0.05, front zone) |
| ground (top-down) | `brook` = the pool, `fiveStones/stone1..5` | water film, rim, rim boulders; stones as §12.5 |

How the limestone is built: a *ledge* piece lists its blocks (`blocks[]`: outline, front, back, bevel, dome). Each block
is its outline extruded from front to back with a rounded bevel of 2–3 rings, so the big planes stay flat and the edges
are soft. The full outline sits at `front + bevel`, so the front orthographic silhouette equals the drawing (verify:
≤ 0.0005). Boulders (`dome` 1) have a three-ring bevel and a front cap that bulges toward the viewer. A *grass* piece lists
tufts (four pointed blades as thin prisms at their own depths, leaning back, plus a domed clump) and five-petal flowers
(thin prisms just in front of a tuft). Every part is oriented outward by its signed volume (Unity culls back faces).

## UV0 (the visible-print rule)

| Piece(s) | UV0 |
|---|---|
| every front piece | Front projection `u = x / scale + sheetX + 0.5`, `v = (h / scale + sheetY) / 1.227`, then **snapped into the part of the piece's own drawing that stays visible on the print** (its shapes minus every later shape of another piece, rasterised at 0.0008), inset 0.004; ledges 0.008, because a flat top samples one row next to the outline and the app's eraser fills an outline with the brightest neighbour. Mountains behind a hill, a hill under an army, a tent body around its door: all handled by this one rule. |
| tent door recess | the door shape only |
| grassy tops | a block's top band is its own `grass` region on the print; the flat top behind the front edge repeats that row (green top) |
| `armyX_spears`, banner poles | constant: Goliath's printed spear shaft (0.340, 0.4075) |
| `waterfall` | flow coordinates: u 0…1 across, v = distance along the flow × 10 (scrolling shader); no scan |
| `poolRim`, `poolBoulders` | constant: one clean limestone texel of `ledgeL1` (sheet −0.419, 0.612; `desert_lines.json uv.rimUV`). **Sheet role: keep detail lines away from this point.** |
| `stone1..5` | constant `desert.stoneUV` (David's sling stone), unchanged |
| `brook` | none (the ground has a hole; the real paper shows through) |

The printed water band on the waterfall ledge is part of `fallLedge`, so the ledge face behind the falling water wears
the child's blue. Front projection still repeats each texel along depth (a striped drawing makes stripes running back);
on the new set that only shows on the tops of the blocks.

## GLB contract (`desert.glb`)

```
desert                              (root, page origin, no transform)
├ mountains hillIsrael hillPhil
├ armyIsrael → armyIsrael_relief, armyIsrael_spears      (same for armyPhil)
├ tentPhil1 tentPhil2
├ bannerIsrael, bannerIsrael2, bannerPhil, bannerPhil2   (armature) → <id>_pole, <id>_cloth (skinned)
├ fallLedge fallGrass waterfall waterfallFoam (empty, scale 0.30)
├ ledgeL1 ledgeL1Grass ledgeL2 ledgeL2Grass ledgeR ledgeRGrass rocksM rocksMGrass rockFR1 rockFR1Grass rockFR2
├ brook (pool film, dg_water) → poolRim, poolBoulders
└ fiveStones → stone1..stone5
```

- Materials: `dg_page` (everything that wears the scan), `dg_water` (`brook`), `dg_waterfall` (`waterfall`). DGSetup
  binds DGPaperLit (`_BaseColor` limestone `#E3CB98`), DGWater (with `_RingCentre` taken from `waterfallFoam`) and
  DGWaterfall.
- Animations: `bannerIsraelWave`, `bannerIsrael2Wave`, `bannerPhilWave`, `bannerPhil2Wave` (DGDirector loops every clip
  of the GLB).
- Effects: the timeline cue `{t 0, waterfall_foam, at desert.waterfallFoam, dur 600}` foams at the foot of the fall for
  the whole story; `DGDirector.Fx` resolves `desert.<node>`.
- Triangles: **13,888 / 15,000**. By group: pano 7,376, ledgeL2 1,260, ledgeL1 1,210, ledgeR 1,062, fall 780,
  rocksM 488, brook (film + rim + boulders) 278 + 568, rockFR1 264, rockFR2 102, stones 500. Per mesh:
  `desert_lines.json tris`.

## The ground (DGGround, CONTRACT §14.4)

Same layer and mask as before (0 = ground, 128 = scan where painted, 255 = hole over the pool); unpainted paper now
turns into warm cream limestone slabs (soft Voronoi joints) with soft patches of grass instead of rippled sand. The same
formula runs in numpy (`make_design.ground_rgb`) for the demo ground `docs/david-goliath/design/ground-sand-demo.png`
(historic file name) and the Sheet role's textured renders.

## Verification (2026-12-05)

`verify`: every piece and `waterfallFoam` present, root untransformed, **13,888 triangles**, everything on the paper,
nothing above 0.010 in the stage band, front zone ≤ 0.06 except the waterfall group, heights within caps, 0 % of UVs
outside the visible drawing (99th-percentile error ≤ 0.0098 where nothing had to move: the tent door recess), front
silhouettes ≤ 0.0037, four wave clips, waterfall UV present. **PASS.** Sheet tool: SHEET PASS, print-vs-3D precision
≥ 0.996 for every piece, constant texels on clean colour. Unity 6000.3.27f1: DGSetup found every node, no shader or
compile error, DGPreview frames rendered.

Measured heights: mountains 0.455; hills 0.272 / 0.312; armies to 0.402 / 0.433 (spear tips); tents 0.410 / 0.404;
banner tips 0.426–0.503; ledges 0.159 / 0.209 / 0.190; tufts to 0.179; waterfall ledge 0.082, its tufts 0.099;
valley boulders 0.073; front-right boulders 0.050 / 0.034; pool rim boulders 0.022; stones 0.008.

## Known weak points

1. **Unpainted pieces are all one colour.** DGPaperLit shows `_BaseColor` (limestone) wherever the paper is white, so on
   an unpainted page the grass tops, hills and armies are cream too. A per-region default colour (vertex colour as the
   base) would need a DGPaperLit change (Integration).
2. **Flat block tops repeat one row of the drawing.** Where a top band is thin on the print, the top can show faint
   stripes; the 0.008 inset helps but does not remove it.
3. **The waterfall is small** (0.03 wide, 0.045 drop: about 5 × 8 mm on an A4 print). It reads in the phone view and
   in S06, but a child may not see the streaks from far. Its colour is fixed (shader), not the child's.
4. **The waterfall ledge's drawing is not at its 3D place**: it is printed in the left column at twice the size,
   because David's drawing fills the bottom-left corner of the sheet.
5. The armies are one fused cut-out per side, with domed heads and shields for relief; from very close they read as a
   row of figures, not individual soldiers.
