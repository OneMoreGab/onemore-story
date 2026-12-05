// Editor-only check of the David & Goliath integration without a phone: opens the generated scene, runs DGDirector
// over timeline.json in fixed 1/30 s steps (edit mode, no Update loop) and renders the shot-list camera to PNGs.
// Batch (needs graphics, so no -nographics):
//   Unity -batchmode -quit -projectPath unity -executeMethod DoodLive.EditorTools.DGPreview.Render -logFile -
// Output: unity/Builds/dg-preview/t_<sec>.png (+ portrait_<sec>.png, side_<sec>.png, phone_<sec>.png / low_<sec>.png
// = fixed views of the whole page with the desert set, as a child holding the phone would see it). Effects are not drawn (their meshes are built in
// LateUpdate, which edit mode does not run); everything else is the real runtime code path.
using System.IO;
using DoodLive.DavidGoliath;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace DoodLive.EditorTools
{
    public static class DGPreview
    {
        const float Scale = 0.3f;
        static readonly float[] Times = { 0.5f, 3.0f, 9.0f, 20.0f, 28.0f, 30.0f, 33.0f, 41.0f, 54.5f, 55.9f, 60.0f, 69.5f, 71.5f, 72.9f, 73.3f, 75.0f, 77.0f, 81.0f, 86.0f, 88.9f };

        [MenuItem("DoodLive/David & Goliath/Render preview frames")]
        public static void Render()
        {
            EditorSceneManager.OpenScene("Assets/DoodLive/Scenes/DoodLive.unity");
            var ctl = Object.FindFirstObjectByType<ARColoringController>();
            var story = ctl ? ctl.story : null;
            if (!story) { Debug.LogError("DG preview: no DGDirector in the scene (run Setup)"); if (Application.isBatchMode) EditorApplication.Exit(1); return; }
            foreach (var c in Object.FindObjectsByType<Camera>(FindObjectsSortMode.None)) c.enabled = false;
            if (ctl.angel) ctl.angel.gameObject.SetActive(false);   // the controller hides her at Start; edit mode has no Start
            if (ctl.packs != null) foreach (var p in ctl.packs) if (p) p.gameObject.SetActive(false);   // story packs share the origin
            var cam = new GameObject("DGPreviewCam").AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color32(0x9C, 0x6B, 0x45, 0xFF);
            cam.nearClipPlane = 0.01f; cam.farClipPlane = 30;
            story.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            story.transform.localScale = Vector3.one * Scale;   // device size (demo holder 0.3 m per art width), so shadows match the phone
            story.gameObject.SetActive(true);
            foreach (var m in ctl.dgMaterials) m.SetTexture("_BaseMap", ctl.dgDemoTexture);
            story.EditorInit();
            // edit mode has no player loop, so skinning would stay at its first pose; recompute bone matrices per render
            foreach (var smr in story.GetComponentsInChildren<SkinnedMeshRenderer>(true)) smr.forceMatrixRecalculationPerRender = true;
            story.ShowDemoPage(true);
            story.cinematic = cam;
            string dir = Path.GetFullPath("Builds/dg-preview"); Directory.CreateDirectory(dir);
            foreach (var f in Directory.GetFiles(dir, "*.png")) File.Delete(f);
            void Shot(string name, int w, int h)
            {
                var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = 4 };
                cam.targetTexture = rt; cam.aspect = w / (float)h;
                story.EditorStep(0);                 // re-run the camera with this aspect
                cam.Render();
                var prev = RenderTexture.active; RenderTexture.active = rt;
                var tex = new Texture2D(w, h, TextureFormat.RGB24, false); tex.ReadPixels(new Rect(0, 0, w, h), 0, 0); tex.Apply();
                RenderTexture.active = prev; cam.targetTexture = null;
                File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
                Object.DestroyImmediate(tex); rt.Release(); Object.DestroyImmediate(rt);
            }
            void ShotFixed(string name, int w, int h)
            {   // render without letting the shot-list camera move the camera
                var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = 4 };
                cam.targetTexture = rt; cam.aspect = w / (float)h; cam.Render();
                var prev = RenderTexture.active; RenderTexture.active = rt;
                var tex = new Texture2D(w, h, TextureFormat.RGB24, false); tex.ReadPixels(new Rect(0, 0, w, h), 0, 0); tex.Apply();
                RenderTexture.active = prev; cam.targetTexture = null;
                File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
                Object.DestroyImmediate(tex); rt.Release(); Object.DestroyImmediate(rt);
            }
            story.Begin();
            float now = 0; const float dt = 1f / 30f;
            foreach (var T in Times)
            {
                while (now + dt <= T + 1e-4f) { story.EditorStep(dt); now += dt; }
                Shot($"t_{T:00.0}", 960, 540);
                if (T == 9.0f || T == 41.0f || T == 72.9f || T == 86.0f) Shot($"portrait_{T:00.0}", 540, 960);
                if (T == 0.5f || T == 30.0f || T == 55.9f || T == 60.0f || T == 75.0f || T == 77.0f || T == 86.0f)
                {   // "phone" view: what a child holding the phone over the page sees (desert rising from the page, §11.13)
                    story.cinematic = null;
                    var st = story.transform;
                    cam.transform.position = st.TransformPoint(new Vector3(0.08f, 0.95f, 1.15f));   // local +x = viewer's left
                    cam.transform.LookAt(st.TransformPoint(new Vector3(0.08f, 0.05f, -0.50f))); cam.fieldOfView = 55;
                    ShotFixed($"phone_{T:00.0}", 540, 960);
                    cam.transform.position = st.TransformPoint(new Vector3(-0.30f, 0.90f, 1.10f));   // phone moved to the right
                    cam.transform.LookAt(st.TransformPoint(new Vector3(-0.05f, 0.05f, -0.50f))); cam.fieldOfView = 55;
                    ShotFixed($"right_{T:00.0}", 540, 960);
                    cam.transform.position = st.TransformPoint(new Vector3(-0.15f, 0.30f, 0.95f));
                    cam.transform.LookAt(st.TransformPoint(new Vector3(0.05f, 0.18f, -0.30f))); cam.fieldOfView = 45;
                    ShotFixed($"low_{T:00.0}", 960, 540);
                    story.cinematic = cam;
                }
                if (T == 54.5f || T == 55.9f || T == 86.0f || T == 41.0f)
                {   // side close-up of David (checks the skinned pose, not just the bones)
                    story.cinematic = null;
                    var dp = story.david.transform.position;
                    cam.transform.position = dp + story.transform.TransformVector(new Vector3(-0.6f, 0.12f, 0.15f));
                    cam.transform.LookAt(dp + Vector3.up * 0.1f * Scale); cam.fieldOfView = 30;
                    var rt = new RenderTexture(640, 640, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB); cam.targetTexture = rt; cam.aspect = 1; cam.Render();
                    var prev = RenderTexture.active; RenderTexture.active = rt; var tex = new Texture2D(640, 640, TextureFormat.RGB24, false); tex.ReadPixels(new Rect(0, 0, 640, 640), 0, 0); tex.Apply();
                    RenderTexture.active = prev; cam.targetTexture = null; File.WriteAllBytes(Path.Combine(dir, $"side_{T:00.0}.png"), tex.EncodeToPNG());
                    story.cinematic = cam;
                }
                var d = story.david; var g = story.goliath;
                Debug.Log($"DG preview t={story.Now:F2} shot={story.Shot?.id} david {d.ClipName(d.cur)} pos=({d.pos.x:F3},{d.pos.y:F3}) yaw={d.yaw:F0} | goliath {g.ClipName(g.cur)} pos=({g.pos.x:F3},{g.pos.y:F3}) yaw={g.yaw:F0} | line={story.Line?.id} stone={(d.stone ? d.stone.enabled : false)} | david hips y={story.transform.InverseTransformPoint(d.Bone("hips").position).y:F3} head y={story.transform.InverseTransformPoint(d.Bone("head").position).y:F3} | shinL y={story.transform.InverseTransformPoint(d.Bone("shinL").position).y:F3} footL y={story.transform.InverseTransformPoint(d.Bone("footL").position).y:F3} footR y={story.transform.InverseTransformPoint(d.Bone("footR").position).y:F3} thighL rot={d.Bone("thighL").localRotation.eulerAngles} | goliath head y={story.transform.InverseTransformPoint(g.Bone("head").position).y:F3} | desert stones shown {(story.desertStones == null ? 0 : System.Linq.Enumerable.Count(story.desertStones, r => r && r.enabled))}/{story.desertStones?.Length ?? 0}");
            }
            story.Stop();
            Debug.Log($"DG preview: {Times.Length} frames -> {dir}");
        }

        // ---------------------------------------------------------------- effects (2026-12-05 redesign, FX.md)
        // Same scene and timeline as Render, but with effects on: edit mode has no LateUpdate, so every step also calls
        // DGFx.EditorTick. Then each effect alone in an empty "gallery" on a cream background, like the design sheet.
        // Output: unity/Builds/dg-fx/t_<sec>.png, phone_<sec>.png, gallery_<id>.png.
        static readonly float[] FxTimes = { 1.55f, 43.0f, 56.6f, 66.5f, 73.4f, 75.3f, 75.62f, 76.2f, 78.0f, 80.0f, 84.0f, 89.5f };

        [MenuItem("DoodLive/David & Goliath/Render effect frames")]
        public static void RenderFx()
        {
            EditorSceneManager.OpenScene("Assets/DoodLive/Scenes/DoodLive.unity");
            var ctl = Object.FindFirstObjectByType<ARColoringController>();
            var story = ctl ? ctl.story : null;
            if (!story) { Debug.LogError("DG fx preview: no DGDirector in the scene (run Setup)"); if (Application.isBatchMode) EditorApplication.Exit(1); return; }
            foreach (var c in Object.FindObjectsByType<Camera>(FindObjectsSortMode.None)) c.enabled = false;
            if (ctl.angel) ctl.angel.gameObject.SetActive(false);
            if (ctl.packs != null) foreach (var p in ctl.packs) if (p) p.gameObject.SetActive(false);   // the other stories share the origin
            var cam = new GameObject("DGPreviewCam").AddComponent<Camera>();
            cam.tag = "MainCamera";   // the effects face Camera.main
            cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color32(0x9C, 0x6B, 0x45, 0xFF);
            cam.nearClipPlane = 0.01f; cam.farClipPlane = 30;
            story.transform.SetPositionAndRotation(Vector3.zero, Quaternion.identity);
            story.transform.localScale = Vector3.one * Scale;
            story.gameObject.SetActive(true);
            foreach (var m in ctl.dgMaterials) m.SetTexture("_BaseMap", ctl.dgDemoTexture);
            // the director swaps face decals on the shared materials; put them back at the end, or the editor saves the
            // last faces (david_pray / goliath_down) into dg_david.mat / dg_goliath.mat on quit
            var decals = new Texture[ctl.dgMaterials.Length];
            for (int i = 0; i < decals.Length; i++) if (ctl.dgMaterials[i] && ctl.dgMaterials[i].HasProperty("_DecalMap")) decals[i] = ctl.dgMaterials[i].GetTexture("_DecalMap");
            story.EditorInit();
            story.fxEnabled = true;
            foreach (var smr in story.GetComponentsInChildren<SkinnedMeshRenderer>(true)) smr.forceMatrixRecalculationPerRender = true;
            story.ShowDemoPage(true);
            story.cinematic = cam;
            string dir = Path.GetFullPath("Builds/dg-fx"); Directory.CreateDirectory(dir);
            foreach (var f in Directory.GetFiles(dir, "*.png")) File.Delete(f);
            void Save(string name, int w, int h)
            {
                var rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB) { antiAliasing = 4 };
                cam.targetTexture = rt; cam.aspect = w / (float)h;
                DGFx.EditorTick(0);   // rebuild the billboards for this camera
                cam.Render();
                var prev = RenderTexture.active; RenderTexture.active = rt;
                var tex = new Texture2D(w, h, TextureFormat.RGB24, false); tex.ReadPixels(new Rect(0, 0, w, h), 0, 0); tex.Apply();
                RenderTexture.active = prev; cam.targetTexture = null;
                File.WriteAllBytes(Path.Combine(dir, name + ".png"), tex.EncodeToPNG());
                Object.DestroyImmediate(tex); rt.Release(); Object.DestroyImmediate(rt);
            }
            story.Begin();
            float now = 0; const float dt = 1f / 30f;
            foreach (var T in FxTimes)
            {
                while (now + dt <= T + 1e-4f) { story.EditorStep(dt); DGFx.EditorTick(dt); now += dt; }
                cam.aspect = 16f / 9f; story.EditorStep(0);   // shot-list camera for this aspect
                Save($"t_{T:00.00}", 960, 540);
                story.cinematic = null;
                var st = story.transform;
                cam.transform.position = st.TransformPoint(new Vector3(0.08f, 0.95f, 1.15f));   // the child's phone over the page
                cam.transform.LookAt(st.TransformPoint(new Vector3(0.08f, 0.05f, -0.50f))); cam.fieldOfView = 55;
                Save($"phone_{T:00.00}", 540, 960);
                story.cinematic = cam;
                Debug.Log($"DG fx preview t={story.Now:F2} shot={story.Shot?.id} live fx: {string.Join(", ", DGFx.LiveIds)}");
            }
            story.Stop();
            DGFx.StopAll();

            // gallery: every effect alone, 0.3 m per art width, cream background
            story.gameObject.SetActive(false);
            story.cinematic = null;
            var gal = new GameObject("FxGallery").transform;
            gal.position = new Vector3(50, 0, 0); gal.localScale = Vector3.one * Scale;
            var anchor = new GameObject("anchor").transform; anchor.SetParent(gal, false);
            DGFx.Stage = gal; DGFx.ShakeTarget = null;
            cam.backgroundColor = new Color32(0xF5, 0xEE, 0xDF, 0xFF);
            var items = new (string id, float dur, float at, Vector3 pos, Vector3 look, float dist)[]
            {
                ("dust_puff", 0.6f, 0.24f, new Vector3(0, 0.01f, 0), new Vector3(0, 0.05f, 0), 0.7f),
                ("ground_shake", 0.8f, 0.30f, new Vector3(0, 0.01f, 0), new Vector3(0, 0.04f, 0), 0.8f),
                ("memory_lion_bear", 3.8f, 2.2f, new Vector3(-0.03f, 0.12f, 0), new Vector3(0, 0.26f, 0), 0.75f),
                ("brook_ripple", 2.4f, 0.65f, new Vector3(0, 0.03f, 0), new Vector3(0, 0.05f, 0), 0.6f),
                ("waterfall_foam", 8f, 2.0f, new Vector3(0, 0, 0), new Vector3(0, 0.06f, 0), 0.75f),
                ("faith_glow", 5.6f, 2.6f, new Vector3(0, 0.2f, 0), new Vector3(0, 0.18f, 0), 0.9f),
                ("sling_trail", 2.4f, 1.0f, new Vector3(0, 0.25f, 0), new Vector3(0, 0.25f, 0), 0.7f),
                ("stone_trail", 0.5f, 0.3f, Vector3.zero, new Vector3(0.05f, 0.27f, 0), 0.8f),
                ("hit_flash", 0.4f, 0.12f, new Vector3(0, 0.2f, 0), new Vector3(0, 0.2f, 0), 0.8f),
                ("dizzy_stars", 1.0f, 0.5f, new Vector3(0, 0.12f, 0), new Vector3(0, 0.17f, 0), 0.55f),
                ("golden_rays", 4.0f, 2.0f, new Vector3(0, 0, 0), new Vector3(0, 0.4f, 0), 1.6f),
                ("confetti", 3.0f, 1.6f, new Vector3(0, 0.25f, 0), new Vector3(0, 0.22f, 0), 1.1f),
                ("dust_burst", 1.6f, 0.5f, new Vector3(0, 0.08f, 0), new Vector3(0, 0.05f, 0), 1.3f),
            };
            Vector3 Path3(string id, float t, Vector3 basePos)
            {
                if (id == "sling_trail") { float a = t * Mathf.PI * 2f * 2f; return basePos + new Vector3(0.09f * Mathf.Cos(a), 0.05f * Mathf.Sin(a), 0.075f * Mathf.Sin(a)); }   // windup circle, tilted toward the viewer
                if (id == "stone_trail") { float k = Mathf.Clamp01(t / 0.45f); return Vector3.Lerp(new Vector3(-0.3f, 0.18f, 0), new Vector3(0.35f, 0.34f, 0), k) + Vector3.up * (0.08f * Mathf.Sin(k * Mathf.PI)); }
                return basePos;
            }
            foreach (var it in items)
            {
                anchor.localPosition = Path3(it.id, 0, it.pos);
                cam.transform.position = gal.TransformPoint(it.look + new Vector3(0.12f, 0.28f, 1f).normalized * it.dist);
                cam.transform.LookAt(gal.TransformPoint(it.look)); cam.fieldOfView = 40;
                DGFx.Spawn(it.id, anchor, it.dur, 777);
                DGFx.EditorTick(0);   // start (t = 0)
                for (float t = dt; t <= it.at + 1e-4f; t += dt) { anchor.localPosition = Path3(it.id, t, it.pos); DGFx.EditorTick(dt); }
                Save($"gallery_{it.id}", 480, 360);
                DGFx.StopAll();
            }
            Object.DestroyImmediate(gal.gameObject);
            for (int i = 0; i < decals.Length; i++) if (decals[i]) ctl.dgMaterials[i].SetTexture("_DecalMap", decals[i]);
            Debug.Log($"DG fx preview: {FxTimes.Length} timeline moments + {items.Length} gallery cells -> {dir}");
        }
    }
}
