// iOS colour fix, the player side (LESSONS L67). Editor/IosPostBuild.cs gives the iOS build a plain (non-sRGB)
// backbuffer so the IMGUI layer shows its colours as drawn (as on the A53). The engine still believes the screen
// encodes to sRGB, so URP would hand it linear 3D colours (too dark). Here the 3D camera renders into a linear texture
// instead, and DrawBehindGui() puts it on the screen, sRGB-encoded by Resources/Shaders/EncodeBlit, before any UI.
// Everywhere else this does nothing.
using UnityEngine;

namespace DoodLive.Platform
{
    public sealed class IosDisplayFix : MonoBehaviour
    {
        Camera cam;
        RenderTexture rt;
        Material encode;
        public static IosDisplayFix Instance { get; private set; }

        public static void Attach(Camera camera)
        {
#if UNITY_IOS && !UNITY_EDITOR
            if (!camera || camera.GetComponent<IosDisplayFix>()) return;
            var shader = Resources.Load<Shader>("Shaders/EncodeBlit");
            if (!shader || !shader.isSupported) { Debug.LogWarning("DoodLive colour fix: EncodeBlit shader missing"); return; }
            Instance = camera.gameObject.AddComponent<IosDisplayFix>();
            Instance.cam = camera; Instance.encode = new Material(shader);
            Instance.Fit();
            Debug.Log($"DoodLive colour fix on: 3D into a linear {Instance.rt.width}x{Instance.rt.height} texture");
#endif
        }

        void Fit()
        {
            int w = Screen.width, h = Screen.height;
            if (rt && rt.width == w && rt.height == h) return;
            if (cam) cam.targetTexture = null;
            if (rt) { rt.Release(); Destroy(rt); }
            rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear) { name = "Scene (linear)" };
            rt.Create();
            cam.targetTexture = rt;
        }

        void Update() => Fit();   // rotation: a new size

        /// <summary>Call first thing in OnGUI: draws the 3D frame (sRGB-encoded) under the UI on a Repaint.</summary>
        public void DrawBehindGui()
        {
            if (Event.current.type != EventType.Repaint || !rt) return;
            Graphics.DrawTexture(new Rect(0, 0, Screen.width, Screen.height), rt, encode);
        }

        void OnDestroy()
        {
            if (cam) cam.targetTexture = null;
            if (rt) { rt.Release(); Destroy(rt); }
        }
    }
}
