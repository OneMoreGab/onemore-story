#!/usr/bin/env python3
"""Score and sound effects for David & Goliath (docs/david-goliath/CONTRACT.md section 7, MUSIC.md).

Music is composed as MIDI (mido) and rendered with FluidSynth + macOS's General MIDI bank
(gs_instruments.dls, ships with CoreAudio). The five themes use the shared story engine tools/story/music_kit.py
(one stem per instrument, synthetic hall reverb); sting_hit keeps the single-MIDI renderer below.
Sound effects that General MIDI has no good patch for are synthesised here with numpy/scipy.

Every name comes from assets/david-goliath/timeline.json: each `music.cue` and `sfx.id` there must exist
after a run (the script asserts it). Music cue lengths follow the cue spans in the timeline plus a 0.6 s
crossfade tail (STORYBOARD: "a new cue crossfades out the previous one (0.6 s)").

Outputs (44.1 kHz mono 16-bit WAV + 96 kbps mono MP3 copies):
  assets/david-goliath/audio/music/<cue>.wav|.mp3   music, -20 LUFS integrated
  assets/david-goliath/audio/sfx/<id>.wav|.mp3      sfx, sample peak -3 dBFS
  assets/david-goliath/audio/music/cues.json        cue lengths, loudness, crossfade rule
  assets/david-goliath/audio/sfx/mix.json           sfx lengths, peaks, recommended playback gain
  assets/david-goliath/audio/preview_mix.mp3        rough full-length mix placed at timeline times
                                                    (voice clips are included when they exist)

Usage: python3 tools/make_dg_music.py [--skip-music] [--skip-sfx] [--skip-preview]
Needs: pip install mido numpy scipy; brew install fluid-synth ffmpeg
"""
import argparse, json, os, re, subprocess, sys, tempfile, warnings
import numpy as np
from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo
from scipy import signal
from scipy.io import wavfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "story"))
import music_kit as mk  # shared story engine: Score / Part stems, synthetic hall, dip EQ
from music_kit import mel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DG = f"{ROOT}/assets/david-goliath"
TIMELINE = f"{DG}/timeline.json"
MUSIC_DIR, SFX_DIR, VOICE_DIR = f"{DG}/audio/music", f"{DG}/audio/sfx", f"{DG}/audio/voice"
PREVIEW = f"{DG}/audio/preview_mix.mp3"
DLS = "/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls"
SR = 44100
XFADE = 0.6            # seconds, from STORYBOARD conventions
MUSIC_LUFS = -20.0     # CONTRACT section 7
SFX_PEAK_DB = -3.0     # CONTRACT section 7
warnings.filterwarnings("ignore", category=wavfile.WavFileWarning)  # FluidSynth writes a LIST chunk
RNG = np.random.default_rng(1617)  # 1 Samuel 16-17; fixed seed so reruns are byte-stable

# ----------------------------------------------------------------------------------------------- MIDI helpers
TPB = 480
N = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
def note(name):  # "F4" -> 65, "Bb2" -> 46, "C#3" -> 49
    return 12 * (int(name[-1]) + 1) + N[name[0]] + (1 if "#" in name else -1 if "b" in name[1:] else 0)

class Track:
    def __init__(self, mid, ch, program, name, vol=100, pan=64, reverb=60):
        self.t = MidiTrack(); mid.tracks.append(self.t); self.ch = ch; self.events = []
        self.t.append(MetaMessage("track_name", name=name, time=0))
        if ch != 9: self.t.append(Message("program_change", channel=ch, program=program, time=0))
        for cc, v in ((7, vol), (10, pan), (91, reverb)):
            self.t.append(Message("control_change", channel=ch, control=cc, value=v, time=0))
    def add(self, beat, pitch, dur, vel=90):
        if isinstance(pitch, str): pitch = note(pitch)
        on, off = int(round(beat * TPB)), int(round((beat + dur) * TPB))
        self.events.append((on, 1, pitch, max(1, min(127, int(vel))))); self.events.append((off, 0, pitch, 0))
    def chord(self, beat, pitches, dur, vel=80, spread=0):
        for k, p in enumerate(pitches): self.add(beat, p, dur, vel - k * spread)
    def finish(self):
        last = 0
        for tick, kind, pitch, vel in sorted(self.events, key=lambda e: (e[0], e[1])):
            self.t.append(Message("note_on" if kind else "note_off", channel=self.ch, note=pitch,
                                  velocity=vel, time=tick - last)); last = tick
        self.t.append(MetaMessage("end_of_track", time=0))

def new_mid(bpm):
    mid = MidiFile(ticks_per_beat=TPB); meta = MidiTrack(); mid.tracks.append(meta)
    meta.append(MetaMessage("set_tempo", tempo=bpm2tempo(bpm), time=0)); meta.append(MetaMessage("end_of_track", time=0))
    return mid

def finish_all(*tracks):
    for t in tracks: t.finish()

# GM programs (0-based) and GM drum keys used below
STRINGS, SLOW_STR, TREM_STR, PIZZ, HARP, CELLO, CBASS = 48, 49, 44, 45, 46, 42, 43
CHOIR, TRUMPET, TROMBONE, TUBA, HORN, BRASS = 52, 56, 57, 58, 60, 61
FLUTE, RECORDER, PANFLUTE, OBOE, BASSOON, CLARINET = 73, 74, 75, 68, 70, 71
CELESTA, GLOCK, XYLO, TIMPANI, TAIKO, ORCH_HIT = 8, 9, 13, 47, 116, 55
KICK, SNARE, CRASH, RIDE, TRIANGLE, TAMB = 36, 38, 49, 51, 81, 54

# ----------------------------------------------------------------------------------------------- music cues
# 2026-12-05 score (owner-approved designs in Hours 30-项目/onestoryalive-跨平台架构/music-demo/compose.py: goliath(),
# david() v2, victory()). Big adventure-score orchestration, every melody original. Two motifs carry the story:
#   STOMP (Goliath): heavy low steps with a rubbing semitone, D D Eb D | A A Bb A
#   LEAP  (David):   a rising fifth that stands up, A3 -> D4 -> A4; held back until the victory
# These cues use the shared story engine (tools/story/music_kit.py: one stem per instrument, synthetic hall). Each
# composer gets its cue dict and the timeline, and anchors its moments to timeline events (lines, sfx, acting), never
# to hard-coded seconds, so a retimed timeline moves the music with it. sting_hit keeps the older single-MIDI engine.
STOMP = [("D2", 1), ("D2", .5), ("Eb2", .5), ("D2", 1.5), ("A1", .5), ("A1", 2), ("Bb1", 1), ("A1", 1)]
DORIAN = {"Dm": ["D", "F", "A"], "C": ["C", "E", "G"], "Bb": ["Bb", "D", "F"], "G": ["G", "B", "D"],
          "Am": ["A", "C", "E"], "F": ["F", "A", "C"], "D": ["D", "F#", "A"], "A": ["A", "C#", "E"]}

def T(names, shift=0): return [mk.note(n) + shift for n in names]

def kit_score(c, tl, nominal_bpm, bpb=4, bars=None):
    s = mk.Score(mk.Ctx(tl, c["cue"], c["t"], c["span"], c["secs"], c["last"]), nominal_bpm, bpb)
    if bars is not None: assert s.bars == bars, f"{c['cue']}: plan needs {bars} bars, span gives {s.bars}"
    return s

def lock(s, beat, abs_t):
    """Set the tempo so the absolute timeline time abs_t falls exactly on `beat` of this cue."""
    s.bpm = beat * 60 / (abs_t - s.c.t); s.bars = s.span * s.bpm / 60 / s.bpb
    return s

def ev(tl, kind, t0, t1, **match):
    """Absolute time of the first `kind` event in [t0, t1] that matches (asserted: the music hangs on it)."""
    hits = [e["t"] for e in sorted(tl[kind], key=lambda e: e["t"]) if t0 - 1e-6 <= e["t"] <= t1 + 1e-6
            and all(e.get(k) == v for k, v in match.items())]
    assert hits, f"timeline has no {kind} {match} in {t0}-{t1}"
    return hits[0]

def theme_tension(c, tl):
    """Goliath, S01-S03. D minor, 8 bars (~67 bpm). Pressure that keeps growing: the first bars are only his footsteps
    (taiko/timpani land on the giant_step sfx) over a low D pedal; the STOMP motif in low brass under his challenge;
    the full STOMP in octaves with an orchestra hit for "three metres tall"; then a sinking chord plan (Dm Eb Bbm A)
    while the soldiers are afraid, thinning out in the last bar on an unresolved A for the shepherd to take over."""
    mk.seed("dg_theme_tension")
    s = kit_score(c, tl, 64, 4, bars=8); B = 4
    tuba = s.part("tuba", mk.TUBA, gain_db=1, send=0.35); trb = s.part("trombones", mk.TROMBONE, gain_db=-1, send=0.4)
    horn = s.part("horns", mk.HORN, gain_db=-3, send=0.5); tpt = s.part("trumpets", mk.TRUMPET, gain_db=-8, send=0.5)
    cb = s.part("contrabass", mk.CBASS, gain_db=2, send=0.3); vc = s.part("celli", mk.CELLO, gain_db=-1, send=0.35)
    trem = s.part("high tremolo", mk.TREM_STR, gain_db=-10, send=0.6); choir = s.part("low choir", mk.CHOIR, gain_db=-5, send=0.6)
    timp = s.part("timpani", mk.TIMPANI, gain_db=1, send=0.4); taiko = s.part("taiko", mk.TAIKO, gain_db=2, send=0.45)
    hit = s.part("orch hit", mk.ORCH_HIT, gain_db=-8, send=0.5); kit = s.part("drums", mk.DRUMS, gain_db=-4, send=0.4)

    def heartbeat(bar, vel=100):                             # boom .. boom-boom
        b = bar * B
        taiko.add(b, "C2", 1, vel); taiko.add(b + 2.5, "C2", .5, vel - 18); taiko.add(b + 3, "C2", 1, vel - 6)
        timp.add(b, "D2", 1.5, vel - 10); timp.add(b + 3, "A1", 1, vel - 20)

    # bars 0-1 (S01, narrator): the ground shakes. Drums on Goliath's actual footsteps, low D pedal swelling
    for k, t in enumerate(t for t in (e["t"] for e in tl["sfx"] if e["id"] == "giant_step") if c["t"] <= t < c["t"] + 2 * s.sec(B)):
        b = s.at(t); taiko.add(b, "C2", 1, 88 + 6 * k); timp.add(b, "D2", 1.2, 80 + 6 * k)
    taiko.add(B + 2.5, "C2", .5, 80); taiko.add(B + 3, "C2", 1, 94); timp.add(B + 3, "A1", 1, 82)
    cb.add(0, "D1", 8, 70); vc.add(4, "D2", 4, 58); cb.ramp(0, 8, 11, 60, 115)
    trem.add(4, "A5", 4, 40); choir.chord(B, T(["D3", "A3"]), 4, 52); timp.add(B + 1.5, "D2", 1, 66)   # no gap before the pickup

    # bars 2-3 (S02, "I am Goliath!"): the STOMP in tuba / trombones / basses; low choir D minor, then the Eb rub
    mel(tuba, 2 * B, STOMP, vel=104); mel(trb, 2 * B, STOMP, vel=90, shift=12); mel(cb, 2 * B, STOMP, vel=96, shift=-12)
    heartbeat(2, 100); heartbeat(3, 102)
    choir.chord(2 * B, T(["D3", "A3", "D4"]), 4, 62); choir.chord(3 * B, T(["Eb3", "Bb3", "D4"]), 4, 68)
    trem.add(2 * B, "A5", 4, 50); trem.add(3 * B, "Bb5", 4, 56)

    # bars 4-5 ("almost three metres tall", the roar): full STOMP in octaves, hit on the downbeat, taiko eighths
    b = 4 * B
    mel(tuba, b, STOMP, vel=118); mel(trb, b, STOMP, vel=110, shift=12); mel(horn, b, STOMP, vel=104, shift=24)
    mel(tpt, b, STOMP, vel=92, shift=36); mel(cb, b, STOMP, vel=110, shift=-12); mel(vc, b, STOMP, vel=100)
    hit.chord(b, T(["D3", "A3", "D4"]), 1, 108); kit.add(b, mk.CRASH, 2, 104); kit.add(b, mk.BDRUM, 1, 116)
    for bb in (4, 5):
        for e in range(8): taiko.add(bb * B + e * .5, "C2", .5, 114 if e % 2 == 0 else 88)
        timp.add(bb * B, "D2", 1, 114); timp.add(bb * B + 2, "A1", 1, 102)
    choir.chord(b, T(["D3", "A3", "D4", "F4"]), 4, 88); choir.chord(b + 4, T(["Eb3", "Bb3", "Eb4", "G4"]), 2, 92)
    choir.chord(b + 6, T(["D3", "A3", "D4", "F4"]), 2, 94)
    trem.add(b, "D6", 4, 64); trem.add(b + 4, "Eb6", 2, 70); trem.add(b + 6, "D6", 2, 72)

    # bars 6-7 (S03, the armies are afraid): a sinking chord plan, two beats each, horn stabs, roots sink in the tuba
    plan = [("D2", ["D3", "F3", "A3"]), ("Eb2", ["Eb3", "G3", "Bb3"]), ("Bb1", ["Db3", "F3", "Bb3"]), ("A1", ["C#3", "E3", "A3"])]
    for i, (root, ch) in enumerate(plan):
        b = 6 * B + 2 * i; last = i == 3; v = 92 - 6 * i
        horn.chord(b, T(ch), 1.0, v); horn.chord(b + 1.5, T(ch), .5, v - 10)
        choir.chord(b, T(ch, -12) + T(ch[-1:]), 2 if not last else 3.5, 74 - 4 * i)
        tuba.add(b, root, 1.9 if not last else 3.5, 100 - 6 * i); cb.add(b, root, 1.9 if not last else 3.5, 96 - 6 * i, shift=-12)
        trem.add(b, ch[-1].replace("3", "5"), 2 if not last else 3.5, 62 - 4 * i)
        timp.add(b, root, 1, 92 - 8 * i)
    for e in range(8): taiko.add(6 * B + e * .5, "C2", .5, (104 if e % 4 == 0 else 80))
    taiko.add(7 * B, "C2", 1, 84); taiko.add(7 * B + 2, "C2", 1, 70)
    vc.ramp(6 * B, 8 * B, 11, 120, 70)
    # the last bar empties out: an A pedal and a soft timpani roll carry the 0.6 s crossfade
    vc.add(7 * B + 2, "A2", 3, 66); cb.add(7 * B + 2, "A1", 3, 64)
    for k in range(10): timp.add(7 * B + 2 + k * .25, "A1", .25, 54 - 2 * k)
    return s

def _pulse(s, parts, bar, ch, vel=62, busy=False, light=False):
    """David's footsteps (from david() v2): bass on 1/3/4, celli walking eighths; busy adds violins, taiko and a snare."""
    cb, strl, strh, taiko, kit = parts; b = bar * 4; V = DORIAN[ch]; root = V[0]
    cb.add(b, root + "2", 1.6, vel + 8)
    if not light: cb.add(b + 2, root + "2", .8, vel); cb.add(b + 3, V[2] + "2", .8, vel - 6)
    pat = [0, 2, 0, 2, 0, 2, 1, 2]
    for e in range(8):
        strl.add(b + e * .5, mk.note(V[pat[e]] + "3"), .22 if light else .34, vel - 6 + (8 if e == 0 else 0) - (4 if light else 0))
    if busy:
        hi = [mk.note(n + "4") for n in V]
        for e in range(8): strh.add(b + e * .5, hi[[0, 1, 2, 1, 0, 1, 2, 1][e]], .3, vel - 12)
        taiko.add(b, "C2", .5, 82); taiko.add(b + 2.5, "C2", .5, 70)
        mk.groove(kit, b, "x...x...x.x.x...", .25, {"x": (mk.SNARE, 34)})
    elif not light:
        taiko.add(b, "C2", .5, 66)

THEME = [("A3", .5), ("D4", 1.5), ("A4", 1.5), ("C5", .5), ("B4", 1), ("A4", .5), ("G4", .5), ("A4", 2),
         ("F4", 1), ("G4", .5), ("A4", .5), ("C5", 1), ("B4", 1), ("A4", 3), (None, 1)]
THEME2 = [("A3", .5), ("D4", 1.5), ("A4", 1.5), ("C5", .5), ("D5", 1.5), ("C5", .5), ("B4", 1), ("A4", 1),
          ("G4", 1), ("A4", .5), ("B4", .5), ("C5", 1), ("E4", 1), ("D4", 3), (None, 1)]

def theme_shepherd(c, tl):
    """David, S04-S06. david() v2: D dorian, 14 bars (~106 bpm), horn over walking celli, courage held back.
    bars 0-1 held breath, the horn alone states the LEAP | 2-5 THEME over the walk (David volunteers, Saul doubts) |
    6-9 THEME2, the pulse fills in (lion, bear, "the LORD saved me") | 10 horn tag, pulse thins (the armour comes off) |
    11-12 by the brook: light celli, flute LEAP, celesta drops on the splash and the five stones |
    13 no cadence: open fifth A-E over a soft timpani roll, waiting for the giant."""
    mk.seed("dg_theme_shepherd")
    s = kit_score(c, tl, 104, 4, bars=14); B = 4
    horn = s.part("horn solo", mk.HORN, gain_db=-1, send=0.45); trb = s.part("low brass", mk.TROMBONE, gain_db=-9, send=0.4)
    strh = s.part("violins", mk.STRINGS, gain_db=-7, send=0.45, human=0.004)
    strl = s.part("celli", mk.CELLO, gain_db=-3, send=0.35, human=0.004)
    cb = s.part("bass", mk.CBASS, gain_db=-2, send=0.3); fl = s.part("flute", mk.FLUTE, gain_db=-9, send=0.5)
    timp = s.part("timpani", mk.TIMPANI, gain_db=-5, send=0.4); taiko = s.part("taiko", mk.TAIKO, gain_db=-8, send=0.4)
    kit = s.part("drums", mk.DRUMS, gain_db=-13, send=0.35); cel = s.part("celesta", mk.CELESTA, gain_db=-10, send=0.6)
    P = (cb, strl, strh, taiko, kit)

    # bars 0-1: a held breath. low D pedal, a soft timpani pulse, the horn alone states the LEAP
    cb.add(0, "D2", 8, 54); strl.add(0, "A2", 8, 46); strh.add(0, "D4", 8, 34); strh.add(0, "A4", 8, 32)
    timp.add(0, "D2", 1, 64); timp.add(2, "D2", 1, 56); timp.add(4, "D2", 1, 68); timp.add(6, "A1", 1, 60)
    mel(horn, 0, [("A3", .5), ("D4", 1.5), ("A4", 4), (None, 2)], vel=82, vib=True)
    # bars 2-5: THEME on the horn over the walk; quiet, steady, sure
    for i, ch in enumerate(["Dm", "C", "Dm", "G"]): _pulse(s, P, 2 + i, ch, 58 + i)
    mel(horn, 2 * B, THEME, vel=84, vib=True)
    # bars 6-9: THEME2, the pulse fills in; flute doubles above, low brass underneath, still no cymbals
    for i, ch in enumerate(["Bb", "C", "Dm", "Dm"]): _pulse(s, P, 6 + i, ch, 64 + 2 * i, busy=True)
    mel(horn, 6 * B, THEME2, vel=92, vib=True); mel(fl, 6 * B, THEME2, vel=50, shift=12)
    mel(trb, 6 * B, [("Bb1", 4), ("C2", 4), ("D2", 8)], vel=58); timp.add(6 * B, "D2", 1, 76)
    # bar 10: the horn tag over F, the walk keeps going but lighter
    _pulse(s, P, 10, "F", 62)
    mel(horn, 10 * B, [("C5", 1.5), ("B4", .5), ("A4", 1), ("G4", 1)], vel=88, vib=True)
    # bars 11-12 (S06, the brook): light celli, the horn lands, the flute answers with the LEAP softly
    horn.add(11 * B, "A4", 3.5, 86); horn.vibrato(11 * B, 3.5)
    _pulse(s, P, 11, "C", 66, light=True); _pulse(s, P, 12, "Am", 64, light=True)
    strh.chord(11 * B, T(["C4", "E4", "G4"]), 4, 54); strh.chord(12 * B, T(["C4", "E4", "A4"]), 4, 52)
    mel(fl, 12 * B, [("A4", .5), ("D5", 1.5), ("A5", 2)], vel=68, vib=True)
    drops = ["A5", "C6", "D6", "E6", "G6", "A6"]               # one celesta drop per splash / stone, rising
    times = [e["t"] for e in tl["sfx"] if e["id"] in ("water_splash", "stone_clack") and c["t"] <= e["t"] <= c["t"] + c["span"]]
    for k, t in enumerate(sorted(times)): cel.add(s.at(t), drops[min(k, len(drops) - 1)], .6, 54 - 2 * k)
    # bar 13: no cadence. open fifth (A-E) over a soft roll: waiting for what comes next
    end = 13 * B
    for k in range(22): timp.add(end + k * .25, "A1", .25, 44 + k)
    strl.add(end, "A2", 5.5, 62); strl.add(end, "E3", 5.5, 58); cb.add(end, "A1", 5.5, 60)
    strh.add(end, "E4", 5.5, 44); strh.add(end, "A4", 5.5, 42); horn.add(end, "E4", 5.5, 68); horn.vibrato(end, 5.5)
    return s

def theme_faith(c, tl):
    """S07. Uneasy first part under Goliath's laugh and sneer (dg_13): low D minor tremolo, the STOMP head quoted
    softly by tuba and bassoon. From David's answer (dg_14) the LEAP rises step by step over Dm - F - G - A with
    walking celli, strings and a soft choir: brave, but it ends on the open A chord (no cadence) with a timpani
    roll into the battle."""
    mk.seed("dg_theme_faith")
    t14 = ev(tl, "lines", c["t"], c["t"] + c["span"], id="dg_14")
    s = lock(kit_score(c, tl, 72, 4), 5, t14)                # dg_14 lands on beat 5 (~71 bpm)
    trem = s.part("tremolo", mk.TREM_STR, gain_db=-8, send=0.55); tuba = s.part("tuba", mk.TUBA, gain_db=-6, send=0.4)
    bsn = s.part("bassoon", mk.BASSOON, gain_db=-6, send=0.4); harp = s.part("harp", mk.HARP, gain_db=-6, send=0.6)
    horn = s.part("horn", mk.HORN, gain_db=-1, send=0.45); strs = s.part("strings", mk.STRINGS, gain_db=-6, send=0.5, human=0.004)
    strl = s.part("celli", mk.CELLO, gain_db=-4, send=0.35, human=0.004); cb = s.part("bass", mk.CBASS, gain_db=-3, send=0.3)
    choir = s.part("choir", mk.CHOIR, gain_db=-8, send=0.65); timp = s.part("timpani", mk.TIMPANI, gain_db=-3, send=0.4)
    trb = s.part("trombones", mk.TROMBONE, gain_db=-9, send=0.4)
    # beats 0-5: the sneer. D minor tremolo with the Eb rub, the STOMP head soft and low
    trem.chord(0, T(["D3", "A3", "F4"]), 5, 50); trem.add(2, "Eb5", 3, 38); cb.add(0, "D2", 5, 58)
    head = [("D2", 1), ("D2", .5), ("Eb2", .5), ("D2", 1.5), ("A1", .5), ("A1", 1)]
    mel(tuba, 0, head, vel=78); mel(bsn, 0, head, vel=66, shift=12)
    timp.add(0, "D2", 1, 64); timp.add(3, "A1", 1, 56)
    for k, p in enumerate(["A3", "D4", "E4", "A4", "B4", "D5"]): harp.add(4.4 + k * .1, p, 1.2, 58 + 4 * k)  # turn toward brave
    # beats 5-12: the LEAP rises with resolve
    plan = [(5, "Dm", ["D3", "A3", "D4", "F4"], "D2", 2), (7, "F", ["F3", "A3", "C4", "F4"], "F2", 2),
            (9, "G", ["G3", "B3", "D4", "G4"], "G2", 1.5), (10.5, "A", ["A3", "C#4", "E4", "A4"], "A1", 2.4)]
    for i, (b, name, ps, root, d) in enumerate(plan):
        strs.chord(b, T(ps), d, 58 + 7 * i, 2); choir.chord(b, T(ps[1:], 12), d, 44 + 6 * i, 2)
        cb.add(b, root, d, 66 + 6 * i)
        V = DORIAN[name]; pat = [0, 2, 0, 2]
        for e in range(int(d * 2)): strl.add(b + e * .5, mk.note(V[pat[e % 4]] + "3"), .34, 58 + 5 * i + (8 if e == 0 else 0))
    mel(trb, 9, [("G2", 1.5), ("A2", 2.4)], vel=62)
    mel(horn, 5, [("A3", .5), ("D4", 1.5), ("A4", 1), ("C5", 1), ("B4", 1), ("D5", .5), ("E5", 2.4)], vel=92, vib=True)
    for k in range(16): timp.add(10.5 + k * .125, "A1", .12, 42 + 3 * k)   # roll, crescendo into the battle cue
    return s

def theme_battle(c, tl):
    """S08, the run and the sling. A driving eighth-note ostinato built on David's LEAP (fifth below - root - fifth
    above) climbs a step every 2 beats (D E F G A Bb) against Goliath's STOMP in tuba and trombones; snare roll
    crescendo; horns take the LEAP in long notes. At the release (sling_snap) everything lands on A major and holds a
    high string tremolo while the stone flies."""
    mk.seed("dg_theme_battle")
    rel = ev(tl, "sfx", c["t"], c["t"] + c["span"], id="sling_snap")
    s = lock(kit_score(c, tl, 144, 4), 12, rel)              # release on beat 12 (~141 bpm)
    ost = s.part("strings ostinato", mk.STRINGS, gain_db=-3, send=0.35, human=0.003)
    low = s.part("basses", mk.CBASS, gain_db=0, send=0.3); tuba = s.part("tuba", mk.TUBA, gain_db=-1, send=0.35)
    trb = s.part("trombones", mk.TROMBONE, gain_db=-4, send=0.4); horn = s.part("horns", mk.HORN, gain_db=-2, send=0.45)
    tpt = s.part("trumpets", mk.TRUMPET, gain_db=-6, send=0.45); timp = s.part("timpani", mk.TIMPANI, gain_db=-1, send=0.4)
    taiko = s.part("taiko", mk.TAIKO, gain_db=-3, send=0.4); kit = s.part("drums", mk.DRUMS, gain_db=-5, send=0.35)
    hi = s.part("high tremolo", mk.TREM_STR, gain_db=-5, send=0.6)
    steps = ["D", "E", "F", "G", "A", "Bb"]
    for i, r in enumerate(steps):
        b = i * 2; p = mk.note(r + "4")
        for e in range(4):                                    # eighths: fifth below - root - fifth above - root
            ost.add(b + e * .5, (p - 5, p, p + 7, p)[e], .4, 74 + 5 * i + (8 if e == 0 else 0))
        low.add(b, r + "2", 1.9, 84 + 5 * i)
        timp.add(b, (r + "2") if r not in ("A", "Bb") else (r + "1"), .4, 82 + 5 * i); taiko.add(b + 1, "C2", .5, 78 + 5 * i)
    mel(tuba, 0, STOMP, vel=110); mel(trb, 0, STOMP, vel=98, shift=12)    # Goliath charges against him
    mel(tuba, 8, [("D2", 1), ("D2", .5), ("Eb2", .5), ("D2", 2)], vel=112); mel(trb, 8, [("D3", 1), ("D3", .5), ("Eb3", .5), ("D3", 2)], vel=100)
    mel(horn, 6, [("A3", .5), ("D4", 1.5), ("A4", 2), ("Bb4", 2)], vel=104, vib=True)
    for k in range(int(12 / .125)): kit.add(k * .125, mk.SNARE, .1, 30 + k * .8)   # 32nd roll, crescendo
    kit.add(0, mk.CRASH, 1.5, 76)
    # the release: land on A major, hold a high tremolo while the stone flies (through the 0.6 s tail)
    hold = s.beat(c["secs"] - (rel - c["t"])) + .5
    hi.chord(12, T(["A5", "C#6", "E6"]), hold, 98, 0, 4); low.add(12, "A1", hold, 108)
    horn.chord(12, T(["A3", "C#4", "E4"]), hold, 100); tpt.chord(12, T(["E4", "A4"]), hold, 92)
    kit.add(12, mk.CRASH, 2.5, 110); timp.add(12, "A1", 1, 112)
    return s

def sting_hit(secs):
    """73.05 s one-shot: orchestra hit on the stone, dizzy xylophone wobble, a comic tumbling tuba slide (fall 74.0 s),
    a boom on the landing (75.2 s = 2.15 s into the cue), then silence until theme_victory (76.0 s)."""
    bpm = 120; mid = new_mid(bpm)                    # beat = 0.5 s
    hit = Track(mid, 0, ORCH_HIT, "orch hit", 112, 64, 50); timp = Track(mid, 1, TIMPANI, "timpani", 110, 64, 50)
    xylo = Track(mid, 2, XYLO, "xylophone", 84, 80, 60); tuba = Track(mid, 3, TUBA, "tuba", 100, 50, 40)
    drums = Track(mid, 9, 0, "drums", 100, 64, 60); bsn = Track(mid, 4, BASSOON, "bassoon", 80, 70, 50)
    hit.chord(0, [note("C4"), note("E4"), note("G4"), note("C5")], 0.6, 120)
    timp.add(0, "C3", 1.0, 120); drums.add(0, CRASH, 2.5, 110); drums.add(0, KICK, 0.5, 120)
    for k in range(10):                                       # dizzy wobble (dizzy_stars at 73.3 s)
        xylo.add(0.5 + k * 0.125, "E6" if k % 2 == 0 else "F6", 0.12, 72 - k * 3)
    slide = ["G2", "F#2", "F2", "E2", "Eb2", "D2", "C#2", "C2"]  # tumbling down from 74.0 s (beat 1.9)
    for k, p in enumerate(slide):
        tuba.add(1.9 + k * 0.28, p, 0.27, 96); bsn.add(1.9 + k * 0.28, note(p) + 12, 0.27, 70)
    timp.add(4.3, "C2" if note("C2") >= 40 else "F2", 1.2, 124); drums.add(4.3, KICK, 0.5, 124); drums.add(4.3, CRASH, 1.4, 90)
    finish_all(hit, timp, xylo, tuba, drums, bsn)
    return mid

def theme_victory(c, tl):
    """S10-S11, from victory() (built on the v1 David march), compressed to 13.7 s and moved to C major so it agrees
    with sting_hit and the victory_chime sfx (both C major). 120 bpm, locked so David's victory jump is bar 2.
    bar 0 fanfare: the LEAP in full brass, cymbal, timpani (the cheer) | bars 1-2 short march, theme on trumpets with
    flute; crash + glockenspiel on the jump | bar 3 warm landing under "The battle belongs to the LORD" (choir enters
    softly) | bars 4-6 prayer: soft choir plagal Amen (F -> C), flute line, harp on the last chord, fades by the end."""
    mk.seed("dg_theme_victory")
    jump = ev(tl, "acting", c["t"], c["t"] + c["span"], who="david", clip="victory")
    s = lock(kit_score(c, tl, 120, 4), 8, jump); B = 4
    tpt = s.part("trumpets", mk.TRUMPET, gain_db=-1, send=0.4); horn = s.part("horns", mk.HORN, gain_db=-1, send=0.45)
    trb = s.part("trombones", mk.TROMBONE, gain_db=-5, send=0.4)
    strh = s.part("violins", mk.STRINGS, gain_db=-4, send=0.45, human=0.004)
    strl = s.part("celli", mk.CELLO, gain_db=-3, send=0.35, human=0.004); cb = s.part("bass", mk.CBASS, gain_db=-1, send=0.3)
    choir = s.part("choir", mk.CHOIR, gain_db=-3, send=0.65); fl = s.part("flute", mk.FLUTE, gain_db=-7, send=0.5)
    glk = s.part("glock", mk.GLOCK, gain_db=-11, send=0.55); timp = s.part("timpani", mk.TIMPANI, gain_db=-2, send=0.4)
    harp = s.part("harp", mk.HARP, gain_db=-6, send=0.6); kit = s.part("drums", mk.DRUMS, gain_db=-5, send=0.35)
    V = {"D": ["D", "F#", "A"], "G": ["G", "B", "D"], "A": ["A", "C#", "E"]}

    def march(b, ch, beats, vel=80):
        r = V[ch][0]; hi = [mk.note(n + "4") for n in V[ch]]
        for e, n in enumerate([r + "2", r + "3", V[ch][2] + "2", r + "3"][:beats]):
            cb.add(b + e, n, .45, vel + (8 if e % 2 == 0 else 0))
        for e in range(beats * 2): strh.add(b + e * .5, hi[[0, 1, 2, 1, 0, 1, 2, 1][e]], .28, vel - 8)
        for e in (1, 3)[:beats // 2]: strl.chord(b + e, [mk.note(n + "3") for n in V[ch]], .4, vel - 14)
        mk.groove(kit, b, "x.x.x.xxx.x.x.x."[:beats * 4], .25, {"x": (mk.SNARE, 50)})
        kit.add(b, mk.BDRUM, .5, 86)
        for e in range(1, beats, 2): kit.add(b + e, mk.TAMB, .2, 58)

    # bar 0: fanfare, the LEAP in full brass (written in D, transposed to C below)
    fan = [("D4", .5), ("D4", .5), ("A4", 1), ("D5", 2.2)]
    mel(tpt, 0, fan, vel=114); mel(horn, 0, fan, vel=102, shift=-12); mel(trb, 0, fan, vel=94, shift=-24)
    kit.add(0, mk.CRASH, 3, 108); timp.add(0, "D2", 1, 110); timp.add(2, "A1", 1, 96)
    strh.chord(0, T(["D4", "F#4", "A4", "D5"]), 4, 92); cb.add(0, "D2", 4, 94)
    # bars 1-2: a short march (theme, first phrase); the jump lands on bar 2
    march(B, "D", 4); march(2 * B, "A", 2); march(2 * B + 2, "D", 2)
    mel(tpt, B, [("A3", .5), ("D4", 1.5), ("A4", 1), ("B4", .5), ("A4", .5), ("G4", .5), ("F#4", .5), ("E4", .5), ("F#4", .5), ("D4", 2)],
        vel=108, vib=True)
    mel(fl, B, [("A4", .5), ("D5", 1.5), ("A5", 1), ("B5", .5), ("A5", .5), ("G5", .5), ("F#5", .5), ("E5", .5), ("F#5", .5), ("D5", 2)], vel=64)
    mel(horn, B, [("F#4", 4), ("E4", 2), ("F#4", 2)], vel=88)
    kit.add(2 * B, mk.CRASH, 2, 100); timp.add(2 * B, "D2", 1, 100)
    for k, n in enumerate(["D6", "F#6", "A6", "D7"]): glk.add(2 * B + k * .25, n, 1, 74 - 3 * k)
    # bar 3: a warm landing; the march stops, strings hold, bells ring down, the choir comes in softly
    strh.chord(3 * B, T(["D4", "F#4", "A4", "D5"]), 4, 78); strl.chord(3 * B, T(["D3", "A3"]), 4, 74); cb.add(3 * B, "D2", 4, 74)
    mel(horn, 3 * B, [("A4", 1), ("F#4", 1), ("D4", 2)], vel=86, vib=True)
    choir.chord(3 * B, T(["F#3", "A3", "D4"]), 4, 50); timp.add(3 * B, "D2", 1, 80)
    for k, n in enumerate(["D6", "A5", "F#5", "D5"]): glk.add(3 * B + k, n, 2, 64 - 4 * k)
    # bars 4-6: prayer. plagal Amen (G -> D), soft choir and strings, last chord held and faded out
    for i, (bar, name, ch, d) in enumerate([(4, "G", ["G3", "B3", "D4", "G4"], 4), (5, "D", ["F#3", "A3", "D4", "F#4"], 8.5)]):
        b = bar * B; v = 70 - 4 * i
        choir.chord(b, T(ch), d, v); strh.chord(b, T(ch, 12), d, v - 24); strl.add(b, V[name][0] + "2", d, v - 12)
        cb.add(b, V[name][0] + "1", d, v - 20)
    mel(fl, 4 * B, [("D5", 2), ("B4", 1), ("A4", 1), ("A4", 2), ("F#4", 2), ("A4", 4.5)], vel=54)
    for k, p in enumerate(["D4", "F#4", "A4", "D5", "F#5", "A5"]): harp.add(5 * B + 2 + k * .2, p, 3, 52)
    glk.add(5 * B + 2, "D6", 3, 46)
    for p in (strl, choir, strh): p.ramp(5 * B, 7 * B, 11, 115, 45)
    for p in s.parts:                                        # written in D (as approved), sounds in C
        if p.ch != 9:
            for n in p.notes: n[2] -= 2
    return s

def victory_chime_midi(secs):
    bpm = 150; mid = new_mid(bpm)
    cel = Track(mid, 0, CELESTA, "celesta", 100, 64, 80); glock = Track(mid, 1, GLOCK, "glock", 86, 76, 80)
    harp = Track(mid, 2, HARP, "harp", 90, 52, 80)
    run = ["C5", "E5", "G5", "C6", "E6", "G6", "C7"]
    for k, p in enumerate(run):
        cel.add(k * 0.22, p, 2.2, 100); glock.add(k * 0.22 + 0.03, p, 1.6, 74); harp.add(k * 0.18, note(p) - 12, 1.6, 70)
    cel.chord(1.6, [note("C6"), note("E6"), note("G6")], 2.2, 84)
    finish_all(cel, glock, harp)
    return mid

# ----------------------------------------------------------------------------------------------- audio helpers
def run(cmd): return subprocess.run(cmd, check=True, capture_output=True, text=True)

def render_midi(mid):
    """MIDI -> mono float32 at SR via FluidSynth."""
    tmp = tempfile.mkdtemp(); midp, raw = f"{tmp}/x.mid", f"{tmp}/x.wav"; mid.save(midp)
    run(["fluidsynth", "-ni", "-g", "0.5", "-r", str(SR), "-O", "float", "-T", "wav", "-F", raw, DLS, midp])
    sr, x = wavfile.read(raw); assert sr == SR
    x = x.astype(np.float32); return x.mean(axis=1) if x.ndim == 2 else x

def fit(x, secs, fade_in=0.0, fade_out=0.3):
    n = int(round(secs * SR)); y = np.zeros(n, np.float32); y[:min(n, len(x))] = x[:n]
    if fade_in > 0: k = int(fade_in * SR); y[:k] *= np.linspace(0, 1, k)
    if fade_out > 0: k = int(fade_out * SR); y[-k:] *= np.linspace(1, 0, k) ** 2
    return y

def write_wav(path, x):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wavfile.write(path, SR, (np.clip(x, -1, 1) * 32767).round().astype(np.int16))
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-b:a", "96k", path[:-4] + ".mp3"])

def measure(path):
    """EBU R128 integrated loudness (LUFS), true peak (dBTP) and sample peak (dBFS) via ffmpeg."""
    err = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true+sample", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    summ = err[err.rfind("Summary:"):]
    get = lambda pat: float(re.search(pat, summ, re.S).group(1))
    return dict(lufs=get(r"I:\s+(-?[\d.]+|-inf) LUFS"), truePeak=get(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf)"),
                samplePeak=get(r"Sample peak:\s+Peak:\s+(-?[\d.]+|-inf)"))

def probe_secs(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout.strip())

def normalize_lufs(x, target, tp_ceiling=-1.0):
    """Gain to an integrated loudness target, measured by ffmpeg (two passes), never pushing true peak over the ceiling."""
    tmp = tempfile.mkdtemp() + "/m.wav"
    for _ in range(2):
        wavfile.write(tmp, SR, x.astype(np.float32)); m = measure(tmp)
        g = target - m["lufs"]
        if m["truePeak"] + g > tp_ceiling:                    # soft-clip the few loudest transients instead of losing loudness
            x = np.tanh(x * 10 ** (g / 20) / 10 ** (tp_ceiling / 20) * 0.9) * 10 ** (tp_ceiling / 20) / 0.9 / 10 ** (g / 20)
        x = x * 10 ** (g / 20)
    return x.astype(np.float32)

def peak_normalize(x, db):
    return (x / (np.max(np.abs(x)) + 1e-12) * 10 ** (db / 20)).astype(np.float32)

# ----------------------------------------------------------------------------------------------- sfx synthesis
def t_axis(secs): return np.arange(int(secs * SR)) / SR
def noise(n): return RNG.standard_normal(n).astype(np.float32)
def bp(x, lo, hi, order=2): return signal.sosfilt(signal.butter(order, [lo, hi], "bandpass", fs=SR, output="sos"), x)
def lp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, "lowpass", fs=SR, output="sos"), x)
def hp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, "highpass", fs=SR, output="sos"), x)
def env_exp(n, tau, delay=0): t = np.arange(n) / SR - delay; return np.where(t >= 0, np.exp(-np.maximum(t, 0) / tau), 0)
def place(dst, src, at):
    i = int(at * SR); n = min(len(src), len(dst) - i)
    if n > 0: dst[i:i + n] += src[:n]
def sweep(f0, f1, secs, curve=1.0):
    t = t_axis(secs); f = f0 + (f1 - f0) * (t / secs) ** curve; return np.sin(2 * np.pi * np.cumsum(f) / SR)

def resonator(x, f, bw):
    r = np.exp(-np.pi * bw / SR); c = np.cos(2 * np.pi * f / SR)
    return signal.lfilter([1 - r], [1, -2 * r * c, r * r], x)

def reverb(x, secs=0.8, wet=0.25, bright=4000):
    ir = noise(int(secs * SR)) * env_exp(int(secs * SR), secs / 6.0); ir = lp(ir, bright)
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    y = signal.fftconvolve(x, ir)[:len(x) + int(secs * SR)]
    out = np.zeros(len(y)); out[:len(x)] += x * (1 - wet); out += y * wet; return out

VOWELS = {"a": [(750, 90), (1200, 110), (2600, 160)], "o": [(500, 80), (850, 100), (2500, 160)],
          "e": [(450, 80), (2000, 120), (2700, 160)], "eh": [(580, 80), (1800, 120), (2600, 160)],
          "ah": [(680, 90), (1100, 110), (2450, 160)], "u": [(350, 70), (800, 90), (2300, 150)]}

def glottal(f0_curve, rough=0.0, am_hz=0.0, am_depth=0.0):
    """Band-limited sawtooth-like source following an f0 curve (Hz per sample)."""
    ph = np.cumsum(f0_curve) / SR; x = np.zeros(len(f0_curve))
    fmax = np.max(f0_curve)
    for k in range(1, int(5000 / max(40, np.min(f0_curve))) + 1):
        if k * np.min(f0_curve) > 6000: break
        mask = (k * f0_curve < 6500)
        x += mask * np.sin(2 * np.pi * k * ph) / k ** 1.1
    if rough: x *= 1 + rough * lp(noise(len(x)), 60) * 3
    if am_hz: x *= 1 - am_depth * (0.5 + 0.5 * np.sin(2 * np.pi * am_hz * np.arange(len(x)) / SR))
    return x

def vocal(f0_curve, vowel, amp, breath=0.08, fscale=1.0, **kw):
    src = glottal(f0_curve, **kw) + breath * noise(len(f0_curve)) * 4
    y = sum(resonator(src, f * fscale, bw * fscale) * g for (f, bw), g in zip(VOWELS[vowel], (1.0, 0.6, 0.25)))
    return y * amp

def adsr(n, a, d_tau, hold=0.0):
    t = np.arange(n) / SR
    return np.where(t < a, t / max(a, 1e-4), np.where(t < a + hold, 1.0, np.exp(-(t - a - hold) / d_tau)))

def smooth_rand(n, rate_hz, lo=0.0, hi=1.0):
    k = max(2, int(n / SR * rate_hz) + 2); pts = RNG.uniform(lo, hi, k)
    return np.interp(np.linspace(0, k - 1, n), np.arange(k), pts)

def babble(secs, voices, f0_lo, f0_hi, syll_hz=4.0, vowels=("a", "o", "e", "eh", "u")):
    n = int(secs * SR); out = np.zeros(n)
    for _ in range(voices):
        f0 = RNG.uniform(f0_lo, f0_hi) * (1 + 0.08 * (smooth_rand(n, 2) - 0.5))
        src = glottal(f0) + 0.05 * noise(n)
        v1, v2 = RNG.choice(vowels, 2, replace=False)
        y1 = sum(resonator(src, f, bw) * g for (f, bw), g in zip(VOWELS[v1], (1, .6, .25)))
        y2 = sum(resonator(src, f, bw) * g for (f, bw), g in zip(VOWELS[v2], (1, .6, .25)))
        mix = smooth_rand(n, syll_hz * 1.3)
        syl = np.clip(smooth_rand(n, syll_hz * 2, -0.6, 1.0), 0, 1) ** 1.5
        out += (y1 * mix + y2 * (1 - mix)) * syl * RNG.uniform(0.4, 1.0)
    return lp(out, 3200)

def metal(secs, freqs, taus, amps, strike=0.003):
    n = int(secs * SR); t = t_axis(secs); y = np.zeros(n)
    for f, tau, a in zip(freqs, taus, amps):
        y += a * np.sin(2 * np.pi * f * t + RNG.uniform(0, 6.28)) * np.exp(-t / tau)
        y += 0.5 * a * np.sin(2 * np.pi * f * 1.003 * t) * np.exp(-t / tau)   # slight beating
    y += hp(noise(n), 2000) * env_exp(n, strike) * 0.6
    return y

def thud(secs, f0, f1, tau, sweep_secs=0.3, click=0.2):
    n = int(secs * SR); s = np.zeros(n); sw = sweep(f0, f1, min(sweep_secs, secs), 0.5); s[:len(sw)] = sw
    if len(sw) < n: s[len(sw):] = np.sin(2 * np.pi * f1 * t_axis(secs)[len(sw):])
    return s * env_exp(n, tau) + click * lp(noise(n), 400) * env_exp(n, 0.02)

def grains(secs, count, lo, hi, tau, span, level=1.0):
    n = int(secs * SR); y = np.zeros(n); g = int(tau * 8 * SR)
    for _ in range(count):
        at = RNG.uniform(*span); f = RNG.uniform(lo, hi)
        gr = resonator(noise(g), f, f * 0.15) * env_exp(g, tau) * RNG.uniform(0.3, 1.0)
        place(y, gr, at)
    return y * level

def sfx_crowd_murmur():
    secs = 8.0; y = babble(secs, 26, 100, 230, 4.5)
    y = reverb(y, 1.0, 0.35)[:int(secs * SR)]
    return fit(y, secs, fade_in=0.8, fade_out=2.5)

def sfx_crowd_gasp():
    secs = 1.6; n = int(secs * SR); y = np.zeros(n)
    for _ in range(16):                                        # breathy inhaled "hah"
        m = int(0.6 * SR); e = adsr(m, 0.06, 0.18)
        place(y, vocal(np.full(m, RNG.uniform(180, 320)), "ah", 1.0, breath=0.9) * e * 0.2
              + resonator(noise(m), 1100, 600) * e * RNG.uniform(0.6, 1.0), RNG.uniform(0, 0.15))
    for _ in range(8):                                         # a few voiced "oh!"
        m = int(0.45 * SR); f0 = np.linspace(RNG.uniform(200, 260), RNG.uniform(280, 360), m)
        place(y, vocal(f0, "o", 1.0, breath=0.2) * adsr(m, 0.03, 0.12), RNG.uniform(0.08, 0.3))
    y = lp(reverb(y, 0.9, 0.3)[:n], 4000)
    return fit(y, secs, fade_out=0.4)

def sfx_crowd_cheer():
    secs = 4.0; n = int(secs * SR); y = np.zeros(n)
    for _ in range(26):                                        # "hooray / yay"
        m = int(RNG.uniform(0.6, 1.1) * SR); f0 = RNG.uniform(220, 360) * np.interp(np.arange(m), [0, m * 0.3, m], [0.9, 1.15, 0.95])
        v = "e" if RNG.random() < 0.5 else "eh"
        for k in range(int(RNG.integers(1, 4))):
            place(y, vocal(f0, v, 1.0, breath=0.15) * adsr(m, 0.05, 0.25, 0.15) * RNG.uniform(0.3, 1.0), RNG.uniform(0, 2.4) + k * 0.9)
    clap = np.zeros(n); g = int(0.02 * SR)
    for _ in range(900):                                       # applause
        at = RNG.uniform(0.1, secs); place(clap, bp(noise(g), 900, 5000) * env_exp(g, 0.004) * RNG.uniform(0.2, 1), at)
    y = lp(y, 3500) / (np.max(np.abs(y)) + 1e-9) + clap / (np.max(np.abs(clap)) + 1e-9) * 0.5
    y = reverb(y, 1.0, 0.3)[:n]
    return fit(y, secs, fade_in=0.15, fade_out=1.6)

def sfx_giant_step():
    secs = 1.0; n = int(secs * SR)
    y = thud(secs, 75, 32, 0.28, 0.35, click=0.5)
    y += lp(noise(n), 160) * env_exp(n, 0.25) * 0.8                               # rumble
    y += grains(secs, 40, 800, 3500, 0.006, (0.0, 0.18), 0.25)                     # gravel crunch
    return fit(y, secs, fade_out=0.2)

def sfx_run_steps():
    secs = 1.7; n = int(secs * SR); y = np.zeros(n)
    for k in range(6):                                         # light running feet, ~0.27 s apart
        m = int(0.25 * SR); s = thud(0.25, 160, 85, 0.05, 0.06, click=0.25) * (1.0 if k % 2 == 0 else 0.8)
        s += grains(0.25, 10, 1500, 5000, 0.004, (0.0, 0.04), 0.4)
        place(y, s, 0.03 + k * 0.27)
    return fit(y, secs, fade_out=0.1)

def sfx_spear_clang():
    secs = 1.6
    y = metal(secs, [433, 1102, 1876, 2780, 3913, 5200], [0.9, 0.6, 0.45, 0.32, 0.22, 0.14], [1.0, 0.7, 0.5, 0.35, 0.25, 0.15])
    y += thud(secs, 140, 90, 0.08, 0.05, click=0.0) * 0.6                        # spear butt hits the shield/ground
    return fit(reverb(y, 0.8, 0.2), secs, fade_out=0.3)

def sfx_armour_clank():
    secs = 1.3; n = int(secs * SR); y = np.zeros(n)
    for at, base in ((0.0, 310), (0.12, 470), (0.3, 260), (0.45, 390)):
        fr = [base, base * 2.43, base * 3.9, base * 5.7]
        place(y, metal(0.6, fr, [0.25, 0.18, 0.12, 0.08], [1, .6, .4, .25], 0.002) * RNG.uniform(0.6, 1.0), at)
    y += grains(secs, 45, 4000, 8000, 0.01, (0.0, 0.7), 0.6)                        # chain-mail jingle
    place(y, thud(0.6, 150, 80, 0.1, 0.08, click=0.3) * 0.8, 0.55)                  # set down on the ground
    return fit(reverb(y, 0.6, 0.18), secs, fade_out=0.25)

def sfx_water_splash():
    secs = 1.2; n = int(secs * SR); y = bp(noise(n), 500, 4500) * env_exp(n, 0.12) * 0.8
    t = t_axis(0.12)
    for _ in range(28):                                        # bubbles: rising decaying sines
        f0 = RNG.uniform(400, 1600); tau = RNG.uniform(0.015, 0.05)
        b = np.sin(2 * np.pi * np.cumsum(f0 * (1 + 3.5 * t)) / SR) * np.exp(-t / tau)
        place(y, b * RNG.uniform(0.3, 1.0), RNG.exponential(0.15))
    y += bp(noise(n), 1500, 6000) * env_exp(n, 0.4, 0.1) * 0.12                    # trickle
    return fit(reverb(y, 0.5, 0.15), secs, fade_out=0.3)

def sfx_stone_clack():
    secs = 0.3; n = int(secs * SR); x = noise(n) * env_exp(n, 0.002)
    y = resonator(x, 2600, 300) + 0.7 * resonator(x, 4100, 450) + 0.5 * resonator(x, 950, 120)
    return fit(y, secs, fade_out=0.05)

def sfx_sling_whoosh():
    """Seamless loop: 5 turns of 0.5 s (sling_windup is 1 turn per ~0.5 s); 2.5 s covers 70.2-72.6 s."""
    period, turns, secs = 0.5, 5, 2.5; n = int(secs * SR); ext = int(period * SR); m = n + ext
    t = np.arange(m) / SR; phase = (t % period) / period
    e = np.sin(np.pi * phase) ** 4                                                  # one pass of the pouch per turn
    nz = noise(m); low, high = bp(nz, 250, 900), bp(nz, 900, 3000)
    y = e * (low * (1 - e) + high * e * 1.3)
    y += 0.12 * np.sin(2 * np.pi * 95 * t) * (0.5 + 0.5 * e) * lp(noise(m), 30) * 4  # cord whirr
    y = y.astype(np.float64); fade = np.linspace(0, 1, ext)
    y[:ext] = y[:ext] * fade + y[n:n + ext] * (1 - fade)                           # wrap the tail onto the head
    return y[:n].astype(np.float32)

def sfx_sling_snap():
    secs = 0.75; n = int(secs * SR); y = np.zeros(n)
    m = int(0.05 * SR); crack = hp(noise(m), 1500) * env_exp(m, 0.003) * 0.6 + 0.4 * np.sin(2 * np.pi * 2100 * t_axis(0.05)) * env_exp(m, 0.008)
    place(y, crack, 0.15)                                      # stone leaves the pouch 0.15 s into sling_release
    k = int(0.5 * SR); wt = np.arange(k) / k                    # stone whoosh flying away (0.45 s flight)
    nz = noise(k); w = (bp(nz, 1200, 4000) * wt + bp(nz, 600, 1500) * (1 - wt)) * np.sin(np.pi * wt) ** 2 * 1.6
    place(y, w, 0.17)
    return fit(y, secs, fade_out=0.1)

def sfx_stone_hit():
    secs = 0.9; n = int(secs * SR)
    y = thud(secs, 230, 140, 0.11, 0.08, click=0.6)                                # the "bonk"
    x = noise(n) * env_exp(n, 0.002)
    y += 1.2 * resonator(x, 520, 40) + 0.8 * resonator(x, 1350, 80)                # hollow wood-block body
    y += 0.25 * np.sin(2 * np.pi * 1810 * t_axis(secs)) * env_exp(n, 0.25)         # small helmet ring
    return fit(y, secs, fade_out=0.2)

def sfx_giant_fall():
    secs = 2.4; n = int(secs * SR)
    y = thud(secs, 60, 26, 0.7, 0.6, click=1.0) * 1.2
    y += lp(noise(n), 140) * env_exp(n, 0.9) * 1.4                                  # long rumble
    y += grains(secs, 60, 2500, 7000, 0.012, (0.0, 0.7), 0.35)                      # armour rattle
    y += grains(secs, 50, 600, 2500, 0.008, (0.0, 0.35), 0.4)                       # dust and gravel
    return fit(reverb(y, 1.0, 0.2), secs, fade_out=0.6)

def sfx_goliath_roar():
    secs = 1.5; n = int(secs * SR)
    f0 = np.interp(np.arange(n), [0, n * 0.25, n * 0.7, n], [80, 115, 100, 70])
    y = vocal(f0, "ah", 1.0, breath=0.35, fscale=0.82, rough=0.4, am_hz=24, am_depth=0.35)
    y += 0.5 * vocal(f0 / 2, "o", 1.0, breath=0.1, fscale=0.8)                     # sub-octave for size
    y *= adsr(n, 0.12, 0.5, 0.6)
    return fit(reverb(y, 0.9, 0.22), secs, fade_out=0.3)

def sfx_goliath_laugh():
    secs = 1.7; n = int(secs * SR); y = np.zeros(n)
    for k, f in enumerate((112, 104, 96, 88, 80)):              # "HA ha ha ha ha", falling, big and silly
        m = int(0.26 * SR); f0 = np.linspace(f * 1.08, f * 0.94, m)
        s = vocal(f0, "ah", 1.0, breath=0.25, fscale=0.85) * adsr(m, 0.04, 0.09, 0.05)
        h = int(0.05 * SR); s[:h] += resonator(noise(h), 1100, 500) * np.linspace(0.6, 0, h) * 0.6   # the "h"
        place(y, s * (1.0 - k * 0.1), 0.02 + k * 0.3)
    return fit(reverb(y, 0.8, 0.2), secs, fade_out=0.2)

def sfx_sheep_baa():
    secs = 1.1; n = int(secs * SR); t = t_axis(secs)
    f0 = np.interp(np.arange(n), [0, n * 0.15, n], [300, 360, 330]) * (1 + 0.035 * np.sin(2 * np.pi * 8.5 * t))
    y = vocal(f0, "eh", 1.0, breath=0.2, am_hz=8.5, am_depth=0.7)                 # the bleat tremolo
    y *= adsr(n, 0.05, 0.25, 0.45)
    return fit(reverb(y, 0.7, 0.18), secs, fade_out=0.15)

def sfx_lion_roar():
    secs = 1.7; n = int(secs * SR)
    f0 = np.interp(np.arange(n), [0, n * 0.2, n], [130, 175, 95])
    y = vocal(f0, "o", 1.0, breath=0.6, fscale=0.9, rough=0.6, am_hz=30, am_depth=0.4) * adsr(n, 0.18, 0.5, 0.5)
    return fit(reverb(lp(y, 3000), 1.0, 0.25), secs, fade_out=0.3)

def sfx_bear_growl():
    secs = 1.5; n = int(secs * SR)
    f0 = np.interp(np.arange(n), [0, n * 0.3, n], [62, 78, 58])
    y = vocal(f0, "u", 1.0, breath=0.5, fscale=0.8, rough=0.7, am_hz=17, am_depth=0.55) * adsr(n, 0.2, 0.45, 0.5)
    return fit(reverb(lp(y, 2200), 0.8, 0.2), secs, fade_out=0.3)

def sfx_victory_chime():
    return fit(render_midi(victory_chime_midi(2.2)), 2.4, fade_out=0.5)

SFX = {"crowd_murmur": sfx_crowd_murmur, "giant_step": sfx_giant_step, "spear_clang": sfx_spear_clang,
       "goliath_roar": sfx_goliath_roar, "crowd_gasp": sfx_crowd_gasp, "goliath_laugh": sfx_goliath_laugh,
       "sheep_baa": sfx_sheep_baa, "lion_roar": sfx_lion_roar, "bear_growl": sfx_bear_growl,
       "armour_clank": sfx_armour_clank, "water_splash": sfx_water_splash, "stone_clack": sfx_stone_clack,
       "run_steps": sfx_run_steps, "sling_whoosh": sfx_sling_whoosh, "sling_snap": sfx_sling_snap,
       "stone_hit": sfx_stone_hit, "giant_fall": sfx_giant_fall, "crowd_cheer": sfx_crowd_cheer,
       "victory_chime": sfx_victory_chime}
# Recommended playback gain (dB) on top of the -3 dBFS-peak files, so beds sit under the voice and hits stay big.
SFX_GAIN = {"crowd_murmur": -12, "crowd_gasp": -6, "crowd_cheer": -8, "giant_step": -2, "spear_clang": -6,
            "goliath_roar": -4, "goliath_laugh": -6, "sheep_baa": -8, "lion_roar": -6, "bear_growl": -6,
            "armour_clank": -6, "water_splash": -8, "stone_clack": -10, "run_steps": -8, "sling_whoosh": -8,
            "sling_snap": -6, "stone_hit": 0, "giant_fall": 0, "victory_chime": -6}
LOOP_SFX = {"sling_whoosh"}

# composer(cue, timeline) -> mk.Score (story engine, rendered as stems + hall) or a mido MidiFile (sting_hit)
MUSIC = {"theme_tension": theme_tension, "theme_shepherd": theme_shepherd, "theme_faith": theme_faith,
         "theme_battle": theme_battle, "sting_hit": lambda c, tl: sting_hit(c["secs"]), "theme_victory": theme_victory}
# Cues that sit under dialogue get a wide -3 dB dip around 2.5 kHz so the voices keep their presence band.
VOICE_DIP = {"theme_tension", "theme_shepherd", "theme_faith", "theme_battle", "theme_victory"}

def cue_spans(tl):
    cues = sorted(tl["music"], key=lambda c: c["t"]); out = []
    for i, c in enumerate(cues):
        end = cues[i + 1]["t"] if i + 1 < len(cues) else tl["duration"]
        last = i + 1 == len(cues); sting = c["cue"].startswith("sting")
        # Every cue but the last carries a 0.6 s tail for the crossfade; a sting rings into the following silence.
        out.append(dict(cue=c["cue"], t=c["t"], span=round(end - c["t"], 3),
                        secs=round(end - c["t"] + (0 if (last or sting) else XFADE), 3), sting=sting, last=last))
    return out

# ----------------------------------------------------------------------------------------------- build
def build_music(tl):
    manifest = []
    for c in cue_spans(tl):
        assert c["cue"] in MUSIC, f"no composer for cue {c['cue']}"
        out = MUSIC[c["cue"]](c, tl)
        x = out.render("hall") if isinstance(out, mk.Score) else render_midi(out)
        if c["cue"] in VOICE_DIP: x = mk.dip(x, 2500, -3.0, 0.7)
        x = fit(x, c["secs"], fade_out=2.5 if c["last"] else (0.6 if c["sting"] else 0.3))
        x = hp(x, 25).astype(np.float32)
        x = normalize_lufs(x, MUSIC_LUFS)
        path = f"{MUSIC_DIR}/{c['cue']}.wav"; write_wav(path, x); m = measure(path)
        manifest.append(dict(cue=c["cue"], t=c["t"], span=c["span"], secs=round(probe_secs(path), 3),
                             loop=False, oneShot=c["sting"], **{k: round(v, 1) for k, v in m.items()}))
        print(f"music {c['cue']:15s} t={c['t']:6.2f} span={c['span']:6.2f} file={manifest[-1]['secs']:6.2f}s "
              f"I={m['lufs']:6.1f} LUFS TP={m['truePeak']:5.1f} dBTP")
    json.dump(dict(rule="Start each cue at its timeline t at full level; fade the previous cue out over 0.6 s from that t. "
                        "Each non-final cue is its span + 0.6 s long so the fade has material. sting_hit is a one-shot "
                        "followed by silence until theme_victory. Music sits at -20 LUFS; duck it ~6 dB under voice lines.",
                   crossfadeSec=XFADE, lufs=MUSIC_LUFS, cues=manifest),
              open(f"{MUSIC_DIR}/cues.json", "w"), indent=1, ensure_ascii=False)

def build_sfx(tl):
    needed = sorted({s["id"] for s in tl["sfx"]}); missing = [i for i in needed if i not in SFX]
    assert not missing, f"no synth for sfx {missing}"
    manifest = []
    for sid in needed:
        x = SFX[sid](); x = hp(np.asarray(x, np.float64), 25)
        x = peak_normalize(x, SFX_PEAK_DB); path = f"{SFX_DIR}/{sid}.wav"; write_wav(path, x); m = measure(path)
        manifest.append(dict(id=sid, secs=round(probe_secs(path), 3), loop=sid in LOOP_SFX, gainDb=SFX_GAIN[sid],
                             **{k: round(v, 1) for k, v in m.items()}))
        print(f"sfx   {sid:15s} {manifest[-1]['secs']:5.2f}s peak={m['samplePeak']:5.1f} dBFS TP={m['truePeak']:5.1f} I={m['lufs']:6.1f}")
    json.dump(dict(rule="Files peak at -3 dBFS (CONTRACT section 7). Play at gainDb (recommended mix level). "
                        "sling_whoosh is a seamless 2.5 s loop (5 sling turns); stop it at sling_release.",
                   peakDbfs=SFX_PEAK_DB, sfx=manifest),
              open(f"{SFX_DIR}/mix.json", "w"), indent=1, ensure_ascii=False)

def load(path):
    sr, x = wavfile.read(path); assert sr == SR, path
    x = x.astype(np.float32) / (32768 if x.dtype == np.int16 else 1)
    return x.mean(axis=1) if x.ndim == 2 else x

def build_preview(tl):
    n = int((tl["duration"] + 1.0) * SR); mus = np.zeros(n); fx = np.zeros(n); vo = np.zeros(n)
    cues = cue_spans(tl)
    for i, c in enumerate(cues):
        x = load(f"{MUSIC_DIR}/{c['cue']}.wav").astype(np.float64)
        if not c["last"] and not c["sting"]:                       # fade out where the next cue starts
            k0 = int(c["span"] * SR); k = int(XFADE * SR); x[k0:k0 + k] *= np.linspace(1, 0, len(x[k0:k0 + k])); x[k0 + k:] = 0
        place(mus, x, c["t"])
    gains = SFX_GAIN; voice_lines = 0
    for s in tl["sfx"]:
        x = load(f"{SFX_DIR}/{s['id']}.wav") * 10 ** (gains[s["id"]] / 20)
        if s["id"] in LOOP_SFX:                                     # stop the loop at the next sling_snap (release)
            stop = min([o["t"] for o in tl["sfx"] if o["id"] == "sling_snap" and o["t"] > s["t"]] or [s["t"] + len(x) / SR])
            k = int((stop - s["t"]) * SR); x = np.tile(x, k // len(x) + 1)[:k].copy(); f = int(0.05 * SR); x[-f:] *= np.linspace(1, 0, f)
        place(fx, x, s["t"])
    lang = "en"
    for line in tl["lines"]:
        p = f"{VOICE_DIR}/{lang}/{line['id']}.wav"
        if os.path.exists(p):
            v = load(p) if wavfile.read(p)[0] == SR else None
            if v is not None: place(vo, v, line["t"]); voice_lines += 1
    if voice_lines:                                                 # duck music 6 dB under the voice
        env = lp(np.abs(vo), 4) > 0.01; duck = np.where(env, 10 ** (-6 / 20), 1.0)
        duck = signal.lfilter([0.0005], [1, -0.9995], duck - 1) + 1; mus *= duck
    mix = (mus + fx + vo).astype(np.float32)
    tmp = tempfile.mkdtemp() + "/mix.wav"; wavfile.write(tmp, SR, mix)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-af", "alimiter=limit=0.89:level=false",
         "-ac", "1", "-ar", str(SR), "-b:a", "96k", PREVIEW])
    m = measure(PREVIEW)
    print(f"preview {probe_secs(PREVIEW):.2f}s I={m['lufs']:.1f} LUFS TP={m['truePeak']:.1f} dBTP, voice lines included: {voice_lines} ({lang})")
    return voice_lines

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--skip-music", action="store_true")
    ap.add_argument("--skip-sfx", action="store_true"); ap.add_argument("--skip-preview", action="store_true")
    a = ap.parse_args()
    assert os.path.exists(DLS), "GM bank not found at " + DLS
    tl = json.load(open(TIMELINE))
    if not a.skip_music: build_music(tl)
    if not a.skip_sfx: build_sfx(tl)
    if not a.skip_preview: build_preview(tl)
