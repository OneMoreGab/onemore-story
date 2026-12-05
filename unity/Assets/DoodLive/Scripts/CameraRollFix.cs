// Keeps the AR camera the same way up as the phone really is.
//
// iPhone, 2026-12-01 (owner, portrait in the hand: 「我往右，它就往下」): the camera pose ARKit hands over was rolled a
// quarter turn about the lens, as if the screen were landscape, while the picture behind was drawn for portrait. Every
// world point then lands a quarter turn away on the screen: the stage looked turned 90 degrees and too big, and the
// scan read its colours from the wrong place.
//
// The phone's own gravity sensor says which way is down on the screen; the AR world's Y axis is gravity too. This
// compares the two, and when they disagree by a steady multiple of 90 degrees it rolls the camera back, right after the
// pose driver has written the raw pose. No disagreement, no change: on phones whose
// pose is right (every Android tested) this does nothing.
using UnityEngine;

namespace DoodLive
{
    [DefaultExecutionOrder(20000)]
    public class CameraRollFix : MonoBehaviour
    {
        /// <summary>The roll being applied, degrees (0, 90, 180 or 270).</summary>
        public static int Roll { get; private set; }
        const string Key = "camRoll2";   // "camRoll" held rolls measured with the double-turned gravity (L68): dropped
        Quaternion lastSet; bool has; float votesFor; int candidate; float nextLog;
        public UnityEngine.XR.ARFoundation.ARSession session;

        // after every input update (the pose driver writes the raw pose in the same event, and subscribed first)
        // the last measured roll is kept between launches: without it the first 0.4 s of every AR start used the raw
        // pose, and a stage placed in that moment faced the wrong way (iPhone log, 2026-12-01)
        void Awake() { Roll = PlayerPrefs.GetInt(Key, 0); candidate = Roll; }
        void OnEnable() { UnityEngine.InputSystem.InputSystem.onAfterUpdate += Apply; }
        void OnDisable() { UnityEngine.InputSystem.InputSystem.onAfterUpdate -= Apply; }
        void LateUpdate() { Measure(); Apply(); }

        bool Live => session && session.enabled && UnityEngine.XR.ARFoundation.ARSession.state == UnityEngine.XR.ARFoundation.ARSessionState.SessionTracking;

        void Apply()
        {
            if (Roll == 0 || !Live) { has = false; return; }
            var t = transform;
            if (has && t.localRotation == lastSet) return;          // already rolled this pose
            t.localRotation = t.localRotation * Quaternion.Euler(0, 0, Roll);
            lastSet = t.localRotation; has = true;
        }

        // Raw pose = the pose with our own roll taken off again.
        Quaternion Raw => has && transform.localRotation == lastSet ? transform.localRotation * Quaternion.Euler(0, 0, -Roll) : transform.localRotation;

        void Measure()
        {
            if (!Live) { votesFor = 0; return; }
            Vector3 a = Input.acceleration; Vector2 g = new Vector2(a.x, a.y);   // gravity on the screen: x right, y up
            // Unity has already turned the reading to the screen's orientation (Input.compensateSensors, on by default;
            // iOS: UnityReorientVector3 in iPhone_Sensors.mm). Turning it again put landscape 90 degrees off and made
            // this "fix" roll a right pose by 270 (iPad, landscape, 2026-12-05, LESSONS L68).
            if (!Input.compensateSensors)
                switch (Screen.orientation)
                {
                    case ScreenOrientation.LandscapeLeft: g = new Vector2(-a.y, a.x); break;
                    case ScreenOrientation.LandscapeRight: g = new Vector2(a.y, -a.x); break;
                    case ScreenOrientation.PortraitUpsideDown: g = new Vector2(-a.x, -a.y); break;
                }
            var parent = transform.parent ? transform.parent.rotation : Quaternion.identity;
            Vector3 c3 = Quaternion.Inverse(parent * Raw) * Vector3.down; var c = new Vector2(c3.x, c3.y);   // where the raw pose thinks down is
            if (g.magnitude < 0.35f || c.magnitude < 0.35f) return;  // phone lying flat: gravity says nothing about roll
            float theta = Mathf.DeltaAngle(Mathf.Atan2(g.y, g.x) * Mathf.Rad2Deg, Mathf.Atan2(c.y, c.x) * Mathf.Rad2Deg);
            int q = ((Mathf.RoundToInt(theta / 90f) % 4) + 4) % 4 * 90;
            if (Mathf.Abs(Mathf.DeltaAngle(theta, q)) > 25) return;  // moving or shaking: not a clean reading
            if (q == candidate) votesFor += Time.unscaledDeltaTime; else { candidate = q; votesFor = 0; }
            if (votesFor > 0.4f && candidate != Roll)
            {
                Debug.Log($"DoodLive camera roll: the AR pose is {candidate} degrees off the phone's gravity ({Screen.orientation}, gravity {g}, pose down {c}); rolling the camera, was {Roll}");
                Roll = candidate; has = false; PlayerPrefs.SetInt(Key, Roll);
            }
            if (Time.unscaledTime > nextLog) { nextLog = Time.unscaledTime + 10f; Debug.Log($"DoodLive camera roll: {Roll} applied, measured {theta:0} ({Screen.orientation})"); }
        }
    }
}
