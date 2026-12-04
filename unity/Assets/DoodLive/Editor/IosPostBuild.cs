// After the iOS export: the Xcode project's view asks for a plain (non-sRGB) Metal backbuffer, like the A53's.
// Why (LESSONS L67): with an sRGB backbuffer the hardware encodes everything the IMGUI layer draws a second time, so the
// shelf, parchment and buttons came out milky on every iPhone and iPad ((17,33,69) leather showed as (72,100,141)).
// With a plain backbuffer IMGUI is right; the 3D camera then renders into a linear texture that
// Platform/IosDisplayFix.cs encodes onto the screen under the UI.
#if UNITY_IOS
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace DoodLive.EditorTools
{
    public sealed class IosPostBuild : IPostprocessBuildWithReport
    {
        public int callbackOrder => 100;
        const string From = ".srgb                   = UnityGetSRGBRequested(),";
        const string To = ".srgb                   = 0,   // DoodLive: plain backbuffer (Editor/IosPostBuild.cs, LESSONS L67)";

        public void OnPostprocessBuild(BuildReport report)
        {
            if (report.summary.platform != BuildTarget.iOS) return;
            var path = Path.Combine(report.summary.outputPath, "Classes/UI/UnityView.mm");
            var s = File.ReadAllText(path);
            if (s.Contains(To)) return;
            if (!s.Contains(From)) throw new BuildFailedException("DoodLive iOS: UnityView.mm no longer has the .srgb line to patch (Unity upgrade?): see Editor/IosPostBuild.cs");
            File.WriteAllText(path, s.Replace(From, To));
            Debug.Log("DoodLive iOS: plain (non-sRGB) backbuffer set in Classes/UI/UnityView.mm");
        }
    }
}
#endif
