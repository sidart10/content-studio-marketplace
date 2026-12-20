#!/usr/bin/env python3
"""Shot-by-shot visual analysis of reference videos with Gemini (analysis-only).

Uploads each local reference video to the Gemini Files API, or passes a public YouTube URL straight to Gemini
(no download), asks for a structured breakdown (shots, layers, techniques, transitions, type, sound, how to
rebuild), and writes <stem>.gemini.json into --out. Skips videos already analysed. Uploads are deleted from
Google after each call. Billed per token: run through tools/workspace/with-secrets.sh so GEMINI_API_KEY is set.

--prompt reel (default) is for vertical reels; --prompt vlog is for long-form 16:9 vlogs and travel films
(structure, camera, lens, grade, vertical-footage handling, transitions, type, sound, sampled shot logs).

Every analysis goes through the spend gate (tools/shared/spend_gate.py, provider "analysis", decision type
"reference_analysis"): Sid's approval must name a budget for the video (--video) or the study (--item, default the
--out folder); each call's cost is recorded from its token use. A refusal exits 3 with one ask; nothing is sent.

Usage:
  tools/workspace/with-secrets.sh python3 analyze_reference_gemini.py --out <dir> <video-or-youtube-url>...
  ... --prompt vlog --model gemini-3.7-flash --jobs 2
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse, json, re, urllib.error, mimetypes, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://generativelanguage.googleapis.com"

PROMPT = """You are a senior motion designer and short-form editor reverse-engineering a vertical reel so another team can rebuild the STYLE (never the content) with code-driven motion (Remotion/HTML+GSAP/Three.js), Blender, DaVinci Resolve Fusion, AI image/video models, and stock footage.

Watch the whole video with audio. Return ONLY JSON with this shape:
{
 "summary": "one line: topic and narrative arc",
 "hook": {"first_3s": "what is seen and heard", "device": "question|claim|visual surprise|...", "time_to_first_visual_change_s": 0.0},
 "format": {"duration_s": 0, "presenter_on_camera_pct": 0, "presenter_setup": "framing, background, lighting, mic, wardrobe", "voice": "on-camera|voiceover|mixed"},
 "shots": [
   {"start": 0.0, "end": 0.0, "category": "a-roll|a-roll+overlay|stock-broll|archival-photo|news-clip|screen-capture|2d-motion-graphic|3d-render|ai-generated|map|data-chart|text-only|meme/pop-culture",
    "what_is_on_screen": "", "layers": ["back to front, e.g. blurred bg plate, cut-out photo with white stroke, drop shadow, kinetic text"],
    "camera_motion": "static|push-in|parallax|3d orbit|whip|shake|...", "technique_guess": "how it was most likely made (tool + method)",
    "transition_in": "hard cut|whip pan|zoom through|match cut|mask wipe|glitch|...", "sfx": "whoosh/pop/riser/none", "text_on_screen": "short paraphrase, style"}
 ],
 "typography": {"captions": "font family guess, weight, case, size vs frame, colour, highlight method, position, words per caption", "headline_text": "style of non-caption titles"},
 "color_and_texture": "palette, grade, grain, vignette, paper/film textures, glows",
 "motion_language": "easing feel, speed, overshoot, recurring moves, how often something moves",
 "sound": "music genre/energy, SFX density, ducking, silences",
 "pacing": {"avg_shot_s": 0.0, "shortest_s": 0.0, "longest_s": 0.0, "cuts_per_10s": 0.0},
 "signature_moves": ["the 3-6 most distinctive repeatable techniques"],
 "toolchain_guess": {"likely_tools": [], "evidence": ""},
 "rebuild_recipe": [{"move": "", "how_to_build_with_code_or_ai": "", "assets_needed": "", "difficulty": "low|med|high"}],
 "assets_to_prebuild": ["reusable sets, scales, props, templates, plates, LUTs, SFX packs this style needs"]
}
Timestamps in seconds. Be concrete and visual; say "unclear" rather than guess wildly."""


VLOG_PROMPT = """You are a senior documentary editor, cinematographer and colourist reverse-engineering a long-form 16:9 travel/lifestyle vlog so another editor can learn its CRAFT (never copy its content). Watch the whole video with audio. Return ONLY JSON:
{
 "duration_s": 0.0,
 "summary": "one line: what the film is and its emotional arc",
 "structure": {"cold_open": "first 30-60 s: what is seen/heard, device", "title_card": "when and how the title appears", "chapters": [{"start": 0.0, "label": "", "how_marked": "card|stamp|map|music change|none"}], "ending": "last 60 s: how it resolves, last image, music button or fade"},
 "camera": {"shot_types_pct": {"wide": 0, "medium": 0, "close_or_detail": 0, "self_shot_on_tripod": 0, "handheld_walking": 0, "pov": 0, "drone_or_high": 0, "timelapse": 0}, "lens_feel": "ultra-wide/wide/normal/tele, shallow or deep focus, evidence", "movement": "locked-off vs handheld vs gimbal; typical moves", "framing_habits": "rule of thirds, centring, negative space, foreground layers, walk-in/walk-out, eye-level vs low/high angles", "vertical_footage": "any 9:16 footage? how is it placed in 16:9 (blur, pair, crop, card, none)", "frame_rate_feel": "slow motion use, 24p feel, speed ramps"},
 "color_and_texture": {"palette": "", "contrast_and_blacks": "", "highlights": "roll-off, halation, bloom", "skin": "", "grain_or_texture": "", "consistency": "how day/night/indoor shots are matched", "likely_method": "LUT/film emulation/grade guess"},
 "editing": {"avg_shot_s": 0.0, "median_feel": "", "longest_holds": [{"t": 0.0, "dur_s": 0.0, "what": ""}], "montage_bursts": [{"start": 0.0, "end": 0.0, "shot_s": 0.0, "cut_to_beat": true}], "transitions": {"hard_cut_pct": 0, "dissolve": [], "j_or_l_cut": [], "match_cut": [], "whip_or_motion": [], "dip_to_black": [], "other": []}, "breathing_room": "how and where it pauses"},
 "typography": {"title": "font family guess, weight, case, size as % of frame height, colour, position, animation", "chapter_or_place_text": "", "subtitles_or_captions": "style, size %, position, when used", "other_text": ""},
 "graphics": ["maps, stamps, photo treatments, collages, overlays, with timestamps and how they move"],
 "sound": {"music": "genre, number of tracks, how it starts/stops, swells, silence", "voice": "voiceover / on-camera / none; level vs music", "ambience_and_sfx": "how natural sound is used; SFX density"},
 "sampled_shot_logs": [{"sequence": "name", "start": 0.0, "end": 0.0, "shots": [{"start": 0.0, "end": 0.0, "what": "", "shot_type": "", "camera_motion": "", "transition_in": "", "audio": ""}]}],
 "signature_moves": ["the 5-8 most distinctive repeatable techniques"],
 "fit_for_family_road_trip": [{"move": "", "use_it_how": "", "avoid": ""}],
 "rebuild_recipe": [{"move": "", "how_to_build_in_resolve_or_code": "", "difficulty": "low|med|high"}]
}
Give 3-4 sampled_shot_logs of 45-90 s each (the cold open, one quiet passage, one energetic passage, the ending), every shot listed. Timestamps in seconds and never beyond duration_s. Be concrete; say "unclear" rather than guess."""
PROMPTS = {"reel": PROMPT, "vlog": VLOG_PROMPT}


def req(url, data=None, headers=None, method=None):
    r = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(r, timeout=600) as resp:
        return resp.headers, resp.read()


def upload(path, key):
    size = path.stat().st_size
    mime = mimetypes.guess_type(path.name)[0] or "video/mp4"
    h, _ = req(f"{API}/upload/v1beta/files?key={key}", json.dumps({"file": {"display_name": path.name}}).encode(),
               {"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size), "X-Goog-Upload-Header-Content-Type": mime,
                "Content-Type": "application/json"}, "POST")
    _, body = req(h["X-Goog-Upload-URL"], path.read_bytes(),
                  {"X-Goog-Upload-Command": "upload, finalize", "X-Goog-Upload-Offset": "0"}, "POST")
    f = json.loads(body)["file"]
    while f.get("state") == "PROCESSING":
        time.sleep(3)
        f = json.loads(req(f"{API}/v1beta/{f['name']}?key={key}")[1])
    if f.get("state") != "ACTIVE":
        raise RuntimeError(f"upload state {f.get('state')}")
    return f


def youtube_id(src):
    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", src)
    return m.group(1) if m else None


# Assumed Gemini price per million tokens (input, output), not checked against Google's current price list: set
# high on purpose so the recorded cost errs over. Rows are marked estimated.
USD_PER_M_TOKENS = (2.50, 15.00)
EST_USD_PER_VIDEO = 0.25   # the pre-call check: a ~60k-token reel plus an ~8k-token answer at the rate above


def analyse(src, out_dir, model, key, prompt, ticket=None):
    vid = youtube_id(src)
    path = None if vid else Path(src)
    stem = f"yt-{vid}" if vid else path.stem
    name = src if vid else path.name
    dest = out_dir / f"{stem}.gemini.json"
    if dest.exists():
        return f"skip {name}"
    # a public YouTube URL goes to Gemini as-is: nothing is downloaded or uploaded
    f = {"mimeType": "video/*", "uri": f"https://www.youtube.com/watch?v={vid}"} if vid else upload(path, key)
    try:
        part = {"file_data": {"file_uri": f["uri"]}} if vid else {"file_data": {"mime_type": f["mimeType"], "file_uri": f["uri"]}}
        payload = {"contents": [{"parts": [part, {"text": prompt}]}],
                   "generationConfig": {"response_mime_type": "application/json", "temperature": 0.2,
                                        "maxOutputTokens": 32768}}
        # --model is a comma list; overloaded (503) or rate-limited (429) models fall through to the next
        models = model.split(",")
        for attempt in range(3 * len(models)):
            model = models[attempt % len(models)]
            try:
                _, body = req(f"{API}/v1beta/models/{model}:generateContent?key={key}",
                              json.dumps(payload).encode(), {"Content-Type": "application/json"}, "POST")
                break
            except urllib.error.HTTPError as e:
                if attempt == 3 * len(models) - 1 or e.code not in (429, 500, 503):
                    raise
                time.sleep(10 if (attempt + 1) % len(models) else 30)
        res = json.loads(body)
        if ticket:
            use = res.get("usageMetadata") or {}
            usd = (use.get("promptTokenCount", 0) * USD_PER_M_TOKENS[0]
                   + (use.get("candidatesTokenCount", 0) + use.get("thoughtsTokenCount", 0)) * USD_PER_M_TOKENS[1]) / 1e6
            ticket.record(round(usd, 6) if use else EST_USD_PER_VIDEO, estimated=True, model=model, source=name,
                          tokens=use.get("totalTokenCount"))
        text = res["candidates"][0]["content"]["parts"][-1]["text"]
        try:
            analysis = json.loads(text)
        except json.JSONDecodeError:
            analysis = {"raw_text": text}
        dest.write_text(json.dumps({"source": name, "model": model, "usage": res.get("usageMetadata"),
                                    "rights": "third-party reference, analysis-only", "analysis": analysis},
                                   indent=2, ensure_ascii=False))
        return f"ok {name} {res.get('usageMetadata', {}).get('totalTokenCount')} tok"
    finally:
        try:
            if not vid:
                req(f"{API}/v1beta/{f['name']}?key={key}", method="DELETE")
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+", help="local video files or public YouTube URLs")
    ap.add_argument("--prompt", choices=sorted(PROMPTS), default="reel")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="gemini-3.7-flash,gemini-3.5-flash,gemini-3-flash-preview,gemini-3.8-flash")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--video", help="video id the spend is recorded against (default: found in --out)")
    ap.add_argument("--item", help="study id the approval names when there is no video (default: study:<--out name>)")
    a = ap.parse_args()
    key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY not set; configure it with `cs connect gemini` or in your workspace `.env`")
    from tools.shared import spend_gate
    video = a.video or spend_gate.infer_video(a.out)
    todo = [v for v in a.videos if not (a.out / f"{'yt-' + youtube_id(v) if youtube_id(v) else Path(v).stem}.gemini.json").exists()]
    try:
        ticket = spend_gate.authorize("analysis", EST_USD_PER_VIDEO * len(todo), caller="analyze_reference_gemini",
                                      video=video, item=None if video else (a.item or f"study:{a.out.resolve().name}"),
                                      decision_type="reference_analysis") if todo else None
    except spend_gate.GateRefused as exc:
        spend_gate.refuse_exit(exc)
    a.out.mkdir(parents=True, exist_ok=True)

    def one(p):
        try:
            return analyse(p, a.out, a.model, key, PROMPTS[a.prompt], ticket)
        except Exception as e:
            return f"FAIL {p}: {e}"

    with ThreadPoolExecutor(a.jobs) as ex:
        for line in ex.map(one, a.videos):
            print(line, flush=True)


if __name__ == "__main__":
    main()
