# David & Goliath — effects

Owner: Effects role (CONTRACT §1). Code: `unity/Assets/DoodLive/DavidGoliath/Fx/`. Read with
[CONTRACT.md](CONTRACT.md) §8, [STORYBOARD.md](STORYBOARD.md) and `assets/david-goliath/timeline.json`.

![contact sheet](../../unity/Assets/DoodLive/DavidGoliath/Fx/Preview~/fx_contact.png)

*Contact sheet: each row is one effect at 8 / 25 / 45 / 65 / 85 % of its duration, rendered from the real C# effect
code (see "How it was verified"). The paper background, the 0.1 art-unit grid, and the blue (David, 0.30) and brown
(Goliath, 0.80) bars are scale references only. The atlas is in
[`Preview~/atlas.png`](../../unity/Assets/DoodLive/DavidGoliath/Fx/Preview~/atlas.png).*

## Look (2026-12-05 redesign)

Target: the owner-approved design sheet (Hours `附件/onestoryalive-设计图/2026-12-05/特效设计-12种.png`) and the
storyboard frames `分镜v3/S01–S11.png`. Effects are **soft cartoon shapes**, not crayon and not realistic particles:
rounded lobed clouds, smiling stars, glossy drops, glowing gold rims and ribbons, no pencil outline and no wax grain.
The new shapes live in a second band of the atlas (`DGFxPaintToon.cs`, rows 1024–1791); the old crayon cells (rows
0–1023) are unchanged because the other story packs still draw with them.

Light effects are drawn twice: an alpha-blended gold body (so they read on the pale sand and sky) and a thin additive
warm-white core (so they glow). Rules for ages 4–9 stay: no red on impacts, one soft flash at most (35 %), and nothing
covers David's face (faith_glow columns on the camera side stop below his chest; motes in front of his face drop to 10 %).

Comparison sheets (editor renders vs the design sheet and storyboard) are in Hours
`30-项目/onestoryalive-跨平台架构/19-无人值守重做-2026-12-05/img/fx/`.

## Effect table

Times are from `timeline.json`. Sizes are in art-width units (1.0 = art width; David 0.30 tall, Goliath 0.80). "Follow"
means the effect tracks the bone every frame; otherwise it stays where it started. Cells are `DGFxPaint` ids.

| design name | id | timeline t (s) @ bone, dur | look now | cells | follow / shake |
|---|---|---|---|---|---|
| DUST PUFF | `dust_puff` | 1.3 footL, 2.4 footR, 3.5 footL · 0.6 | 7 cream lobed clouds roll out low from the foot (0.04 → 0.11), plus 6 sand grains | Cloud, PebbleSoft | stays · shake 0.004 / 0.25 s |
| GROUND SHAKE (new id) | `ground_shake` | 1.3 / 2.4 / 3.5 (with dust_puff), 71.2 / 72.2 / 73.2 (charge), 77.7 @ goliath.hips · 0.8 (step) or 1.6 (landing: 2× wide, more pebbles) | pressed-sand dent, two turning dust-swirl rings, a cream shock ring, 4–8 small clouds on the ring, 7–12 pebbles that hop once | SoftDot, Swirl, SoftRing, Cloud, PebbleSoft | stays · shake 0.006 / 0.3 s |
| MEMORY BUBBLE | `memory_lion_bear` | 41.0 @ david.head · 3.8 | cream cloud bubble 0.30 × 0.15 with a glowing warm-gold rim, **beside his head on the screen-left** (just above it, face clear), 3 glossy gold bubbles leading to it, warm glow behind, rim twinkles. Inside: the sepia S05 picture (David, lion, lamb, bear) develops when the lion roars (+0.2 s); the bubble bounces when the bear growls (+1.6 s) | BubbleGold, MemoryPic, GoldBall, SoftDot, Sparkle | follows |
| WATER RIPPLE | `brook_ripple` | 55.8 @ david.handR · 2.4 | turquoise pool 0.30 × 0.22, 5 turquoise rings each with a white inner ring (to 0.25) timed to the stone clacks, a crown of drops per ring, 10 teardrop droplets in the first splash | SoftDot, SoftRing, Drop | stays |
| WATERFALL FOAM (new id) | `waterfall_foam` | 0.0 @ `desert.waterfallFoam` · 600 (the whole story; the set has a waterfall since CONTRACT §14) · default 8 s, loops for any dur | chunky white foam (11 churning blobs), spray drops, mist, pool + rings. Place: `DGFx.Play("waterfall_foam", marker, seconds)` with the marker where the water meets the pool; scale the marker to scale the foam | Foam, Drop, SoftDot, SoftRing | follows the marker |
| FAITH GLOW | `faith_glow` | 64.4 @ david.chest · 5.6 | gold pool + gold light ring at his feet (breathing) and a second ring that expands every 1.6 s; 10 soft light columns rising round him (camera-side ones stop at 0.12); sun glow behind him; 18 rising motes | SoftDot, SoftRing, Beam, Sparkle | follows |
| SLING TRAIL | `sling_trail` | 72.4 @ david.slingPouch · 2.4 | a glowing white-gold ring: the last 0.42 s of the pouch path (≈ 300° of the 0.5 s windup) as gold glow + white core ribbons, sparkles shed along it | Beam, Sparkle | follows (trail) |
| STONE STREAK | `stone_trail` | 75.1 @ david.stone · 0.5 | comet: gold tail 0.06 → 0.006 over 0.2 s with a white core, warm head glow round the stone, sparkles shed behind | Beam, SoftDot, Sparkle | follows (trail) |
| HIT FLASH | `hit_flash` | 75.55 @ goliath.head · 0.4 | 12-spike cartoon starburst (white-hot centre, yellow, orange tips) pops with overshoot, white shock ring (0.08 → 0.48), 10 white light needles, hot core, 8 sparks | Burst, SoftRing, Beam, SoftDot, Sparkle | follows · shake 0.012 / 0.35 s · flash 0.35 |
| DIZZY STARS | `dizzy_stars` | 75.8 @ goliath.head · 1.0, **and 78.4 · 3.0 (S10, lying down; added)** | ring (r 0.10, 1 rev/s) of 4 smiling yellow stars and 2 flapping blue birds (mirrored to face their way), each with a short gold swoosh; fades over the last 0.3 s | StarToon, Bird, BirdFlap, Beam | follows |
| (giant lands) | `dust_burst` | 77.7 @ goliath.hips · 1.6 | 34 cream clouds along his body, a sand swirl and a cream ring, 10 pebbles (ground_shake at the same t adds the shock ring) | Cloud, Swirl, SoftRing, PebbleSoft | stays · shake 0.03 / 0.9 s |
| CONFETTI | `confetti` | 82.7 @ david.head · 3.0 | 18 pieces pop up from above his head, 54 more drift down from 0.4–0.7 above over a 0.4 radius (0.17–0.27/s, sway, flip); soft paper rectangles and curls in 7 bright colours; land flat and fade | PaperRect, PaperCurl | stays |
| GOLDEN RAYS | `golden_rays` | 87.76 @ david.root · 4.0 | bright source 1.0 above and behind him, 7 broad soft rays fanning **out** toward the ground (0.05–0.08 wide at the top, 0.11–0.17 at the ground) with warm-white cores, gold pool + ring at his feet, 22 motes drifting down | Beam, SoftDot, SoftRing, Sparkle | follows |

The other story packs reuse some of these ids (`golden_rays` in 21 packs, `confetti`, `dust_puff`, `faith_glow`,
`dust_burst`, and through aliases `dizzy_stars` (babel `words_mixed`) and `hit_flash` (elijah `altar_flash`)), so they
get the new look too. Geometry was kept close to the old footprint (same anchors, same heights) so their staging holds;
golden_rays now widens toward the ground instead of narrowing (±0.20 at the ground instead of ±0.07).

## API (CONTRACT §8 plus the extras)

```csharp
using DoodLive.DavidGoliath;

DGFx.Stage = charactersHolder;          // REQUIRED: local unit = 1 art width, local y = 0 is the page
DGFx.ShakeTarget = shakePivot;          // optional: identity child of Stage that both characters sit under
DGFx.Prewarm();                         // optional: build the 1024² atlas now (else on the first Play)

DGFx.Play(fx.id, Bone(fx.at), fx.dur);  // contract signature; unknown id = warning, no throw; dur <= 0 = designed dur
DGFx.Paused = true / false;             // tap = pause/resume: freezes effects and shake
DGFx.StopAll();                         // replay / seek / sheet lost: destroys effects, resets shake + flash
DGFx.Shake(ampArtUnits, seconds);       // extra shakes if the director wants them (they add)
DGFx.Flash(0..1);                       // extra soft flash
DGFx.DrawFlashOverlay = false;          // draw the flash yourself from DGFx.FlashAlpha
Vector3 o = DGFx.ShakeOffset;           // current shake offset (art units, stage-local)
bool ok = DGFx.Has("confetti");  IEnumerable<string> all = DGFx.Ids;
DGFxInstance inst = DGFx.Spawn(id, at, dur, seed);   // same as Play, returns the instance
```

**Camera shake in AR:** the phone is the camera, so we never move it. "Shake" moves the stage pivot `ShakeTarget`
by `ShakeOffset` (smooth noise at about 18 Hz, mostly vertical, so the page thumps). In the cinematic/demo view the
director may also add `ShakeOffset`, converted to world units, to its own camera. Peak amplitudes are 0.004 (step),
0.012 (hit) and 0.03 (fall) art units.

**Bone lookup** (`"david.slingPouch"` → Transform) belongs to the director. The effects receive a Transform.

## How it works

- `DGFx.cs` is the public static API. `DGFxRuntime.cs` holds the `DGFxInstance` component (one dynamic mesh per effect,
  rebuilt in `LateUpdate` after the Animator has posed the bones), `DGFxAssets` (atlas and the two materials), and `DGFxRunner`
  (a hidden singleton that runs shake and flash).
- `DGFxEffects.cs` holds the 11 effect definitions. Each one is a **pure function of (t, anchor, camera, seed)**. Particles
  use deterministic hashes and closed-form motion (ballistic with linear drag), so a pause, frame drops or a replay
  never change the result. Trails read a recorded history of the bone (`FxTrack`).
- `DGFxCore.cs` holds the context, sprite/ribbon batch and maths, plus `FxMeshBuilder` (camera-facing quads, ground-flat quads, and
  camera-facing ribbons). It uses only managed `Vector3`/`Color` maths, no engine calls.
- `DGFxPaint.cs` is the procedural atlas (pure C#, signed-distance shapes), 1024 × 1792: crayon cells in rows 0–1023 (soft dot,
  dust, star, sparkle, ring, confetti, streak, ribbon, pebble, glow disc, puff, lion, bear, bubble) and, from
  `DGFxPaintToon.cs`, the cartoon cells in rows 1024–1791 (BubbleGold, MemoryPic, Cloud, Burst, SoftRing, Beam, Foam,
  StarToon, Bird, BirdFlap, Drop, GoldBall, PebbleSoft, PaperRect, PaperCurl, Swirl).
- `Resources/DGFx/memory_s05.bytes` is a 512 × 256 JPEG (40 KB) cropped from storyboard S05 and graded sepia;
  `DGFxAssets` decodes it once and `DGFxPaint.CompositePicture` masks it into the MemoryPic cell. Without it the bubble
  falls back to the drawn lion and bear faces.
- `Resources/DGFx/DGFxUnlit.shader` is a URP unlit shader with vertex colour, depth test on and depth write off. Blend mode is set per
  material. It sits in a `Resources` folder so the player always includes it. If it is missing, the code falls back to
  `Sprites/Default` with a warning.
- **Why not ParticleSystem / LineRenderer** (the contract lists them as examples): there are three reasons. A LineRenderer's width and the
  ParticleSystem's gravity do not follow a scaled stage (the stage is about 0.2 m per art unit), pausing must freeze
  them exactly, and the same code must run outside Unity so it can be checked. A hand-built mesh under `Stage`
  scales with the page automatically. (The ParticleSystem module is available to the project through AR Foundation; we do not use it.)
- Linear colour space (`m_ActiveColorSpace: 1`): vertex colours are converted sRGB → linear in C#. The atlas is
  an sRGB texture.
- Cost: at most ~75 sprites/ribbons per effect (confetti 72, golden_rays ~60), 2 draw calls per running effect (alpha +
  additive submesh), at most 3 effects at once. The atlas is 1024 × 1792 RGBA32 with mips (≈ 9.8 MB GPU); the build is
  about 1.4M pixel evaluations plus one JPEG decode, done once (call `Prewarm()` while the sheet is being found).
- `DGFx.EditorTick(dt)` advances and rebuilds every running effect without a player loop (editor previews only).

## How it was verified (2026-10-27)

1. **Compile:** all of `Fx/*.cs` plus `Scripts/DesignTokens.cs`, compiled with Unity 2022.3.62f3's own Roslyn
   (`DotNetSdkRoslyn/csc.dll`, C# 9) against `UnityEngine.CoreModule.dll`, `UnityEngine.IMGUIModule.dll` and
   netstandard 2.1. Result: exit 0, no warnings. Unity itself was **not** run (Integration owns that).
2. **Run outside Unity:** `Fx/Preview~/run.sh` builds the real `DGFxPaint/DGFxCore/DGFxEffects.cs` under .NET 8.
   It simulates each effect at 60 fps along a synthetic bone path at the timeline duration, dumps the exact triangles that
   `FxMeshBuilder` would upload, and rasterises them in Python (perspective camera, texture lookup, alpha/additive blend
   in linear space). Output: `Preview~/fx_contact.png` and `Preview~/atlas.png`. Unity ignores the `Preview~` folder.
3. **Coverage:** a script compared the `fx` ids in `timeline.json` with the `Id`s in `DGFxEffects.cs`. Nothing is missing and nothing is extra.
4. A grep of the type names against `unity/Assets` found no collisions.

## How it was verified (2026-12-05 redesign)

1. **Unity compile:** Unity 6000.3.27f1 batch run, no `error CS` (5 runs; the first one caught an internal-access error in
   the preview, fixed).
2. **Unity render:** `Unity -batchmode -quit -projectPath unity -executeMethod DoodLive.EditorTools.DGPreview.RenderFx`
   → `unity/Builds/dg-fx/`: the real scene and timeline with effects on at 12 effect moments (`t_*.png` shot camera,
   `phone_*.png` child's phone view) and every effect alone on a cream background (`gallery_*.png`). Then
   `git checkout unity/ProjectSettings/GraphicsSettings.asset` (L44). RenderFx also hides the other story packs (they
   share the origin) and puts the face decals back on `dg_david.mat` / `dg_goliath.mat` before quitting.
3. **Off-Unity harness** (`Fx/Preview~/run.sh`) updated for the taller atlas and the memory picture; it rebuilt
   `Preview~/atlas.png` and `fx_contact.png` (13 rows).
4. Three look rounds against the design sheet: clouds lighter, memory bubble moved beside the head (the S05 close shot
   cut it off above), ripple larger, gold more saturated, confetti sizes.

## Weakest points (not verified)

| Claim | Level | How to check |
|---|---|---|
| Looks the same on the phone / iPad over the real camera image (the editor renders use a brown clear colour, not a camera feed) | D | QA screenshots at 43 / 66.5 / 73.4 / 75.6 / 89.5 s on an Android phone and the iPad |
| Cost is fine on the Samsung A53 (atlas 9.8 MB, ≤ 3 effects, ≤ 75 quads each) | D (counted, not profiled) | play S08–S11 on the A53 with the frame-time overlay |
| The S06 ripple sits on the brook | D: in the render David kneels away from the painted brook, so the ripple is on sand (staging, not fx) | Integration / scene: move the kneel mark onto the brook or the brook under the mark |
| Other packs still frame golden_rays / confetti well | D | run their DGPreview or QA shots once |

## Requests to other roles

- **Scene / set:** done 2026-12-05: `desert.glb` has the empty `waterfallFoam` (scale 0.30) at the foot of the fall and the
  timeline cue `{t 0, waterfall_foam, at desert.waterfallFoam, dur 600}`; `DGDirector.Fx` resolves `desert.<node>`.

- **Integration:** set `DGFx.Stage` to the transform whose local unit is one art width with the page at local y = 0 (the
  character holder in `PlaceOnSheet`/`FitToSheet`). Insert an identity child `DGShake` between the holder and both characters
  and assign it to `DGFx.ShakeTarget`. Never point it at the holder, because `FitToSheet` already writes to the holder. Call
  `DGFx.Paused` on tap, `DGFx.StopAll()` on replay or leaving the sheet, and `DGFx.Prewarm()` when the D&G sheet is detected.
  Optional: set `DrawFlashOverlay = false` and draw `FlashAlpha` with `DesignTokens.Paper` in the IMGUI layer, so it sorts
  under the chips.
- **Skeletal animation:** the `stone` bone must actually travel from the pouch to Goliath's forehead between 72.6 and 73.05.
  `stone_trail` follows the bone and draws nothing useful if the stone stays parented to the hand.
- **Story / Contract:** no change needed. If an extra fx id is wanted (e.g. `spear_clang` sparks at 8.1), add it to the
  timeline and it takes about 30 lines in `DGFxEffects.cs`.
