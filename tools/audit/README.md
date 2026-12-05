# Look audit

Same camera, same light, every character: does a story match the David & Goliath standard?
Made 2026-11-30 for the status report in Hours (`30-项目/onestoryalive-跨平台架构/07-现状分析-按大卫的方式-2026-11-30.html`).

```bash
# 1. what the app does to the demo colouring (Python copy of PageWarp.EraseLines / IsInk)
menv python tools/audit/linefree.py <out>/linefree david-goliath esther ...
# 2. front / 3/4 / back + clay for each character, page colour through UV0, default face decal on UV1
AUDIT_TEX=<out>/linefree AUDIT_ANGLES=0,35,180 /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
  --python tools/audit/render_audit.py -- "$PWD" <out>/r daniel:daniel,king,officer zacchaeus:zacchaeus,jesus
# 3. one labelled sheet per story
STRIP_ORDER=page_000,page_035,page_180,clay_035 menv python tools/audit/strip.py <out>/r <out>/sheets
# triangles, bones, finger bones, UV sets per character GLB (no Blender)
python3 tools/audit/glbstat.py david-goliath esther ...
```

Without `AUDIT_TEX` the raw `demo-colored.png` is used (ink lines included). Characters that are not on the colouring
sheet (fixed paint) come out white: read their clay view only. If `linefree.py` and `PageWarp.cs` drift apart, the
audit lies: change them together.
