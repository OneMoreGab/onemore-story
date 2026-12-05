# The First Christmas — rig (Characters role)

Script: `pipeline/nt_characters.py` (runs `pipeline/dg_build.py` in its own namespace with asserted in-memory patches;
dg_build.py is not edited). `python3 pipeline/nt_characters.py design faces build gabriel`.

- **Body**: David's (CONTRACT §2-3). Bones = David's contract (23) + finger bones (6); open hands both sides except the
  shepherd's right fist (staff, like David's sling) and the magus's left fist (casket handle). Extra bones: `staff`
  (shepherd, child of handR), `gift` (magus, child of handL). The baby has the 23 contract bones on a lying bundle
  (no finger bones), root at the bundle's bottom centre.
- **Scale**: built at David's size, then every cage vertex, bone, displacement and cull function and the face decal
  rectangle are mapped by k (baby: + rotation 90° about z and a shift) BEFORE subdivision, weights, UVs and the
  one-sided UV pass — so the sheet ID render, the decal and the back views belong to the final model.
- **UVs**: UV0 = front projection at the sheet slot, then dg_build's `one_sided_uvs` (faces not facing the viewer or
  hidden in rest pose take one clean texel of their own (piece, region)); UV1 = face decal (David's rectangle × k).
  Re-run `build` after the sheet exists so the anchors avoid the printed lines (`one_sided_uvs` reads lineart.png).
- **Robes**: long robes give their lower part to the thighs (David's skirt weights) and, below the knee, to the shins
  (mary / magus 0.55, joseph 0.35) so a kneeling robe lies on the shins instead of sinking into the ground.
- **Triangles** (re-imported GLB, budget 40,000 since the 2026-12-02 detail pass; other packs run 40–58k per actor and
  Gabriel 90k): mary 37,008, joseph 38,720, shepherd 39,536 (staff incl.), magus 34,752 (casket incl.), baby 8,584.
- **Detail pass 2026-12-02** (owner: eyes, grass and figures too crude on the phone; Hours page
  `30-项目/onestoryalive-跨平台架构/12-耶稣降生-精细度返工-2026-12-02.html`):
  - face decals redrawn for the phone (LESSONS L59): bigger eyes with whites, iris, two catch-lights, bold lids/brows;
  - garments (`build_garment`): 88 columns, rows every 0.0045, `fold_field` folds (fine gathers under the belt that
    open into irregular flutes toward the hem; trims and the magus's hem trim follow the same field), sleeve folds, a
    rolled hem bead and a cuff band (both take one clean texel: L61), the hem row bug fixed (L60);
  - veils and headcloth tails (`drape`): the outer hull of head and shoulders per column, sag, a wrap under the jaw,
    folds opening downward, rolled front edges; Mary's veil cap has a rolled edge round the face;
  - hair under a veil (`strand_hair`): centre parting and locks; beards (`beard_shell`): 33 × 12 cage, subdivided,
    8 locks across the chin with grooves and a row of pointed tips;
  - ears dropped where a veil / headcloth covers them (Mary, Joseph, shepherd).
- **Gabriel**: `assets/gabriel/anim/gabriel.glb` with its scene root scaled 0.645 (0.62 → 0.40); clips unchanged;
  paint = pack #0's demo colouring through `tools/audit/linefree.py` (`model/gabriel_paint.png`).
- Detail lines / anchored parts: none; all regions are printed (the casket ring and the crown points are part of their
  region's drawing).
