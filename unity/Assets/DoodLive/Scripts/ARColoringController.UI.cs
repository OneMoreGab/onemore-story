// Old-book UI (owner 2026-12-01: OneStoryAlive, the ourtodays 古书 look: parchment, navy leather, gilt, serif), drawn
// with IMGUI. Until then: Paper & Crayon (docs/DESIGN-DIRECTION.md); the layout and the token names are still its.
// Same screens and rules as web/: the angel is the button, one chip for a new sheet, everything for grown-ups behind
// a 2 s hold on the lock. Colours come from DesignTokens (tools/gen_tokens.py), fonts and icons from Resources/.
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.XR.ARSubsystems;

namespace DoodLive
{
    public partial class ARColoringController
    {
        readonly List<Rect> uiRects = new List<Rect>();
        readonly Dictionary<string, float> fade = new Dictionary<string, float>();   // element -> 0..1 visibility
        string shownStatus = "", prevStatus = ""; float statusT = 1; float flashT = -9, titleBounce = -9;
        GUIStyle txtUi, txtZh, txtSmall, txtSmallZh, txtLogo, txtTitle, txtTag, fpStyle;
        GUIStyle txtLoc, txtSmallLoc;   // the current language's own face (docs/I18N.md): ZCOOL, Noto Sans JP, Noto Sans Arabic or Fredoka
        bool langPickerOpen; float langPickerT; string stylesLang;
        GUIStyle boxPaper, boxShade, boxSun, boxInk, boxOk, boxLeaf, boxDeep;
        Texture2D white, dot, disc, ring, parchment, leather;
        readonly Dictionary<string, Texture2D> icons = new Dictionary<string, Texture2D>();
        Font fUi, fZh, fDisplay, fJa, fAr, fHk;
        float u, lip, gateHeld; bool gateJustOpened;   // the finger that opened the gate must not also close it on release

        float Fade(string key, bool visible, float speed = 4f)
        {
            fade.TryGetValue(key, out var v);
            v = Mathf.MoveTowards(v, visible ? 1 : 0, Time.unscaledDeltaTime * speed);
            fade[key] = v; return v;
        }
        static float EaseOut(float x) => 1 - (1 - x) * (1 - x);
        static float BackOut(float x) { const float c = 1.7f; x -= 1; return 1 + (c + 1) * x * x * x + c * x * x; }

        // A tap is a short single-finger touch, read on release: a pinch or twist (two fingers) or a drag is never a tap,
        // so pinching a story does not also pause it.
        Vector2 tapStart; float tapAt; bool tapCandidate;
        Vector2? TapOutsideUI()
        {
            Vector2? p = null;
            if (Input.touchCount > 0)
            {
                var t = Input.GetTouch(0);
                if (Input.touchCount > 1 || multiTouch) tapCandidate = false;
                else if (t.phase == TouchPhase.Began) { tapCandidate = true; tapStart = t.position; tapAt = Time.time; }
                else if (t.phase == TouchPhase.Moved && (t.position - tapStart).magnitude > Mathf.Min(Screen.width, Screen.height) * 0.04f) tapCandidate = false;
                else if (t.phase == TouchPhase.Ended && tapCandidate) { tapCandidate = false; if (Time.time - tapAt < 0.5f) p = tapStart; }
            }
            else if (!Application.isMobilePlatform && Input.GetMouseButtonDown(0)) p = Input.mousePosition;
            if (p == null) return null;
            var gp = new Vector2(p.Value.x, Screen.height - p.Value.y);
            foreach (var r in uiRects) if (r.Contains(gp)) return null;
            return gp;
        }

        // ---------------- screen-space bounds of the angel body and of the 3D title ----------------
        Rect? ScreenRect(System.Func<Renderer, bool> pick)
        {
            if (!angel || !angel.gameObject.activeInHierarchy) return null;
            bool any = false; float x0 = 1e9f, y0 = 1e9f, x1 = -1e9f, y1 = -1e9f;
            foreach (var r in angel.GetComponentsInChildren<Renderer>())
            {
                if (!r.enabled || !r.gameObject.activeInHierarchy || !pick(r)) continue;
                var b = r.bounds;
                for (int i = 0; i < 8; i++)
                {
                    var c = new Vector3(i % 2 == 0 ? b.min.x : b.max.x, (i / 2) % 2 == 0 ? b.min.y : b.max.y, i / 4 == 0 ? b.min.z : b.max.z);
                    var sp = arCamera.WorldToScreenPoint(c); if (sp.z <= 0) continue;
                    any = true; x0 = Mathf.Min(x0, sp.x); x1 = Mathf.Max(x1, sp.x); y0 = Mathf.Min(y0, Screen.height - sp.y); y1 = Mathf.Max(y1, Screen.height - sp.y);
                }
            }
            return any ? new Rect(x0, y0, x1 - x0, y1 - y0) : (Rect?)null;
        }
        bool IsTitle(Renderer r) { var t = Titles; return t && r.transform.IsChildOf(t); }
        bool OnTitle(Vector2 gp) { var r = ScreenRect(IsTitle); if (!r.HasValue) return false; var x = r.Value; x.xMin -= 20; x.xMax += 20; x.yMin -= 20; x.yMax += 20; return x.Contains(gp); }

        void Buzz(long ms)
        {
            if (!haptics) return;
            Platform.Native.Haptics.Buzz(ms);
        }

        // ---------------- textures and styles ----------------
        static Texture2D RoundRect(int size, int radius, Color fill, Color stroke, float strokeW)
        {
            var t = new Texture2D(size, size, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            float r = radius, half = size / 2f;
            for (int y = 0; y < size; y++) for (int x = 0; x < size; x++)
            {
                float px = Mathf.Abs(x + 0.5f - half) - (half - r), py = Mathf.Abs(y + 0.5f - half) - (half - r);
                float d = Mathf.Sqrt(Mathf.Max(px, 0) * Mathf.Max(px, 0) + Mathf.Max(py, 0) * Mathf.Max(py, 0)) + Mathf.Min(Mathf.Max(px, py), 0) - r;   // signed distance, <0 inside
                float inside = Mathf.Clamp01(0.5f - d), inner = Mathf.Clamp01(0.5f - (d + strokeW));
                var c = Color.Lerp(stroke, fill, inner); c.a *= inside; t.SetPixel(x, y, c);
            }
            t.Apply(); return t;
        }
        // an old-book panel: ink edge, the fill, then a gilt hairline set in from the edge (the double rule of a bound page)
        static readonly Color GiltLo = new Color32(0x8A, 0x64, 0x20, 0xFF), GiltHi = new Color32(0xF7, 0xE4, 0xA4, 0xFF), Leather = new Color32(0x0D, 0x21, 0x30, 0xFF);
        static Texture2D TomeRect(int size, int radius, Color fill, Color stroke, float strokeW, Color rule)
        {
            var t = new Texture2D(size, size, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
            float r = radius, half = size / 2f, inset = strokeW + 3.2f, ruleW = 1.3f;
            for (int y = 0; y < size; y++) for (int x = 0; x < size; x++)
            {
                float px = Mathf.Abs(x + 0.5f - half) - (half - r), py = Mathf.Abs(y + 0.5f - half) - (half - r);
                float d = Mathf.Sqrt(Mathf.Max(px, 0) * Mathf.Max(px, 0) + Mathf.Max(py, 0) * Mathf.Max(py, 0)) + Mathf.Min(Mathf.Max(px, py), 0) - r;
                float inside = Mathf.Clamp01(0.5f - d), inner = Mathf.Clamp01(0.5f - (d + strokeW));
                float line = Mathf.Clamp01(1 - Mathf.Abs(d + inset) / ruleW);
                var c = Color.Lerp(stroke, Color.Lerp(fill, rule, line * 0.85f), inner); c.a *= inside; t.SetPixel(x, y, c);
            }
            t.Apply(); return t;
        }
        static GUIStyle Box(Texture2D t, int border) { var s = new GUIStyle { border = new RectOffset(border, border, border, border) }; s.normal.background = t; return s; }
        GUIStyle Text(Font f, float size, Color c, TextAnchor a = TextAnchor.MiddleCenter, bool wrap = true)
        { var s = new GUIStyle(GUI.skin.label) { font = f, fontSize = Mathf.RoundToInt(size), alignment = a, wordWrap = wrap, clipping = TextClipping.Overflow }; s.normal.textColor = c; return s; }
        Texture2D Icon(string name) { if (!icons.TryGetValue(name, out var t)) icons[name] = t = Resources.Load<Texture2D>("UI/" + name); return t; }

        // The UI unit: every size on screen is a multiple of it. A phone gets 1/12.5 of its short side (about 5.5 mm);
        // a tablet would get twice that (iPad Air: 13 mm, buttons like a magnifier), so it is capped in physical size.
        // 0.30 in keeps a chip (1.15 u) above Apple's 44 pt tap target on an iPad. Screen.dpi is 0 when unknown: no cap.
        const float MaxUnitInches = 0.30f;
        static float UnitPx()
        {
            float s = Mathf.Min(Screen.width, Screen.height) / 12.5f, dpi = Screen.dpi;
            return dpi > 0 ? Mathf.Min(s, dpi * MaxUnitInches) : s;
        }

        void InitStyles()
        {
            u = UnitPx(); lip = Mathf.Max(3, u * 0.12f);
            fUi = Resources.Load<Font>("Fonts/EBGaramond-SemiBold"); fZh = Resources.Load<Font>("Fonts/LXGWWenKai-Medium"); fDisplay = Resources.Load<Font>("Fonts/Cinzel-Bold");   // static weights (tools/make_fonts.py): Unity draws a variable font at its thinnest and fakes bold
            fJa = Resources.Load<Font>("Fonts/NotoSansJP-Bold"); fAr = Resources.Load<Font>("Fonts/NotoSansArabic-Bold"); fHk = Resources.Load<Font>("Fonts/NotoSansHK-Bold");   // Cantonese: Traditional + HKSCS characters (ZCOOL KuaiLe is Simplified only)
            stylesLang = L10n.Lang; libStyles.Clear();
            PrewarmFonts();
            float fs = u * 0.52f, stroke = 3.5f;
            white = Texture2D.whiteTexture;
            boxPaper = Box(TomeRect(64, 12, DesignTokens.Paper, DesignTokens.Ink, 2.6f, GiltLo), 28);
            boxShade = Box(TomeRect(64, 12, DesignTokens.PaperShade, DesignTokens.Ink, 2.2f, GiltLo), 28);
            boxSun = Box(TomeRect(64, 12, DesignTokens.Sun, DesignTokens.Ink, 2.6f, GiltHi), 28);
            boxOk = Box(TomeRect(64, 12, DesignTokens.Ok, DesignTokens.Ink, 2.6f, GiltHi), 28);
            boxLeaf = Box(TomeRect(64, 12, DesignTokens.Leaf, DesignTokens.Ink, 2.2f, GiltHi), 28);
            boxDeep = Box(TomeRect(64, 12, DesignTokens.PaperDeep, DesignTokens.Ink, 2.2f, GiltLo), 28);
            boxInk = Box(RoundRect(64, 12, DesignTokens.Ink, DesignTokens.Ink, 0), 28);
            parchment = Resources.Load<Texture2D>("UI/tome-parchment"); leather = Resources.Load<Texture2D>("UI/tome-leather");
            if (parchment) parchment.wrapMode = TextureWrapMode.Repeat; if (leather) leather.wrapMode = TextureWrapMode.Repeat;
            disc = RoundRect(128, 64, Color.white, Color.white, 0);          // tinted circles (chips, dots, stamp)
            dot = RoundRect(32, 16, Color.white, Color.white, 0);
            ring = RoundRect(128, 64, new Color(1, 1, 1, 0), Color.white, 9);
            txtUi = Text(fUi, fs, DesignTokens.Ink); txtZh = Text(fZh, fs * 1.05f, DesignTokens.Ink);
            txtSmall = Text(fUi, fs * 0.72f, DesignTokens.InkSoft); txtSmallZh = Text(fZh, fs * 0.78f, DesignTokens.InkSoft);
            txtLogo = Text(fDisplay, u * 0.86f, GiltHi, TextAnchor.MiddleLeft, false);
            txtTitle = Text(fDisplay, fs * 0.95f, DesignTokens.Ink, TextAnchor.MiddleLeft, false);
            txtTag = Text(TagFont(L10n.Lang), fs * 0.8f, DesignTokens.Ink);
            var fl = FontOf(L10n.Lang); float k = fl == fZh ? 1.05f : fl == fUi ? 1f : 0.92f;
            txtLoc = Text(fl, fs * k, DesignTokens.Ink); txtSmallLoc = Text(fl, fs * (fl == fZh ? 0.78f : 0.72f), DesignTokens.InkSoft);
            if (L10n.IsRtl) { txtLoc.alignment = TextAnchor.UpperRight; txtSmallLoc.alignment = TextAnchor.UpperRight; }
            fpStyle = Text(null, u * 0.26f, new Color(1, 1, 1, 0.5f), TextAnchor.LowerRight, false);
        }
        // the face of each language: Chinese ZCOOL KuaiLe, Japanese Noto Sans JP, Arabic Noto Sans Arabic, Latin Fredoka
        // Put the shelf's words into the font atlases now: a dynamic font draws a glyph the first time it is shown,
        // and that was a hitch each time a new row of titles scrolled into view.
        void PrewarmFonts()
        {
            if (books == null) LoadLibrary();
            var zh = new System.Text.StringBuilder("今天想读哪个故事？扫一扫我的画书架接着读再读一遍第幕约分钟0123456789/·."); var en = new System.Text.StringBuilder("Which story shall we read today? Scan my colouring Bookshelf Keep reading Read again Part of about min 0123456789/·.");
            foreach (var b in books) { Cover(b.id); zh.Append(b.zh).Append(b.blurbZh); en.Append(b.en).Append(b.blurbEn); if (b.shots != null) foreach (var sh in b.shots) { zh.Append(sh.zh); en.Append(sh.en); } }
            foreach (float k in new[] { 0.9f, 0.62f, 0.52f, 0.5f, 0.38f, 0.36f, 0.34f, 0.3f }) if (fZh) fZh.RequestCharactersInTexture(zh.ToString(), Mathf.RoundToInt(u * k));
            foreach (float k in new[] { 0.5f, 0.4f, 0.39f, 0.38f, 0.36f, 0.34f, 0.32f, 0.28f }) if (fUi) fUi.RequestCharactersInTexture(en.ToString(), Mathf.RoundToInt(u * k));
        }
        Font FontOf(string lang) { switch (L10n.Script(lang)) { case "han": return fZh; case "hant": return fHk ? fHk : fZh; case "kana": return fJa ? fJa : fUi; case "arabic": return fAr ? fAr : fUi; default: return fUi; } }
        // buttons: Chinese and English keep ZCOOL KuaiLe (its Latin is playful); French, German, Spanish and Portuguese need
        // accents ZCOOL does not have, so they use Fredoka
        Font TagFont(string lang) => lang == "zh" || lang == "en" ? fZh : FontOf(lang);
        GUIStyle T(bool big = true) => L10n.IsZh ? (big ? txtZh : txtSmallZh) : L10n.Lang == "en" ? (big ? txtUi : txtSmall) : (big ? txtLoc : txtSmallLoc);
        GUIStyle TOther(bool big = false) => L10n.Second == "en" ? (big ? txtUi : txtSmall) : (big ? txtZh : txtSmallZh);

        // ---------------- drawing helpers ----------------
        void Card(Rect r, GUIStyle fill, float l)
        {
            if (l > 0) GUI.Box(new Rect(r.x, r.y + l, r.width, r.height), GUIContent.none, boxInk);
            GUI.Box(r, GUIContent.none, fill);
        }
        bool Pressed(Rect r) => Input.GetMouseButton(0) && r.Contains(Event.current.mousePosition);
        // pencil outline + solid lip; the face sinks onto the lip while pressed
        bool PaperButton(Rect r, string text, GUIStyle fill, GUIStyle style, float l = -1)
        {
            if (l < 0) l = lip; uiRects.Add(new Rect(r.x, r.y, r.width, r.height + l));
            float off = Pressed(r) ? l * 0.7f : 0;
            GUI.Box(new Rect(r.x, r.y + l, r.width, r.height), GUIContent.none, boxInk);
            var face = new Rect(r.x, r.y + off, r.width, r.height);
            GUI.Box(face, GUIContent.none, fill);
            if (!string.IsNullOrEmpty(text)) GUI.Label(face, text, style);
            return GUI.Button(new Rect(r.x, r.y, r.width, r.height + l), GUIContent.none, GUIStyle.none);
        }
        bool Chip(Rect r, Texture2D icon, Color fill, float iconScale = 0.55f, bool interactive = true)
        {
            float l = r.width * 0.07f; if (interactive) uiRects.Add(new Rect(r.x, r.y, r.width, r.height + l));
            float off = interactive && Pressed(r) ? l * 0.7f : 0;
            var c = GUI.color;
            GUI.color = new Color(DesignTokens.Ink.r, DesignTokens.Ink.g, DesignTokens.Ink.b, c.a); GUI.DrawTexture(new Rect(r.x, r.y + l, r.width, r.height), disc);
            GUI.DrawTexture(new Rect(r.x, r.y + off, r.width, r.height), disc);
            var inner = new Rect(r.x + r.width * 0.035f, r.y + off + r.height * 0.035f, r.width * 0.93f, r.height * 0.93f);
            GUI.color = new Color(fill.r, fill.g, fill.b, c.a); GUI.DrawTexture(inner, disc);
            GUI.color = c;
            if (icon) { float s = r.width * iconScale; GUI.DrawTexture(new Rect(r.center.x - s / 2, r.center.y - s / 2 + off, s, s), icon, ScaleMode.ScaleToFit); }
            return interactive && GUI.Button(new Rect(r.x, r.y, r.width, r.height + l), GUIContent.none, GUIStyle.none);
        }
        void Tinted(Texture2D t, Rect r, Color c, float a = 1) { var o = GUI.color; GUI.color = new Color(c.r, c.g, c.b, c.a * a * o.a); GUI.DrawTexture(r, t); GUI.color = o; }
        // crayon dots along a line; solid = one thick bar
        void Stroke(Vector2 a, Vector2 b, float width, Color c, bool dotted)
        {
            float len = Vector2.Distance(a, b); if (len < 1) return;
            if (!dotted) { int n = Mathf.CeilToInt(len / (width * 0.35f)); for (int i = 0; i <= n; i++) { var p = Vector2.Lerp(a, b, i / (float)n); Tinted(dot, new Rect(p.x - width / 2, p.y - width / 2, width, width), c); } return; }
            int k = Mathf.Max(1, Mathf.RoundToInt(len / (width * 1.9f)));
            for (int i = 0; i <= k; i++) { var p = Vector2.Lerp(a, b, i / (float)k); Tinted(dot, new Rect(p.x - width / 2, p.y - width / 2, width, width), c); }
        }
        // what she says (and the other language underneath), in a paper speech bubble
        void Bubble(string main, string other, Rect area, float a)
        {
            if (a <= 0 || string.IsNullOrEmpty(main)) return;
            var c = GUI.color; GUI.color = new Color(1, 1, 1, a);
            var sMain = T(); var sOther = TOther();
            float w = Mathf.Min(area.width, Mathf.Max(sMain.CalcSize(new GUIContent(main)).x, sOther.CalcSize(new GUIContent(other ?? "")).x) + u * 0.9f);
            float h1 = sMain.CalcHeight(new GUIContent(main), w - u * 0.7f), h2 = string.IsNullOrEmpty(other) ? 0 : sOther.CalcHeight(new GUIContent(other), w - u * 0.7f);
            float h = h1 + h2 + u * 0.45f, y = area.yMax - h + u * 0.15f * (1 - EaseOut(a));
            var r = new Rect(area.center.x - w / 2, y, w, h);
            Card(r, boxPaper, lip * 0.8f);
            GUI.Label(new Rect(r.x + u * 0.35f, r.y + u * 0.2f, w - u * 0.7f, h1), main, sMain);
            if (h2 > 0) GUI.Label(new Rect(r.x + u * 0.35f, r.y + u * 0.2f + h1, w - u * 0.7f, h2), other, sOther);
            GUI.color = c;
        }
        // the four crayon corners of the scan frame; dotted while searching, solid green when found
        void ScanCorners(Rect f, bool ok, float a)
        {
            var c = GUI.color; GUI.color = new Color(1, 1, 1, a);
            float L = Mathf.Min(f.width, f.height) * 0.16f, wdt = u * 0.26f;
            var col = ok ? DesignTokens.Ok : DesignTokens.Paper;
            Vector2[] corners = { new Vector2(f.xMin, f.yMin), new Vector2(f.xMax, f.yMin), new Vector2(f.xMax, f.yMax), new Vector2(f.xMin, f.yMax) };
            Vector2[] dirs = { new Vector2(1, 1), new Vector2(-1, 1), new Vector2(-1, -1), new Vector2(1, -1) };
            for (int i = 0; i < 4; i++)
            {
                var p = corners[i]; var d = dirs[i];
                Stroke(p, p + new Vector2(d.x * L, 0), wdt, col, !ok); Stroke(p, p + new Vector2(0, d.y * L), wdt, col, !ok);
            }
            GUI.color = c;
        }
        // a texture tiled at a fixed size on screen (parchment page, leather cover); a flat colour when it is missing
        void Tiled(Texture2D t, Rect r, float tile, Color fallback)
        {
            if (!t) { Tinted(white, r, fallback); return; }
            GUI.DrawTextureWithTexCoords(r, t, new Rect(r.x / tile, -r.y / (tile * t.height / t.width), r.width / tile, r.height / (tile * t.height / t.width)));
        }
        // the name, gilt on the leather cover: one line, shrunk to fit, a dark copy underneath as the stamp's shadow
        public const string AppName = "OneStoryAlive";
        void Logo(Rect r)
        {
            int size0 = txtLogo.fontSize; var c0 = txtLogo.normal.textColor;
            float wd = txtLogo.CalcSize(new GUIContent(AppName)).x;
            if (wd > r.width) txtLogo.fontSize = Mathf.FloorToInt(size0 * r.width / wd);
            float o = Mathf.Max(1.5f, u * 0.04f);
            txtLogo.normal.textColor = new Color(0, 0, 0, 0.6f * GUI.color.a); GUI.Label(new Rect(r.x, r.y + o, r.width, r.height), AppName, txtLogo);
            txtLogo.normal.textColor = c0; GUI.Label(r, AppName, txtLogo);
            txtLogo.fontSize = size0;
        }

        // =====================================================================================================
        void OnGUI()
        {
            if (boxPaper == null || stylesLang != L10n.Lang || Mathf.Abs(u - UnitPx()) > 0.5f) InitStyles();
            Platform.IosDisplayFix.Instance?.DrawBehindGui();   // iOS only: the 3D frame, under everything (LESSONS L67)
            uiRects.Clear();
            GUI.enabled = !langPickerOpen;   // the picker is modal: nothing underneath takes a tap
            float w = Screen.width, h = Screen.height, top = h - Screen.safeArea.yMax, bottom = Screen.safeArea.yMin;
            bool land = w > h, live = state >= State.LiveIdle, scanning = state == State.ScanSearch || state == State.ScanLocked || state == State.ScanHelp;
            float chip = u * 1.15f, edge = u * 0.35f;
            if (howtoOpen) { HowtoGUI(w, h, top, bottom, edge, chip); return; }   // fullscreen how-to video (ARColoringController.Howto.cs)

            // -- reveal flash + lost dimming
            float flash = Mathf.Clamp01(1 - (Time.time - flashT) / 0.25f);
            if (flash > 0) Tinted(white, new Rect(0, 0, w, h), new Color(1f, 0.97f, 0.86f), flash * 0.9f);
            float dim = Fade("dim", state == State.LiveLost, 2.5f);
            if (dim > 0) Tinted(white, new Rect(0, 0, w, h), DesignTokens.Ink, 0.45f * dim);

            // -- status pill (scan states only; in Live the angel and the hint do the teaching)
            string want = statusKey == "" || (live && state != State.LiveLost) || state == State.Reveal || state == State.ScanHelp ? ""
                        : (statusKey == "camFail" || statusKey == "xrFail" ? L10n.T(statusKey, statusArg) : L10n.T(statusKey));
            if (state == State.LiveLost) want = "";   // the lost bubble says it
            if (want != shownStatus) { prevStatus = shownStatus; shownStatus = want; statusT = 0; }
            statusT = Mathf.Min(1, statusT + Time.unscaledDeltaTime / 0.2f);
            float barA = Fade("bar", shownStatus != "" && state != State.Home, 5f);
            if (barA > 0)
            {
                var st = T(); string s = shownStatus != "" ? shownStatus : prevStatus;
                float pw = Mathf.Min(w - chip * 2 - edge * 4, st.CalcSize(new GUIContent(s)).x + u * 0.9f);
                float ph = st.CalcHeight(new GUIContent(s), pw - u * 0.6f) + u * 0.4f;
                var r = new Rect(w / 2 - pw / 2, top + edge + 8 * (1 - EaseOut(statusT)), pw, ph);
                GUI.color = new Color(1, 1, 1, barA); Card(r, boxPaper, lip * 0.8f);
                GUI.Label(new Rect(r.x + u * 0.3f, r.y, pw - u * 0.6f, ph), s, st); GUI.color = Color.white;
                uiRects.Add(r);
            }

            // -- 01 Home: the library (ARColoringController.Library.cs; docs/LIBRARY.md)
            float homeA = Fade("home", state == State.Home, 4f);
            if (homeA > 0) LibraryGUI(w, h, top, bottom, edge, chip, land, homeA);

            // -- a way out of the camera (owner 2026-12-01, on the iPhone: "用户不知道怎么返回"; Android has the system
            //    back key, iOS has nothing): a back chip, top left, in every scan state
            float backA = Fade("scanBack", scanning, 4f);
            if (backA > 0)
            {
                GUI.color = new Color(1, 1, 1, backA);
                if (Chip(new Rect(Screen.safeArea.xMin + edge, top + edge, chip, chip), Icon("back"), DesignTokens.Paper, 0.5f) && backA > 0.6f) { Cue(cueClick); Go(State.Home); }
                GUI.color = Color.white;
            }

            // -- 02/03 Scan: crayon corners, coach phone, ✓ stamp + shutter ring when found
            float scanA = Fade("scan", state == State.ScanSearch || state == State.ScanLocked, 4f);
            if (scanA > 0)
            {
                float fw = land ? h * 0.62f * 0.82f : w * 0.78f, fh = fw / 0.82f;
                if (fh > h * 0.62f) { fh = h * 0.62f; fw = fh * 0.82f; }
                var frame = new Rect(w / 2 - fw / 2, h * 0.47f - fh / 2, fw, fh);
                ScanCorners(frame, state == State.ScanLocked, scanA);
                float coachA = Fade("coach", state == State.ScanSearch, 3f);
                if (coachA > 0)
                {
                    float t = Time.time * 2.4f, cw = u * 2.4f, chh = cw * 1.25f;
                    var cr = new Rect(w / 2 - cw / 2 + Mathf.Sin(t) * u * 0.7f, frame.center.y - chh / 2 + Mathf.Cos(t) * u * 0.25f, cw, chh);
                    var m = GUI.matrix; GUIUtility.RotateAroundPivot(Mathf.Sin(t) * 8, cr.center);
                    GUI.color = new Color(1, 1, 1, coachA * scanA); GUI.DrawTexture(cr, Icon("coach"), ScaleMode.ScaleToFit); GUI.color = Color.white; GUI.matrix = m;
                }
                float stampA = Fade("stamp", state == State.ScanLocked, 6f);
                if (stampA > 0)
                {
                    float s = u * 2.3f * BackOut(stampA); var sr = new Rect(w / 2 - s / 2, frame.center.y - s / 2, s, s);
                    var m = GUI.matrix; GUIUtility.RotateAroundPivot(-8 - 22 * (1 - stampA), sr.center);
                    GUI.color = new Color(1, 1, 1, stampA); Chip(sr, Icon("check"), DesignTokens.Ok, 0.55f, false); GUI.color = Color.white; GUI.matrix = m;
                }
                // the shutter is a progress dial here (capture is automatic); green dots fill as the lock holds
                float sz = u * 2.2f; var sh = new Rect(w / 2 - sz / 2, h - bottom - sz - u * 0.8f, sz, sz);
                if (land) sh = new Rect(w - edge - sz, h / 2 - sz / 2, sz, sz);
                GUI.color = new Color(1, 1, 1, scanA * (state == State.ScanLocked ? 1 : 0.5f)); Chip(sh, Icon("camera"), DesignTokens.Sun, 0.5f, false);
                if (state == State.ScanLocked)
                {
                    float p = Mathf.Clamp01(lockedFor / LockSeconds); int n = 28;
                    for (int i = 0; i < n * p; i++) { float ang = -Mathf.PI / 2 + i / (float)n * Mathf.PI * 2, rr = sz * 0.66f; var c = sh.center + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * rr; Tinted(dot, new Rect(c.x - u * 0.13f, c.y - u * 0.13f, u * 0.26f, u * 0.26f), DesignTokens.Ok); }
                }
                GUI.color = Color.white;
            }

            // -- 04 Help: the angel peeks over a paper card and thinks in pictures
            float helpA = Fade("help", state == State.ScanHelp, 4f);
            if (helpA > 0)
            {
                GUI.color = new Color(1, 1, 1, helpA);
                Tinted(white, new Rect(0, 0, w, h), DesignTokens.Ink, 0.35f * helpA);
                float cw = Mathf.Min(w - edge * 2, u * 10.5f), ch = u * 6.1f, cx = w / 2 - cw / 2, cy = h - bottom - ch - edge + u * 0.6f * (1 - EaseOut(helpA));
                var peek = Icon("home-angel"); if (peek && !land) { float pw = u * 3.2f, ph = pw * peek.height / peek.width; GUI.DrawTexture(new Rect(cx + cw - pw - u * 0.2f, cy - ph * 0.62f, pw, ph), peek); }
                var card = new Rect(cx, cy, cw, ch); Card(card, boxPaper, lip); uiRects.Add(card);
                var th = new Rect(cx + u * 0.4f, cy + u * 0.4f, cw - u * 0.8f, u * 2.9f); Card(th, boxPaper, 0);
                string[] ic = { "help-lift", "help-light", "help-squares" }, cap = { "helpLift", "helpLight", "helpSquares" };
                for (int i = 0; i < 3; i++)
                {
                    float colW = th.width / 3, ix = th.x + colW * i;
                    GUI.DrawTexture(new Rect(ix + colW / 2 - u * 0.7f, th.y + u * 0.3f, u * 1.4f, u * 1.4f), Icon(ic[i]), ScaleMode.ScaleToFit);
                    GUI.Label(new Rect(ix, th.y + u * 1.8f, colW, u * 0.8f), L10n.T(cap[i]), T(false));
                }
                GUI.Label(new Rect(cx, cy + u * 3.45f, cw, u * 0.9f), L10n.T("helpTitle"), T());
                float bw = Mathf.Min(cw - u, u * 5.2f);
                if (PaperButton(new Rect(w / 2 - bw / 2, cy + ch - u * 1.6f, bw, u * 1.05f), L10n.T("helpDemo"), boxPaper, txtTag)) ShowDemo();
                GUI.color = Color.white;
            }

            // -- 05 Reveal: crayon stars burst out of the page
            if (state == State.Reveal || (live && stateT < 0.1f && Time.time - flashT < 2f))
            {
                float t = Time.time - flashT - 0.35f;
                if (t > 0 && t < 1.6f)
                {
                    var center = ScreenRect(r => !IsTitle(r))?.center ?? new Vector2(w / 2, h * 0.6f);
                    Color[] cols = { DesignTokens.Sun, DesignTokens.Red, DesignTokens.Sky, DesignTokens.Pink, DesignTokens.Leaf, DesignTokens.Grape, DesignTokens.Orange };
                    float k = EaseOut(t / 1.6f), a = 1 - Mathf.Clamp01((t - 0.9f) / 0.7f);
                    for (int i = 0; i < 14; i++)
                    {
                        float ang = i / 14f * Mathf.PI * 2 + i * 0.37f, d = u * (2.6f + (i % 4) * 0.7f) * k, s = u * (i % 3 == 0 ? 0.35f : 0.7f);
                        var p = center + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * d - new Vector2(0, u * 1.2f * k);
                        var m = GUI.matrix; GUIUtility.RotateAroundPivot(i * 47 + t * 120, p);
                        Tinted(i % 3 == 0 ? dot : Icon("star"), new Rect(p.x - s / 2, p.y - s / 2, s, s), cols[i % cols.Length], a); GUI.matrix = m;
                    }
                }
            }

            // -- 06 Live: tap hint (dotted gold ring + hand) after 5 s without a touch
            bool hintWanted = !dgMode && state == State.LiveIdle && !voice.isPlaying && Time.time - Mathf.Max(lastTouch, idleSince) > HintAfter && !moreOpen;
            float hintA = Fade("hint", hintWanted, 3f);
            if (hintA > 0 && ScreenRect(r => !IsTitle(r)) is Rect ar)
            {
                ar.xMin = Mathf.Max(edge, ar.xMin - u * 0.2f); ar.xMax = Mathf.Min(w - edge - chip, ar.xMax + u * 0.2f);
                ar.yMin = Mathf.Max(top + edge, ar.yMin - u * 0.2f); ar.yMax = Mathf.Min(h - bottom - u * 2f, ar.yMax + u * 0.2f);
                float pulse = 1 + 0.03f * Mathf.Sin(Time.time * 4f); var c = ar.center; ar.width *= pulse; ar.height *= pulse; ar.center = c;
                int n = 44; for (int i = 0; i < n; i++)
                { float ang = i / (float)n * Mathf.PI * 2; var p = c + new Vector2(Mathf.Cos(ang) * ar.width / 2, Mathf.Sin(ang) * ar.height / 2); Tinted(dot, new Rect(p.x - u * 0.09f, p.y - u * 0.09f, u * 0.18f, u * 0.18f), DesignTokens.Sun, hintA); }
                float tap = Mathf.Abs(Mathf.Sin(Time.time * 2f)); var hand = Icon("hand");
                GUI.color = new Color(1, 1, 1, hintA); GUI.DrawTexture(new Rect(ar.xMax - u * 1.0f - tap * u * 0.15f, c.y + ar.height * 0.08f - tap * u * 0.15f, u * 1.0f, u * 1.15f), hand, ScaleMode.ScaleToFit);
                string tagTxt = L10n.T("tapHer"); var tr = new Rect(c.x - u * 1.4f, ar.yMax - u * 0.4f, u * 2.8f, u * 0.8f);
                Card(tr, boxSun, lip * 0.6f); GUI.Label(tr, tagTxt, txtTag); GUI.color = Color.white;
            }

            // -- 06 speech bubble: what she says, other language underneath; 07 read step names; 08 lost line
            string bubbleKey = state == State.LiveRead ? readKey : state == State.LiveLost ? "lost" : (!dgMode && voiceKey != null && voice.isPlaying && Time.time >= voiceFrom ? voiceKey : null);
            float bubA = Fade("bubble", bubbleKey != null, 4f);
            if (bubbleKey != null) lastBubble = bubbleKey;
            if (bubA > 0 && lastBubble != null)
            {
                var area = land ? new Rect(w * 0.58f, h * 0.18f, w * 0.3f, h * 0.5f) : new Rect(edge, top, w - edge * 2, h - bottom - edge - chip - lip - u * 0.35f - top);
                Bubble(L10n.T(lastBubble), L10n.Other(lastBubble), area, bubA);
            }

            // -- David & Goliath: chapter title, subtitles, pause card, replay button
            if (dgMode && active != null && active.Running && (live || state == State.Reveal)) StoryGUI(w, h, top, bottom, edge, chip, land);

            // -- the stage in the room: find-it-back arrow, bring-it-here, reset after a pinch (ARColoringController.Stage.cs)
            StageGUI(w, h, top, bottom, edge, chip);

            // -- 08 Lost: a drawn sheet + arrow shows where the paper goes
            if (dim > 0)
            {
                float s = u * 3f, bob = Mathf.Sin(Time.time * 4f) * u * 0.12f;
                GUI.color = new Color(1, 1, 1, dim); GUI.DrawTexture(new Rect(w / 2 - s / 2, h * 0.42f - s * 0.62f + bob, s, s * 1.25f), Icon("lost-sheet"), ScaleMode.ScaleToFit); GUI.color = Color.white;
            }

            // -- chips: new sheet (Live) and the grown-up lock (Home + Live); 2 s hold opens the grown-ups panel (09)
            float chipA = Fade("chips", live || state == State.Home, 4f);
            if (chipA > 0)
            {
                GUI.color = new Color(1, 1, 1, chipA);
                var rLock = new Rect(w - edge - chip, top + edge, chip, chip);
                bool holding = !moreOpen && Pressed(rLock);
                gateHeld = holding ? gateHeld + Time.unscaledDeltaTime : 0;
                if (Chip(rLock, Icon("lock"), DesignTokens.Paper, 0.48f) && moreOpen) { if (gateJustOpened) gateJustOpened = false; else { Cue(cueClick); moreOpen = false; } }
                if (gateHeld > 0)
                {
                    int n = 30; float p = Mathf.Clamp01(gateHeld / GateHold);
                    for (int i = 0; i < n * p; i++) { float ang = -Mathf.PI / 2 + i / (float)n * Mathf.PI * 2; var c = rLock.center + new Vector2(Mathf.Cos(ang), Mathf.Sin(ang)) * chip * 0.66f; Tinted(dot, new Rect(c.x - u * 0.1f, c.y - u * 0.1f, u * 0.2f, u * 0.2f), DesignTokens.Red); }
                    if (gateHeld >= GateHold) { moreOpen = true; gateJustOpened = true; gateHeld = 0; Cue(cueLock); }
                }
                if (live || state == State.Reveal)   // back to the library from any story or the angel
                {
                    var rLib = new Rect(edge, top + edge, chip, chip);
                    if (Chip(rLib, Icon("library"), DesignTokens.Paper, 0.55f)) BackToLibrary();
                }
                if (live && state != State.Reveal)
                {
                    var rNew = land ? new Rect(w - edge - chip, h - bottom - edge - chip - lip, chip, chip) : new Rect(w - edge - chip, h - bottom - edge - chip - lip, chip, chip);
                    if (Chip(rNew, Icon("new-sheet"), DesignTokens.Paper, 0.55f)) { Cue(cueClick); Rescan(); }
                }
                GUI.color = Color.white;
            }
            float panelA = Fade("panel", moreOpen && (live || state == State.Home), 5f);
            if (panelA > 0) GrownUps(panelA, w, top + edge + chip + u * 0.35f, edge);

            GUI.enabled = true;
            if (langPickerOpen) { uiRects.Add(new Rect(0, 0, w, h)); LangPickerGUI(w, h, top, bottom); }

            // -- build fingerprint
            fpStyle.normal.textColor = state == State.Home ? new Color(0.17f, 0.13f, 0.09f, 0.45f) : new Color(1, 1, 1, 0.5f);
            GUI.Label(new Rect(0, h - bottom - u * 0.4f, w - u * 0.2f, u * 0.4f), Fingerprint, fpStyle);
        }
        string lastBubble;

        // ---------------- David & Goliath overlay (Paper & Crayon, same cards as the angel's bubble) ----------------
        string lastLineId; float lineFade;
        void StoryGUI(float w, float h, float top, float bottom, float edge, float chip, bool land)
        {
            var story = active; if (story == null) return;
            var line = story.Line;
            // chapter title: the shot's name for 2.6 s at the top, where the status pill sits while scanning
            var shot = story.Shot;
            float shotA = shot != null ? Mathf.Clamp01(Mathf.Min(story.ShotAge / 0.25f, (2.6f - story.ShotAge) / 0.4f)) : 0;
            if (shotA > 0 && !story.Finished)
            {
                string title = L10n.Show(StoryText.Shot(story.StoryId, shot.id, shot.title_zh, shot.title_en));
                var st = new GUIStyle(T()) { wordWrap = false };
                float pw = Mathf.Min(w - chip * 2 - edge * 4, st.CalcSize(new GUIContent(title)).x + u * 1.0f), ph = u * 0.95f;
                var r = new Rect(w / 2 - pw / 2, top + edge + u * 0.2f * (1 - EaseOut(shotA)), pw, ph);
                GUI.color = new Color(1, 1, 1, shotA); Card(r, boxSun, lip * 0.7f); GUI.Label(r, title, st); GUI.color = Color.white;
            }

            // subtitle: current language big, the other one small underneath; the speaker's name on a tab
            if (line != null) { lastLineId = line.id; }
            lineFade = Mathf.MoveTowards(lineFade, line != null ? 1 : 0, Time.unscaledDeltaTime * 5f);
            var shown = line ?? FindLine(lastLineId);
            if (lineFade > 0 && shown != null)
            {
                // Chinese / English: the original pair (current language big, the other small). Other languages: one line
                // in that language (StoryText); Arabic is broken into lines first, then shaped right to left
                string main = L10n.IsZh ? shown.zh : L10n.Lang == "en" ? shown.en : StoryText.Line(story.StoryId, shown.id, shown.zh, shown.en);
                string other = L10n.Second == "en" ? shown.en : L10n.Second == "zh" ? shown.zh : "";
                var area = land ? new Rect(w * 0.12f, top, w * 0.76f - chip, h - bottom - edge - u * 0.2f - top)
                                : new Rect(edge, top, w - edge * 3 - chip, h - bottom - edge - chip - lip - u * 0.35f - top);
                var c = GUI.color; GUI.color = new Color(1, 1, 1, lineFade);
                var sMain = T(); var sOther = TOther();
                float bw = Mathf.Min(area.width, Mathf.Max(sMain.CalcSize(new GUIContent(L10n.Show(main))).x, other == "" ? 0 : sOther.CalcSize(new GUIContent(other)).x) + u * 0.9f);
                main = L10n.IsRtl ? ArabicText.Wrap(main, sMain, bw - u * 0.75f) : main;
                float h1 = sMain.CalcHeight(new GUIContent(main), bw - u * 0.7f), h2 = other == "" ? 0 : sOther.CalcHeight(new GUIContent(other), bw - u * 0.7f);
                float bh = h1 + h2 + u * 0.45f, by = area.yMax - bh + u * 0.15f * (1 - EaseOut(lineFade));
                var r = new Rect(area.center.x - bw / 2, by, bw, bh);
                string who = shown.who == "narrator" ? null : L10n.T("dg_" + shown.who);
                if (who != null && active != null)   // a story may rename a shared cast id (Daniel's "king" is Darius, Esther's is Xerxes)
                { string sk = $"dg_{active.StoryId}_{shown.who}", sv = L10n.T(sk); if (sv != sk) who = sv; }
                if (!string.IsNullOrEmpty(who))
                {
                    var ts = new GUIStyle(txtTag) { wordWrap = false };
                    float tw = ts.CalcSize(new GUIContent(who)).x + u * 0.6f, th = u * 0.7f;
                    var tr = new Rect(r.x + u * 0.3f, r.y - th + lip, tw, th);
                    Card(tr, shown.who == "goliath" ? boxShade : boxSun, lip * 0.5f); GUI.Label(tr, who, ts);
                }
                Card(r, boxPaper, lip * 0.8f);
                GUI.Label(new Rect(r.x + u * 0.35f, r.y + u * 0.2f, bw - u * 0.7f, h1), main, sMain);
                if (other != "") GUI.Label(new Rect(r.x + u * 0.35f, r.y + u * 0.2f + h1, bw - u * 0.7f, h2), other, sOther);
                GUI.color = c;
            }

            // paused: a paper card in the middle; tap anywhere goes on
            float pauseA = Fade("dgPause", story.Paused, 6f);
            if (pauseA > 0)
            {
                Tinted(white, new Rect(0, 0, w, h), DesignTokens.Ink, 0.25f * pauseA);
                float cw = u * 4.6f, ch = u * 2.3f; var r = new Rect(w / 2 - cw / 2, h * 0.42f - ch / 2 - u * 0.2f * (1 - EaseOut(pauseA)), cw, ch);
                GUI.color = new Color(1, 1, 1, pauseA); Card(r, boxPaper, lip);
                float bar = u * 0.32f, bh2 = u * 0.95f, bx = r.center.x - bar * 1.6f, byy = r.y + u * 0.3f;
                Tinted(white, new Rect(bx, byy, bar, bh2), DesignTokens.Ink); Tinted(white, new Rect(bx + bar * 2.2f, byy, bar, bh2), DesignTokens.Ink);
                GUI.Label(new Rect(r.x, r.y + u * 1.35f, cw, u * 0.8f), L10n.T("dgPaused"), T(false));
                GUI.color = Color.white;
            }

            // the end: replay button (the stage keeps the last frame: David praying, Goliath lying still)
            float endA = Fade("dgEnd", story.Finished, 3f);
            if (endA > 0)
            {
                GUI.color = new Color(1, 1, 1, endA);
                float bw = Mathf.Min(w - edge * 4 - chip * 2, u * 5.4f), bh = u * 1.15f;
                var r = new Rect(w / 2 - bw / 2, h - bottom - edge - bh - lip - u * 0.3f * (1 - EaseOut(endA)), bw, bh);
                var tr = new Rect(w / 2 - u * 2, r.y - u * 1.25f, u * 4, u * 1.0f);
                var ts = new GUIStyle(txtTitle) { alignment = TextAnchor.MiddleCenter }; if (L10n.Script() != "latin") ts = new GUIStyle(txtLoc) { fontSize = Mathf.RoundToInt(u * 0.8f), alignment = TextAnchor.MiddleCenter };
                GUI.Label(tr, L10n.T("dgTheEnd"), ts);
                if (PaperButton(r, L10n.T("dgReplay"), boxSun, txtTag) && endA > 0.5f) { Cue(cueClick); story.Replay(); }
                GUI.color = Color.white;
            }
        }
        DavidGoliath.DGLine FindLine(string id)
        {
            if (id == null || active == null) return null;
            var tl = active.Timeline; if (tl == null) return null;
            foreach (var l in tl.lines) if (l.id == id) return l;
            return null;
        }

        // ---------------- language picker: eight languages, each written in itself ----------------
        static string LangName(string l) { int i = System.Array.IndexOf(L10n.Langs, l); return i >= 0 ? (l == "ar" ? ArabicText.Visual(L10n.Names[i]) : L10n.Names[i]) : l; }
        readonly Dictionary<string, GUIStyle> langStyles = new Dictionary<string, GUIStyle>();
        GUIStyle LangStyle(string l, float size)
        {
            string k = l + size.ToString("0");
            if (!langStyles.TryGetValue(k, out var s)) langStyles[k] = s = Text(FontOf(l), size, DesignTokens.Ink, TextAnchor.MiddleCenter, false);
            return s;
        }
        void LangPickerGUI(float w, float h, float top, float bottom)
        {
            Tinted(white, new Rect(0, 0, w, h), DesignTokens.Ink, 0.35f);
            int n = L10n.Langs.Length, cols = 2, rows = (n + cols - 1) / cols;
            float bw = Mathf.Min(w * 0.4f, u * 4.2f), bh = u * 1.05f, gap = u * 0.3f;
            float cw = bw * cols + gap * (cols + 1), ch = u * 1.3f + rows * (bh + gap) + gap;
            var card = new Rect(w / 2 - cw / 2, Mathf.Max(top + u * 0.4f, h / 2 - ch / 2), cw, ch);
            Card(card, boxPaper, lip); uiRects.Add(card);
            GUI.Label(new Rect(card.x, card.y + u * 0.2f, card.width, u * 0.9f), L10n.T("langPick"), new GUIStyle(T()) { alignment = TextAnchor.MiddleCenter });
            for (int i = 0; i < n; i++)
            {
                string l = L10n.Langs[i];
                var r = new Rect(card.x + gap + (i % cols) * (bw + gap), card.y + u * 1.2f + (i / cols) * (bh + gap), bw, bh);
                if (PaperButton(r, LangName(l), l == L10n.Lang ? boxSun : boxShade, LangStyle(l, bh * 0.4f), lip * 0.6f))
                { Cue(cueClick); L10n.Lang = l; langPickerOpen = false; ShowTitle(null); }
            }
            // a tap outside the card closes it (checked after the buttons: an earlier full-screen button would eat their taps)
            var ev = Event.current;
            if (langPickerOpen && ev.type == EventType.MouseUp && Time.unscaledTime - langPickerT > 0.3f && !card.Contains(ev.mousePosition)) { langPickerOpen = false; ev.Use(); }
        }

        void GrownUps(float a, float w, float y, float edge)
        {
            GUI.color = new Color(1, 1, 1, a);
            float pw = Mathf.Min(w - edge * 2, u * 8.6f), row = u * 1.12f, x = w - edge - pw;
            var extras = new List<(string, System.Action)>();
            if (rawPx != null) extras.Add((L10n.T(showLines ? "linesOn" : "linesOff"), () => { showLines = !showLines; ApplyPage(); }));
            if (arReady && stageRoot && state >= State.LiveIdle) extras.Add((L10n.T("bringBack"), () => { moreOpen = false; BringBack(); }));
            // (no "watch as a film" entry: every book plays in AR, owner 2026-12-01)
            if (showMode && !arReady && !arUnsupported && state >= State.LiveIdle) extras.Add((L10n.T("watchAR"), () => { moreOpen = false; SwitchToAr(); }));
            float ph = u * 1.1f + row * 5 + extras.Count * (row * 0.95f) + u * 1.6f;
            ph = Mathf.Min(ph, Screen.height - y - edge);
            var r = new Rect(x, y - u * 0.25f * (1 - EaseOut(a)), pw, ph); Card(r, boxPaper, lip); uiRects.Add(r);
            float ix = r.x + u * 0.45f, iw = pw - u * 0.9f, cy = r.y + u * 0.3f;
            GUI.Label(new Rect(ix, cy, iw, u * 0.8f), L10n.T("grownups"), L10n.Script() != "latin" ? new GUIStyle(txtLoc) { alignment = TextAnchor.MiddleLeft } : txtTitle); cy += u * 1.0f;
            GUIStyle left = new GUIStyle(T(false)) { alignment = TextAnchor.MiddleLeft }; left.normal.textColor = DesignTokens.Ink;
            void Seg(string label, string a1, string a2, bool firstOn, System.Action<bool> pick)
            {
                GUI.Label(new Rect(ix, cy, iw * 0.45f, row * 0.8f), label, left);
                float sw = iw * 0.52f, sx = ix + iw - sw; var sr = new Rect(sx, cy + row * 0.05f, sw, row * 0.72f);
                Card(sr, boxShade, lip * 0.5f); uiRects.Add(sr);
                var on = firstOn ? new Rect(sr.x + 4, sr.y + 4, sw / 2 - 4, sr.height - 8) : new Rect(sr.x + sw / 2, sr.y + 4, sw / 2 - 4, sr.height - 8);
                GUI.Box(on, GUIContent.none, boxSun);
                if (GUI.Button(new Rect(sr.x, sr.y, sw / 2, sr.height), a1, txtTag)) pick(true);
                if (GUI.Button(new Rect(sr.x + sw / 2, sr.y, sw / 2, sr.height), a2, txtTag)) pick(false);
                cy += row;
            }
            void Toggle(string label, bool on, System.Action flip)
            {
                GUI.Label(new Rect(ix, cy, iw * 0.6f, row * 0.8f), label, left);
                var tr = new Rect(ix + iw - u * 1.5f, cy + row * 0.1f, u * 1.5f, row * 0.62f);
                Card(tr, on ? boxLeaf : boxDeep, lip * 0.5f); uiRects.Add(tr);
                float k = tr.height - 8; Chip(new Rect(on ? tr.xMax - k - 4 : tr.x + 4, tr.y + 4, k, k), null, DesignTokens.Paper, 0, false);
                if (GUI.Button(tr, GUIContent.none, GUIStyle.none)) { Cue(cueClick); flip(); }
                cy += row;
            }
            {   // language: eight of them now, so a button that opens the picker (LangPickerGUI)
                GUI.Label(new Rect(ix, cy, iw * 0.45f, row * 0.8f), L10n.T("language"), left);
                float sw = iw * 0.52f; var lr = new Rect(ix + iw - sw, cy + row * 0.05f, sw, row * 0.72f); uiRects.Add(lr);
                if (PaperButton(lr, LangName(L10n.Lang), boxSun, LangStyle(L10n.Lang, row * 0.32f), lip * 0.5f)) { Cue(cueClick); langPickerOpen = true; langPickerT = Time.unscaledTime; }
                cy += row;
            }
            Seg(L10n.T("wordCard"), L10n.T("pinyin"), "ABC", pinyinMode, py => { Cue(cueClick); pinyinMode = py; ShowTitle(null); });
            Toggle(L10n.T("sound"), !muted, () => { muted = !muted; PlayerPrefs.SetInt("muted", muted ? 1 : 0); AudioListener.volume = muted ? 0 : 1; });
            Toggle(L10n.T("haptics"), haptics, () => { haptics = !haptics; PlayerPrefs.SetInt("haptics", haptics ? 1 : 0); Buzz(20); });
            GUI.Label(new Rect(ix, cy, iw * 0.45f, row * 0.8f), L10n.T("music"), left);
            var slr = new Rect(ix + iw * 0.48f, cy + row * 0.15f, iw * 0.52f, row * 0.5f); uiRects.Add(slr);
            float nb = GUI.HorizontalSlider(slr, musicBed, 0f, 0.5f);
            if (!Mathf.Approximately(nb, musicBed)) { musicBed = nb; PlayerPrefs.SetFloat("musicBed", musicBed); }
            cy += row;
            foreach (var (label, act) in extras) { if (PaperButton(new Rect(ix, cy, iw, row * 0.78f), label, boxPaper, txtTag, lip * 0.6f)) { Cue(cueClick); act(); } cy += row * 0.95f; }
            if (PaperButton(new Rect(ix, r.yMax - u * 1.45f, iw, u * 0.95f), L10n.T("done"), boxSun, txtTag)) { Cue(cueClick); moreOpen = false; }
            GUI.color = Color.white;
        }
    }
}
