#!/usr/bin/env python3
"""Assemble a vertical Short from a short-edit-plan.json: beat segments, concat, captions, loudness (-14 LUFS).

Layouts (what the voice-clone pilot proved, rough cut v4):
- full:    1080x1920 graphic picture held on its last frame to the narration length; narration + page SFX mixed here.
- compare: a full page whose audio is narration slices with played samples between them (40 ms fade-in per part).
- split:   graphic 1080x960 on top, twin crop 1080:960:420:120 of the 1920x1080 landscape twin below; twin audio + SFX.
- face:    twin crop 608:1080:656:0 scaled to 1080x1920 (lanczos); twin audio (+ SFX if given).
  Those crops are the fallback. A beat with twin_crop "auto" (or every twin beat still on the default crop, with
  --auto-frame) is framed on the measured face by lib/reframe.py: per shot, jumps only at cuts, eased inside a take.
- custom:  a finished 9:16 clip with its own audio, scaled to 1080x1920.
Then: concat (picture stream copy; audio joined as PCM and levelled once to -14 LUFS by tools.shared.media.normalize_audio),
then burn_captions.py (script-exact captions; the audio is copied untouched).
--no-level leaves the joined audio as recorded, for a cut whose next step mixes a music bed: add_music_bed balances the
bed against the narration's own level and sets -14 on the finished mix, so loudness is still set once (tools.localize.build).

Writes <out>, <out stem>.captions.json and <out stem>.edit.json (plan hash, beat timeline, input hashes, disclosure).
Never overwrites a cut: exports/review/<slug>--rough-vN.mp4 files are immutable; pick the next N.

Usage: assemble_short.py --plan short-edit-plan.json --out <project>/exports/review/<slug>--rough-vN.mp4 [--work DIR] [--no-captions]
       [--auto-frame]
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import tools.editing.vertical.short_edit_lib as L  # noqa: E402
import tools.editing.vertical.burn_captions as burn_captions  # noqa: E402
from tools.shared.media import integrated_lufs, normalize_audio  # noqa: E402

MIX = "[{a}:a]aresample=48000,aformat=channel_layouts=stereo[va];[{s}:a]aresample=48000,aformat=channel_layouts=stereo[sa];" \
      "[va][sa]amix=inputs=2:duration=first:normalize=0[a]"


def voice_track(beat: dict, root: Path, work: Path) -> Path:
    """One file of the beat's spoken audio. A single whole narration file is used as is (as the pilot did)."""
    parts = beat["audio"]
    if len(parts) == 1 and parts[0].get("start") in (None, 0, 0.0) and parts[0].get("end") is None:
        return L.rp(root, parts[0]["path"])
    wavs = []
    for i, p in enumerate(parts):
        wav = work / f"{beat['id']}-part{i}.wav"
        trim = (["-ss", str(p["start"])] if p.get("start") else []) + (["-to", str(p["end"])] if p.get("end") is not None else [])
        L.run(["ffmpeg", "-v", "error", "-y", *trim, "-i", L.rp(root, p["path"]), "-ar", "48000", "-ac", "2",
               "-af", "afade=t=in:d=0.04", wav])
        wavs.append(wav)
    out = work / f"{beat['id']}-voice.wav"
    ins = [x for w in wavs for x in ("-i", w)]
    L.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex",
           "".join(f"[{i}:a]" for i in range(len(wavs))) + f"concat=n={len(wavs)}:v=0:a=1[a]", "-map", "[a]", out])
    return out


def twin_track(beat: dict, root: Path, work: Path) -> Path:
    clips = [L.rp(root, c) for c in beat["twin"]]
    if len(clips) == 1:
        return clips[0]
    lst = work / f"{beat['id']}-twin.txt"
    lst.write_text("".join(f"file '{c}'\n" for c in clips))
    out = work / f"{beat['id']}-twin.mp4"
    L.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, *L.ENC, out])
    return out


def twin_crop(beat: dict, twin: Path, layout: str, auto_frame: bool = False) -> str:
    """The beat's twin crop: its own string, or the face-tracked crop for "auto" (and for default crops with --auto-frame)."""
    crop = beat.get("twin_crop", L.DEFAULT_TWIN_CROP[layout])
    if crop == "auto" or (auto_frame and crop == L.DEFAULT_TWIN_CROP[layout]):
        crop, tr = L.auto_twin_crop(twin, layout)
        beat["twin_crop_used"] = {"crop": crop, "segments": [{k: s.get(k) for k in ("start", "end", "mode", "cx", "face_x")}
                                                             for s in tr["segments"]]}
    return crop


def segment(beat: dict, root: Path, work: Path, out: Path, auto_frame: bool = False) -> float:
    lay = beat["layout"]
    pic = L.rp(root, beat.get("picture"))
    sfx = L.rp(root, beat.get("sfx"))
    if lay in ("full", "compare"):
        voice = voice_track(beat, root, work)
        d = L.dur(voice)
        ins = ["-i", pic, "-i", voice] + (["-i", sfx] if sfx else [])
        fc = f"[0:v]scale=1080:1920,setsar=1,tpad=stop_mode=clone:stop_duration={d + 1:.1f},trim=0:{d:.3f},setpts=PTS-STARTPTS[v];"
        fc += MIX.format(a=1, s=2) if sfx else "[1:a]aresample=48000,aformat=channel_layouts=stereo[a]"
    elif lay == "split":
        twin = twin_track(beat, root, work)
        d = L.dur(twin)
        crop = twin_crop(beat, twin, "split", auto_frame)
        ins = ["-i", pic, "-i", twin] + (["-i", sfx] if sfx else [])
        fc = (f"[0:v]scale=1080:960,setsar=1,tpad=stop_mode=clone:stop_duration={d + 1:.1f},trim=0:{d:.3f},setpts=PTS-STARTPTS[t];"
              f"[1:v]crop={crop},scale=1080:960,setsar=1[bt];[t][bt]vstack[v];")
        fc += MIX.format(a=1, s=2) if sfx else "[1:a]aresample=48000,aformat=channel_layouts=stereo[a]"
    elif lay == "face":
        twin = twin_track(beat, root, work)
        d = L.dur(twin)
        crop = twin_crop(beat, twin, "face", auto_frame)
        ins = ["-i", twin] + (["-i", sfx] if sfx else [])
        fc = f"[0:v]crop={crop},scale=1080:1920:flags=lanczos,setsar=1[v];"
        fc += MIX.format(a=0, s=1) if sfx else "[0:a]aresample=48000,aformat=channel_layouts=stereo[a]"
    elif lay == "custom":
        clip = L.rp(root, beat["clip"])
        d = L.dur(clip)
        ins = ["-i", clip]
        fc = ("[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1[v];"
              "[0:a]aresample=48000,aformat=channel_layouts=stereo[a]")
    else:
        raise SystemExit(f"{beat['id']}: unknown layout {lay}")
    L.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{d:.3f}", *L.ENC, out])
    return d


def assemble(plan_path: Path, out: Path, work: Path | None, captions=True, overwrite=False, words_json=None,
             auto_frame=False, level=True) -> dict:
    plan, root = L.load_plan(plan_path)
    errs = L.validate_plan(plan, root)
    if errs or plan.get("problems"):
        raise SystemExit("plan has open problems:\n  " + "\n  ".join(errs or plan["problems"]))
    if out.exists():
        if "exports/review" in out.as_posix() or not overwrite:
            raise SystemExit(f"{out} exists; review cuts are never overwritten, use the next version number")
    if work is None:
        parts = out.resolve().parts
        if "exports" in parts:
            proj = Path(*parts[:parts.index("exports")])
            work = proj / "edit/work" / out.stem
        else:
            work = out.parent / f"{out.stem}.work"
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    segs, timeline, t = [], [], 0.0
    for i, b in enumerate(plan["beats"], 1):
        seg = work / f"seg-{i:02d}-{b['id']}.mp4"
        d = segment(b, root, work, seg, auto_frame)
        sd = L.dur(seg)
        segs.append(seg)
        timeline.append({"id": b["id"], "layout": b["layout"], "caption": b.get("caption", "low"), "start": round(t, 3),
                         "seconds": round(sd, 3), "audio_seconds": round(d, 3),
                         **({"twin_crop_auto": b["twin_crop_used"]} if b.get("twin_crop_used") else {})})
        t += sd
    lst = work / "segs.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    joined = work / "joined.mp4"
    # Picture: stream-copy concat (frame-exact). Audio: never stream-copied. Each segment's AAC carries encoder
    # padding, and a copied concat adds it up (about 20 ms late per join; 146 ms by the end of an 85 s Short,
    # cut review 2026-11-11). Decode every segment to PCM, trim or pad it to exactly its picture's samples,
    # join the PCM and encode once.
    vjoin = work / "joined-video.mp4"
    L.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-map", "0:v", "-c", "copy", vjoin])
    wavs = []
    for seg, row in zip(segs, timeline):
        w = seg.with_suffix(".wav")
        n = round(row["seconds"] * 48000)
        L.run(["ffmpeg", "-v", "error", "-y", "-i", seg, "-vn", "-af",
               f"aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,apad,atrim=end_sample={n}",
               "-c:a", "pcm_s16le", w])
        wavs.append(w)
    alst = work / "segs-audio.txt"
    alst.write_text("".join(f"file '{w}'\n" for w in wavs))
    jwav = work / "joined.wav"
    L.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", alst, "-c", "copy", jwav])
    # Loudness is set here, once, by the shared two-pass helper (-14 LUFS); the caption burn copies the audio as it is.
    # level=False: a music bed is mixed next and add_music_bed sets -14 on that mix. Levelling here as well would set
    # loudness twice and move the voice away from the level the bed is balanced against (a quiet take lifted 16 dB
    # here got a bed 16 dB too quiet).
    levelled = jwav
    if level:
        levelled = work / "joined-levelled.wav"
        normalize_audio(jwav, levelled, ceiling_db=-3)
    L.run(["ffmpeg", "-v", "error", "-y", "-i", vjoin, "-i", levelled, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", joined])
    t_assembly = time.time() - t0
    cap = None
    if captions and L.caption_cfg(plan)["enabled"]:
        cap = burn_captions.burn(joined, plan, out, work, words_json, beat_starts={r["id"]: r["start"] for r in timeline})
    else:
        shutil.copyfile(joined, out)
    inputs = {}
    for b in plan["beats"]:
        for f in [b.get("picture"), b.get("sfx"), b.get("clip"), *(b.get("twin") or []), *[p.get("path") for p in b.get("audio", [])]]:
            if f and f not in inputs:
                inputs[f] = L.sha256(L.rp(root, f))
    receipt = {
        "out": str(out), "seconds": round(L.dur(out), 3), "plan": str(plan_path), "plan_sha256": L.sha256(plan_path),
        "script_ref": plan.get("script_ref"), "disclosure": plan.get("disclosure"), "beats": timeline, "inputs_sha256": inputs,
        "audio_levelled": level,
        "assembly_seconds": round(t_assembly, 1), "captions": None if cap is None else
        {"path": str(out.with_suffix(".captions.json")), "cues": len(cap["cues"]), "word_states": cap["word_states"],
         "render_seconds": cap["render_seconds"], "whisper_match_ratio": cap["whisper_match_ratio"]},
        "total_seconds": round(time.time() - t0, 1), "status": "rough cut for Sid's review; not approved",
    }
    out.with_suffix(".edit.json").write_text(json.dumps(receipt, indent=1) + "\n")
    return receipt


def self_test() -> int:
    import tools.editing.vertical.build_short_edit_plan as B
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "VID-2026-01-fixture"
        B.make_fixture(root)
        ov = root / "ov.json"
        ov.write_text(json.dumps({"beats": {"B2": {"inserts": [{"after_text": "Listen to this.", "path": "samples/s.wav", "start": 0.0,
                                                                 "end": 1.0, "label": "SAMPLE", "text": "sample words", "split_at": 0.9}]}}}))
        plan_p = root / "edit/plan.json"
        subprocess.run([sys.executable, B.__file__, "--project", root, "--out", plan_p, "--overrides", ov, "--no-whisper"],
                       check=True, capture_output=True)
        plan = json.loads(plan_p.read_text())
        exp = burn_captions.expected_words(plan)
        wj = root / "words.json"
        wj.write_text(json.dumps([(i * 0.25, i * 0.25 + 0.2, w) for i, (w, _, _) in enumerate(exp)]))
        out = root / "exports/review/fixture--rough-v1.mp4"
        rec = assemble(plan_p, out, None, True, False, wj)
        expect = [1.8, 2.0 + 1.0, 2.0]  # B1 narration, B2 narration + 1.0 s sample, B3 twin
        got = [b["seconds"] for b in rec["beats"]]
        checks = {
            "cut is 1080x1920": L.size(out) == (1080, 1920),
            "cut at -14 LUFS (+-0.5)": abs(integrated_lufs(out) + 14) <= 0.5,
            "beat lengths follow audio (+-2 frames)": all(abs(g - e) <= 0.07 for g, e in zip(got, expect)),
            "total = sum of beats": abs(rec["seconds"] - sum(got)) <= 0.1,
            "receipt + captions written": out.with_suffix(".edit.json").is_file() and out.with_suffix(".captions.json").is_file(),
            "work in edit/work": (root / "edit/work" / out.stem / "joined.mp4").is_file(),
            "joined audio = picture (+-1 frame)": abs(L.dur(root / "edit/work" / out.stem / "joined.wav") - sum(got)) <= 0.034,
        }
        try:
            assemble(plan_p, out, None, False, True)
            checks["refuses to overwrite a review cut"] = False
        except SystemExit:
            checks["refuses to overwrite a review cut"] = True
        for k, v in checks.items():
            print(("PASS " if v else "FAIL ") + k)
            ok &= v
        print("beat seconds", got)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-level", action="store_true",
                    help="leave the joined audio as recorded: the next step mixes a music bed and sets -14 LUFS there")
    ap.add_argument("--auto-frame", action="store_true",
                    help="(the default since 2026-10-21) frame every twin beat on its measured face (lib/reframe.py)")
    ap.add_argument("--fixed-crop", action="store_true", help="keep each beat's constant twin crop (no face tracking)")
    ap.add_argument("--overwrite", action="store_true", help="scratch outputs only; never allowed under exports/review")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not (a.plan and a.out):
        ap.error("--plan and --out are required")
    rec = assemble(a.plan, a.out, a.work, not a.no_captions, a.overwrite, auto_frame=not a.fixed_crop,  # Sid 2026-10-21
                   level=not a.no_level)
    print(json.dumps({k: rec[k] for k in ("out", "seconds", "beats", "assembly_seconds", "captions", "total_seconds")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
