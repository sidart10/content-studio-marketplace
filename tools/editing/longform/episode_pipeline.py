#!/usr/bin/env python3
"""Build an episode's edit from one config: dialogue, graphics placement, music and SFX, the Resolve timeline, captions,
chapters, master and cut QA. A new edit version is a new config (or a changed edit plan), never a copied script.

    episode_pipeline.py CONFIG.json STEP [STEP ...] [--out-root DIR] [--timeline-name NAME] [--dry-run]

Before the first build, run check_recording.py on the shoot (the dialogue step warns when its report is missing).
Steps (run in this order for a full build; qa runs before master; graphics refuses until Sid's plain-cut watch is
recorded, master until cut QA, the cut review, his notes and his final watch are clear (qa_gate.py)):
  dialogue   assemble the cut from the source mic recordings with Resolve's frame rounding, after processing each continuous
             source (patches, hiss-weighted afftdn blend, EQ, de-ess, afftdn delay removed), then compression and two-pass
             loudnorm. Needs numpy + soundfile (run under `uv run --with numpy --with soundfile`).
  graphics   place every page and pop on the new cut by mapping each frame through source time from the reference version
             where the pages were in sync (cuts drop page frames, added source holds the frame), apply per-page overrides
             (e.g. start from render frame 0 and hold), add new pages anchored to a spoken source moment, and write the
             graphics plan plus 29.97 page clips. Needs ffmpeg/ffprobe.
  audio      music bed (approved tracks only, looped with crossfades, ducked under speech with look-ahead and pause-hold,
             end fade) and SFX cues placed by measured envelope peak. Needs numpy + soundfile.
  timeline   build the Resolve timeline (A-roll pieces with per-camera picture, offsets, flips and LUTs, punch-in
             alternation, grain, pages, pops, dialogue, music, SFX, markers). Needs a running Resolve (resolve_session).
  captions   SRT from cut word times reconciled with the locked script.
  chapters   chapter list from section anchor phrases.
  qa         run cut_qa.py on the build (before master; again on the master with --render for the picture checks).
  master     render the timeline (optional 4K Super Scale), two-pass loudnorm to -14 LUFS, phone copy. Needs Resolve.
All paths in the config are relative to the config's "project" folder; outputs go under --out-root when given (used to
verify that the pipeline reproduces an existing version without touching it). See references/episode-build-config.md.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FPS = 30000 / 1001


# ------------------------------------------------------------------ config and shared helpers
class Ctx:
    def __init__(self, cfg_path: str, out_root: str | None):
        self.cfg = json.load(open(cfg_path))
        self.proj = (Path(cfg_path).parent / self.cfg.get("project", ".")).resolve()
        self.out = Path(out_root).resolve() if out_root else self.proj
        self.v = self.cfg["version"]

    def p(self, rel: str) -> str:                      # an input, relative to the project
        return str(rel) if os.path.isabs(rel) else str(self.proj / rel)

    def o(self, rel: str) -> str:                      # an output, under the out root
        rel = rel.replace("{v}", self.v)
        path = Path(rel) if os.path.isabs(rel) else self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True); return str(path)

    def read_out(self, rel: str) -> str:               # an output of an earlier step (out root first, then project)
        rel = rel.replace("{v}", self.v)
        cand = self.out / rel
        return str(cand) if cand.exists() else self.p(rel)


def plan_segments(plan: dict) -> list[dict]:
    t, out = 0.0, []
    for s in plan["segments"]:
        d = round((s["source_out_s"] - s["source_in_s"]) * 29.97) / 29.97
        out.append(dict(id=s["segment_id"], source=s["source_id"], a=s["source_in_s"], d=d, t0=t)); t += d
    return out


def build_pieces(plan: dict, split_sources: set, phrase_starts: list[float]) -> list[dict]:
    """A-roll pieces exactly as Resolve places them: frame-rounded, segments over 12 s from split sources cut at phrase starts."""
    def split_long(a, b):
        if b - a <= 12: return [(a, b)]
        out, cur = [], a
        for s in phrase_starts:
            if s - 0.12 > cur + 7 and s - 0.12 < b - 4: out.append((cur, s - 0.12)); cur = s - 0.12
        out.append((cur, b)); return out
    pieces, rec = [], 0
    for s in plan["segments"]:
        parts = split_long(s["source_in_s"], s["source_out_s"]) if s["source_id"][-8:] in split_sources else [(s["source_in_s"], s["source_out_s"])]
        for a, b in parts:
            n = round((b - a) * FPS); pieces.append(dict(seg=s["segment_id"], a=a, b=b, rec=rec, n=n)); rec += n
    return pieces


def nframes(path: str) -> int:
    return int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip())


def encode_args(out: str) -> list[str]:
    return ["-fps_mode", "cfr", "-r", "30000/1001", "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-an", out]


def ctx_pieces(c: Ctx, plan_rel: str) -> tuple[dict, list[dict]]:
    plan = json.load(open(c.p(plan_rel)))
    starts = [json.loads(l)["start_s"] for l in open(c.p(c.cfg["phrase_starts"]))] if c.cfg.get("phrase_starts") else []
    return plan, build_pieces(plan, set(c.cfg.get("split_sources", [])), starts)


# ------------------------------------------------------------------ dialogue
def step_dialogue(c: Ctx, dry: bool):
    rc = c.p(c.cfg.get("recording_check", "a-roll/recording-check/report.md"))
    if not os.path.exists(rc):
        print(f"dialogue: WARNING no recording check at {rc}; run check_recording.py on the shoot first (noise steps, exposure, sync)")
    import numpy as np, soundfile as sf
    V = c.cfg["voice"]; SR = V.get("sample_rate", 48000)
    plan = json.load(open(c.p(c.cfg["edit_plan"])))
    out = c.o(V["out"]); tmp = Path(out).parent
    def ff(inp, af, o): subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", inp, "-af", af, "-ar", str(SR), "-c:a", "pcm_s24le", o], check=True)
    proc, report = {}, {}
    for k, path in c.cfg["sources"].items():
        if not os.path.exists(c.p(path["audio"])):   # derived file: re-extract it from the recording (it was lost once in a cleanup)
            if not path.get("media"): raise SystemExit(f"dialogue: {path['audio']} is missing and the config gives no 'media' to rebuild it from")
            os.makedirs(os.path.dirname(c.p(path["audio"])), exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", c.p(path["media"]), "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s24le", c.p(path["audio"])], check=True)
            print(f"dialogue: rebuilt {path['audio']} from {path['media']}")
        x = sf.read(c.p(path["audio"]), dtype="float32")[0].copy()
        for pa in plan.get("audio_patches", []):
            if pa["dest_source_id"][-8:] != k: continue
            d0, d1, f0 = (int(round(v * SR)) for v in (pa["dest_in_s"], pa["dest_out_s"], pa["from_in_s"]))
            n = d1 - d0; src = x[f0:f0 + n].copy(); cf = int(0.01 * SR); r = np.linspace(0, 1, cf, dtype=np.float32)
            new = src.copy(); new[:cf] = x[d0:d0 + cf] * (1 - r) + src[:cf] * r; new[-cf:] = src[-cf:] * (1 - r) + x[d1 - cf:d1] * r; x[d0:d1] = new
        sf.write(str(tmp / f"_src-{k}.wav"), x, SR, subtype="PCM_24")
        ff(str(tmp / f"_src-{k}.wav"), V["denoise_a"] + "," + V["pre"], str(tmp / "_A.wav")); ff(str(tmp / f"_src-{k}.wav"), V["denoise_b"] + "," + V["pre"], str(tmp / "_B.wav"))
        A, B = sf.read(str(tmp / "_A.wav"), dtype="float32")[0], sf.read(str(tmp / "_B.wav"), dtype="float32")[0]
        h = int(0.03 * SR); fr = x[: len(x) // h * h].reshape(-1, h); rdb = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9); fps_ = SR / h
        fq = np.fft.rfftfreq(1024, 1 / SR); band = (fq > 1000) & (fq < 16000); cs, lev = [], []
        for t in np.arange(0, len(x) / SR, 1.0):
            i0, i1 = int(max(0, t - 3) * fps_), int(min(len(rdb), (t + 3) * fps_)); seg = rdb[i0:i1]
            idx = [i for i in i0 + np.where(seg <= np.percentile(seg, 12))[0] if i * h + 1024 <= len(x)]
            P = np.mean([np.abs(np.fft.rfft(x[i * h:i * h + 1024] * np.hanning(1024))) ** 2 for i in idx], 0); cs.append(t); lev.append(10 * np.log10(P[band].mean() + 1e-20))
        lo, hi = V["blend_db"]
        w = np.clip((np.array(lev) - lo) / (hi - lo), 0, 1); w = np.convolve(np.pad(w, 1, mode="edge"), np.ones(3) / 3, "valid")
        Wt = np.interp(np.arange(len(A)) / SR, cs, w).astype(np.float32); y = A * (1 - Wt) + B * Wt
        lag = V.get("delay_samples", 1200); proc[k] = np.concatenate([y[lag:], np.zeros(lag, np.float32)])
        report[k] = dict(lag_removed=lag, mean_weight=round(float(w.mean()), 2))
    parts = []
    for s in plan["segments"]:
        a, b = s["source_in_s"], s["source_out_s"]; st = round(a * 30) / 30; dur = round((b - a) * 29.97) / 29.97
        i0, n = int(round(st * SR)), int(round(dur * SR)); y = proc[s["source_id"][-8:]][i0:i0 + n].copy(); f = int(0.004 * SR)
        y[:f] *= np.linspace(0, 1, f); y[-f:] *= np.linspace(1, 0, f); parts.append(y)
    sf.write(str(tmp / "_asm.wav"), np.concatenate(parts), SR, subtype="PCM_24")
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(tmp / "_asm.wav"), "-af", V["post"] + f",loudnorm=I={V['lufs']}:TP=-2:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    ff(str(tmp / "_asm.wav"), V["post"] + f",loudnorm=I={V['lufs']}:TP=-2:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true", out)
    for f in tmp.glob("_*.wav"): f.unlink()
    print(f"dialogue: {out} ({len(parts)} segments) {report}")


# ------------------------------------------------------------------ graphics
def step_graphics(c: Ctx, dry: bool):
    from tools.editing.longform.qa_gate import graphics_ok
    ok, msg = graphics_ok(str(c.proj)); print("graphics gate:", msg)
    if not ok and not dry: raise SystemExit("graphics: stopped until Sid has watched the plain cut (notes_ledger.py watch --kind plain)")
    G = c.cfg["graphics"]
    refP, refpieces_unused = ctx_pieces(c, G["reference_edit_plan"])
    Gref = json.load(open(c.p(G["reference_plan"])))
    newP, pieces = ctx_pieces(c, c.cfg["edit_plan"])
    SIDr = {x["segment_id"]: x["source_id"] for x in refP["segments"]}; SIDn = {x["segment_id"]: x["source_id"] for x in newP["segments"]}
    rp = Gref["pieces"]

    def to_ref(j):
        for p in pieces:
            if p["rec"] <= j < p["rec"] + p["n"]:
                src = p["a"] + (j - p["rec"]) / FPS; sid = SIDn[p["seg"]]
                for q in rp:
                    if SIDr[q["seg"]] == sid and q["a"] - 1e-6 <= src < q["a"] + q["n"] / FPS: return q["rec"] + (src - q["a"]) * FPS
                return None
        return None

    def to_new(jr):
        for q in rp:
            if q["rec"] <= jr < q["rec"] + q["n"]:
                src = q["a"] + (jr - q["rec"]) / FPS; sid = SIDr[q["seg"]]
                for p in pieces:
                    if SIDn[p["seg"]] == sid and p["a"] - 1e-6 <= src < p["a"] + p["n"] / FPS: return p["rec"] + (src - p["a"]) * FPS
                nxt = [p for p in pieces if SIDn[p["seg"]] == sid and p["a"] >= src]
                if nxt: return min(nxt, key=lambda p: p["a"])["rec"]
        if jr >= rp[-1]["rec"] + rp[-1]["n"]:      # past the A-roll (end screen): keep the offset from the end
            return pieces[-1]["rec"] + pieces[-1]["n"] + (jr - rp[-1]["rec"] - rp[-1]["n"])
        raise ValueError(jr)

    def at_source(sid_suffix, src_s):
        for p in pieces:
            if SIDn[p["seg"]][-8:] == sid_suffix and p["a"] - 1e-6 <= src_s < p["a"] + p["n"] / FPS: return p["rec"] + (src_s - p["a"]) * FPS
        raise ValueError(f"source moment {sid_suffix}@{src_s} is not in the cut")

    total = pieces[-1]["rec"] + pieces[-1]["n"]; cuts = [p["rec"] for p in pieces[1:]]
    clipdir = G.get("clip_dir", "edit/graphics-{v}")
    pages = []
    over = G.get("overrides", {})
    for q in Gref["pages"]:
        if q["name"] in G.get("drop", []): continue
        F0, N0 = q["F"], q["out_frames"]
        ref_out = c.read_out(q["out"]) if not os.path.isabs(q["out"]) else q["out"]
        o = over.get(q["name"])
        if o and "hold_start" in o:          # restart from the page render's frame 0, held for N frames, at the mapped placement
            F = round(to_new(F0)); hold = o["hold_start"]; N = N0 - hold
            out = c.o(f"{clipdir}/{q['name']}--{c.v}.mp4")
            if not dry:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", c.p(o["render"]), "-vf", f"trim=end_frame={N},setpts=PTS-STARTPTS,tpad=start_mode=clone:start={hold},setpts=N*1001/30000/TB,format=yuv420p", *encode_args(out)], check=True)
            pages.append(dict(q, F=F, out=os.path.relpath(out, c.out), out_frames=nframes(out) if not dry else N0, override=o)); continue
        F = round(to_new(F0)); E = round(to_new(F0 + N0 - 1)) + 1
        idx, last = [], 0
        for j in range(F, E):
            jr = to_ref(j); k = None if jr is None else round(jr) - F0
            if k is None or not (0 <= k < N0): k = last
            idx.append(k); last = k
        changed = idx != list(range(idx[0], idx[0] + len(idx))) or idx[0] != 0
        out = c.o(f"{clipdir}/{q['name']}--{c.v}.mp4")
        if not dry:
            if not changed and len(idx) == N0: shutil.copyfile(ref_out, out)
            else:
                runs, s0 = [], 0
                for i in range(1, len(idx) + 1):
                    if i == len(idx) or idx[i] != idx[i - 1] + 1: runs.append((idx[s0], idx[i - 1] + 1)); s0 = i
                fc = "".join(f"[0:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[r{i}];" for i, (a, b) in enumerate(runs))
                fc += "".join(f"[r{i}]" for i in range(len(runs))) + f"concat=n={len(runs)}:v=1:a=0,setpts=N*1001/30000/TB,format=yuv420p[v]"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", ref_out, "-filter_complex", fc, "-map", "[v]", *encode_args(out)], check=True)
        pages.append(dict(q, F=F, out=os.path.relpath(out, c.out), out_frames=(nframes(out) if not dry else len(idx)), resynced=changed))
    aroll_frames = total
    for add in G.get("add", []):               # new pages anchored to a spoken source moment
        an = add["anchor"]
        F = round(at_source(an["source_id"][-8:], an["source_s"])) - add.get("lead_frames", 0)
        src = c.p(add["render"]); out = c.o(f"{clipdir}/{add['name']}--{c.v}.mp4")
        if not dry: subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", "setpts=N*1001/30000/TB,format=yuv420p", *encode_args(out)], check=True)
        n = nframes(out) if not dry else 0
        pages.append(dict(name=add["name"], src=add["render"], F=F, N=n, after_page=False, out=os.path.relpath(out, c.out), out_frames=n, head=0, pre=0,
                          dissolve_hold=0, pad=0, trunc=0, note=add.get("note", "")))
        if add.get("extend_total"): total = max(total, F + n)
    pages.sort(key=lambda p: p["F"])
    for i, p in enumerate(pages[:-1]):
        nx = pages[i + 1]["F"]
        if p["F"] + p["out_frames"] > nx: p["overlap_trim"] = p["F"] + p["out_frames"] - nx; p["out_frames"] = nx - p["F"]
    pops = [dict(q, F=round(to_new(q["F"]))) for q in Gref.get("pops", [])]
    plan = dict(fps=FPS, total_frames=total, cuts=cuts, pieces=pieces, pages=pages, pops=pops)
    if total != aroll_frames: plan["aroll_frames"] = aroll_frames
    outp = c.o(G["plan_out"]); json.dump(plan, open(outp, "w"), indent=1)
    print(f"graphics: {outp} pages {len(pages)} (re-synced {sum(bool(p.get('resynced')) for p in pages)}), pops {len(pops)}, total {total}")


# ------------------------------------------------------------------ music and SFX
def step_audio(c: Ctx, dry: bool):
    import numpy as np, soundfile as sf
    A = c.cfg["audio"]; SR = 48000; db = lambda g: 10 ** (g / 20)
    gp = json.load(open(c.read_out(c.cfg["graphics"]["plan_out"]))); TOT = gp["total_frames"] / FPS
    verdicts = json.load(open(c.p(A["verdicts"]))).get("music", {}) if A.get("verdicts") else {}
    def load(path, lufs=None):
        af = ["-af", f"loudnorm=I={lufs}:TP=-2:LRA=11:linear=true"] if lufs is not None else []
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, *af, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
    M = A["music"]; outdir = A.get("out_dir", "edit/audio-{v}")
    track = M["track"]
    v = verdicts.get(track)
    if verdicts and (v is None or v.get("verdict") != "approved") and not M.get("allow_unapproved"):
        sys.exit(f"music '{track}' is not approved in {A['verdicts']} ({(v or {}).get('verdict', 'no verdict')}); set allow_unapproved only for an audition")
    x = load(os.path.join(M["dir"], track), M.get("lufs", -16)); L = len(x) / SR; XF = M.get("crossfade_s", 4.0)
    N = int(round(TOT * SR)); bed = np.zeros((N, 2), np.float32)
    SEQ, a = [], 0.0
    while a < TOT:
        b = min(TOT, a + L); SEQ.append((track, round(a, 3), round(b, 3)))
        if b >= TOT: break
        a = b - XF
    for i, (f, a, b) in enumerate(SEQ):
        n = min(int((b - a) * SR), len(x)); seg = x[:n].copy()
        fi = int(XF * SR) if i else int(M.get("fade_in_s", 1.0) * SR); fo = int(XF * SR) if i < len(SEQ) - 1 else int(M.get("end_fade_s", 2.5) * SR)
        seg[:fi] *= np.linspace(0, 1, fi)[:, None]; seg[-fo:] *= np.linspace(1, 0, fo)[:, None]
        s0 = int(a * SR); bed[s0:s0 + n] += seg[: N - s0]
    dlg, dsr = sf.read(c.read_out(c.cfg["voice"]["out"]), dtype="float32")
    hop = dsr // 100; dlg = np.sqrt((dlg[: len(dlg) // hop * hop].reshape(-1, hop) ** 2).mean(1)); dsr = 100
    w = 5; env = np.sqrt(np.convolve(dlg ** 2, np.ones(w) / w, "same"))
    D = A["duck"]; speech = (env > 10 ** (D.get("threshold_db", -38) / 20)).astype(float)
    gap = 0
    for i in range(len(speech)):
        if speech[i]:
            if 0 < gap < int(D.get("hold_s", 0.8) * dsr): speech[i - gap:i] = 1
            gap = 0
        else: gap += 1
    la = int(D.get("lookahead_s", 0.2) * dsr); speech = np.maximum(speech, np.concatenate([speech[la:], np.zeros(la)]))
    g = np.zeros_like(speech); a_c, r_c = np.exp(-1 / (D.get("attack_s", 0.08) * dsr)), np.exp(-1 / (D.get("release_s", 0.7) * dsr)); vv = 0.0
    for i, s in enumerate(speech):
        cc = a_c if s > vv else r_c; vv = cc * vv + (1 - cc) * s; g[i] = vv
    duck = np.interp(np.arange(N) / SR, np.arange(len(g)) / dsr, g)
    BASE, DUCK = M.get("base_db", -15.0), D.get("depth_db", -7.0)
    bed *= (db(BASE) * db(DUCK * duck))[:, None].astype(np.float32)
    bedf = c.o(f"{outdir}/music-bed-{{v}}.wav"); sf.write(bedf, bed, SR, subtype="PCM_24")
    S = A["sfx"]; files, peak_s, gains = {}, {}, {}
    for k, (src, target) in S["kit"].items():
        y = load(os.path.join(S["dir"], src)); m = y.mean(1); e = np.sqrt(np.convolve(m ** 2, np.ones(480) / 480, "same"))
        pk = int(np.argmax(e)); peak_s[k] = pk / SR; gains[k] = target - 20 * np.log10(e[pk])
        y *= db(gains[k]); files[k] = c.o(f"{outdir}/sfx-{k}--{{v}}.wav"); sf.write(files[k], y, SR, subtype="PCM_24")
    cues = []
    def cue(ev, kind, what): cues.append(dict(frame=max(0, int(round(ev - peak_s[kind] * FPS))), kind=kind, what=what, peak_frame=ev))
    R = S["rules"]; rot = R["page_in_rotate"]; r = 0
    for p in gp["pages"]:
        if p.get("after_page"): cue(p["F"] + p.get("dissolve_hold", 0) + R.get("page_to_page_offset", 4), R["page_to_page"], p["name"])
        else: cue(p["F"], rot[r % len(rot)], p["name"]); r += 1
    for q in gp["pops"]: cue(q["F"] + R.get("pop_offset", 3), R["pop"], q["name"])
    cues.sort(key=lambda x_: x_["frame"])
    rel = lambda f: os.path.relpath(f, c.out)
    outc = c.o(A["cues_out"])
    json.dump(dict(music=dict(file=rel(bedf), dir=M["dir"], sequence=SEQ, base_db=BASE, duck_db=DUCK, note=M.get("note", "")), sfx_files={k: rel(f) for k, f in files.items()},
                   sfx_gain_db={k: round(v_, 2) for k, v_ in gains.items()}, sfx_peak_s={k: round(v_, 3) for k, v_ in peak_s.items()}, cues=cues), open(outc, "w"), indent=1)
    print(f"audio: {rel(bedf)} {len(SEQ)} music passes, {len(cues)} SFX cues -> {rel(outc)}")


# ------------------------------------------------------------------ Resolve timeline
def step_timeline(c: Ctx, dry: bool, name: str | None):
    sys.path.insert(0, str(HERE))
    try:
        from tools.editing.longform.resolve_session import resolve, project, mp, pm, walk  # noqa: F401
    except ImportError as exc:
        raise SystemExit("timeline: DaVinci Resolve session requires optional tools.editing.longform.resolve_session") from exc
    T = c.cfg["timeline"]; NAME = name or T["name"].replace("{v}", c.v)
    G = json.load(open(c.read_out(c.cfg["graphics"]["plan_out"]))); AUD = json.load(open(c.read_out(c.cfg["audio"]["cues_out"])))
    plan = json.load(open(c.p(c.cfg["edit_plan"]))); seg_src = {s["segment_id"]: s["source_id"] for s in plan["segments"]}
    for i in range(1, project.GetTimelineCount() + 1):
        if project.GetTimelineByIndex(i).GetName() == NAME: raise SystemExit(f"{NAME} exists; not overwriting")
    if dry: print(f"timeline: would build {NAME}"); return
    project.RefreshLUTList()
    clips = {cl.GetName(): cl for _, cl in walk(mp.GetRootFolder())}
    cams = T["cameras"]
    def camera(seg):
        for rule in T.get("camera_rules", []):
            if re.search(rule["segment_match"], seg): return cams[rule["camera"]]
        return cams[T["camera_by_source"][seg_src[seg][-8:]]]
    pieces = [dict(p, cam=camera(p["seg"])) for p in G["pieces"]]
    cov = [(q["F"], q["F"] + q["out_frames"]) for q in G["pages"]]
    def visible(a, b):
        v = b - a
        for x, y in cov: v -= max(0, min(b, y) - max(a, x))
        return v
    root = mp.GetRootFolder()
    mp.SetCurrentFolder([f for f in root.GetSubFolderList() if f.GetName() == T.get("timeline_bin", "05 Timelines")][0])
    tl = mp.CreateEmptyTimeline(NAME); project.SetCurrentTimeline(tl)
    start = tl.GetStartFrame(); infos = []
    for p in pieces:
        cam = p["cam"]; pf = 30.0 if cam.get("fps") == 30 else FPS
        vs = round((p["a"] + cam.get("offset_s", 0.0)) * pf); vn = p["n"] if pf == FPS else round((p["b"] - p["a"]) * 30) + 1
        infos.append({"mediaPoolItem": clips[cam["media"]], "startFrame": vs, "endFrame": vs + vn, "mediaType": 1, "trackIndex": 1, "recordFrame": start + p["rec"]})
    mp.AppendToTimeline(infos)
    V = tl.GetItemListInTrack("video", 1); punch = T.get("punch_in", 1.18)
    zoom, log, lut_ok = 1.0, [], 0
    for k, (p, v) in enumerate(zip(pieces, V)):
        vis = visible(p["rec"], p["rec"] + p["n"])
        if k == 0 or (p["n"] >= 30 and vis >= 12): zoom = punch if zoom == 1.0 else 1.0
        v.SetProperty("ZoomX", zoom); v.SetProperty("ZoomY", zoom)
        if p["cam"].get("flip"): v.SetProperty("FlipX", True)
        if p["cam"].get("lut"): lut_ok += bool(v.GetNodeGraph().SetLUT(1, p["cam"]["lut"]))
        log.append(dict(piece=k, seg=p["seg"], src_in=round(p["a"], 3), src_out=round(p["b"], 3), zoom=zoom, visible=vis, tl_start=v.GetStart() - start, tl_dur=v.GetDuration(), planned=p["n"]))
    gv = sum(1 for x, y in zip(V, V[1:]) if y.GetStart() != x.GetEnd())
    motion = [f for f in root.GetSubFolderList() if f.GetName() == T.get("media_bin", "02 Motion")][0]
    bin_name = T.get("media_subbin", "EDIT {v}").replace("{v}", c.v)
    gf = [f for f in motion.GetSubFolderList() if f.GetName() == bin_name]; gf = gf[0] if gf else mp.AddSubFolder(motion, bin_name)
    mp.SetCurrentFolder(gf)
    absout = lambda rel: rel if os.path.isabs(rel) else (str(c.out / rel) if (c.out / rel).exists() else c.p(rel))
    page_paths = {q["name"]: absout(q["out"]) for q in G["pages"]}
    pop_paths = {q["name"]: c.p(T["pop_clip"].replace("{name}", q["name"])) for q in G["pops"]}
    DLG = c.read_out(c.cfg["voice"]["out"]); GRAIN = c.p(T["grain"]["clip"]) if T.get("grain") else None
    music_f = absout(AUD["music"]["file"]); sfx_f = {k: absout(f) for k, f in AUD["sfx_files"].items()}
    aud_paths = [music_f] + list(sfx_f.values()) + [DLG] + ([GRAIN] if GRAIN else [])
    have = {cl.GetClipProperty("File Path"): cl for cl in (gf.GetClipList() or [])}
    need = [p for p in list(page_paths.values()) + list(pop_paths.values()) + aud_paths if p not in have]
    for cl in (mp.ImportMedia(need) or []): have[cl.GetClipProperty("File Path")] = cl
    while tl.GetTrackCount("video") < 4: tl.AddTrack("video")
    for k, n in enumerate(["A-roll", "Grain", "Pages", "Pops"], 1): tl.SetTrackName("video", k, n)
    if GRAIN:
        L = T["grain"].get("tile_frames", 300)
        mp.AppendToTimeline([{"mediaPoolItem": have[GRAIN], "startFrame": 0, "endFrame": min(L, G["total_frames"] - k), "mediaType": 1, "trackIndex": 2, "recordFrame": start + k} for k in range(0, G["total_frames"], L)])
        for x in tl.GetItemListInTrack("video", 2): x.SetProperty("CompositeMode", resolve.COMPOSITE_OVERLAY); x.SetProperty("Opacity", float(T["grain"].get("opacity", 35.0)))
    while tl.GetTrackCount("audio") < 3: tl.AddTrack("audio", "stereo")
    tl.SetTrackName("audio", 1, "Dialogue"); tl.SetTrackName("audio", 2, "Music"); tl.SetTrackName("audio", 3, "SFX")
    gi, glog = [], []
    for q in G["pages"]:
        gi.append({"mediaPoolItem": have[page_paths[q["name"]]], "startFrame": 0, "endFrame": q["out_frames"], "mediaType": 1, "trackIndex": 3, "recordFrame": start + q["F"]}); glog.append(dict(page=q["name"], F=q["F"], N=q["out_frames"]))
    for q in G["pops"]:
        gi.append({"mediaPoolItem": have[pop_paths[q["name"]]], "startFrame": 0, "endFrame": q["N"], "mediaType": 1, "trackIndex": 4, "recordFrame": start + q["F"]}); glog.append(dict(pop=q["name"], F=q["F"], N=q["N"]))
    mp.AppendToTimeline(gi)
    ai = [{"mediaPoolItem": have[DLG], "startFrame": 0, "endFrame": G.get("aroll_frames", G["total_frames"]), "mediaType": 2, "trackIndex": 1, "recordFrame": start},
          {"mediaPoolItem": have[music_f], "startFrame": 0, "endFrame": G["total_frames"], "mediaType": 2, "trackIndex": 2, "recordFrame": start}]
    for cu in AUD["cues"]:
        it = have[sfx_f[cu["kind"]]]; n = round(float(it.GetClipProperty("Frames") or 24))
        ai.append({"mediaPoolItem": it, "startFrame": 0, "endFrame": n, "mediaType": 2, "trackIndex": 3, "recordFrame": start + cu["frame"]})
    mp.AppendToTimeline(ai)
    for g in glog: tl.AddMarker(g["F"], "Blue" if "page" in g else "Green", g.get("page") or g.get("pop"), "placed by episode_pipeline.py", 1)
    if T.get("super_scale_4k"):
        for k, v in (("useCustomSettings", "1"), ("timelineOutputResMatchTimelineRes", "0"), ("timelineOutputResolutionWidth", "3840"), ("timelineOutputResolutionHeight", "2160")): tl.SetSetting(k, v)
        tl.SetSetting("superScale", 2)   # integer; the string "2" is refused
    logf = c.o(T.get("log_out", "edit/verification/resolve-build-{v}.json"))
    json.dump(dict(timeline=NAME, pieces=log, graphics=glog, lut_applied=lut_ok, audio_cues=len(AUD["cues"])), open(logf, "w"), indent=1)
    pm.SaveProject()
    V2, V3, A3 = tl.GetItemListInTrack("video", 3), tl.GetItemListInTrack("video", 4), tl.GetItemListInTrack("audio", 3)
    print(f"timeline: {NAME} | V1 {len(V)} gaps {gv} | LUT {lut_ok}/{len(V)} | pages {len(V2)}/{len(G['pages'])} pops {len(V3)}/{len(G['pops'])} | SFX {len(A3)}/{len(AUD['cues'])} | end {tl.GetEndFrame() - start} vs {G['total_frames']}")


# ------------------------------------------------------------------ captions and chapters
def aligned_words(c: Ctx):
    C = c.cfg["captions"]
    d = json.load(open(c.read_out(C["words"])))
    W = [(s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, s["text"].strip()) for s in d["transcription"] if s["text"].strip()]
    wt = []
    for a, b, t in W:
        if wt and (t.startswith("'") or not re.match(r"[A-Za-z0-9\"(]", t)): wa, wb, ws = wt[-1]; wt[-1] = (wa, b, ws + t)
        else: wt.append((a, b, t))
    sc = open(c.p(C["script"])).read().split(C.get("script_start", "## Cold open"))[1]
    for marker in C.get("script_drop", ["[END SCREEN]"]): sc = sc.replace(marker, "")
    sc = re.sub(r"\n## [^\n]*\n", "\n", sc); st = sc.split()
    norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))
    A = [norm(w) for w in st]; B = [norm(w[2]) for w in wt]
    BAD = set(C.get("misheard", []))
    NAMES = set(C.get("name_words", []))
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op == "equal": out += [(wt[j][0], wt[j][1], st[i1 + k]) for k, j in enumerate(range(j1, j2))]
        elif op == "insert": out += [wt[j] for j in range(j1, j2)]
        elif op == "replace":
            if any(B[j] in BAD for j in range(j1, j2)) or (i2 - i1) <= 3 and any(x in NAMES for x in A[i1:i2]):
                a, b = wt[j1][0], wt[j2 - 1][1]; n = i2 - i1
                out += [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n, st[i1 + k]) for k in range(n)]
            else: out += [wt[j] for j in range(j1, j2)]
        elif op == "delete":
            a = out[-1][1] if out else 0.0; b = wt[j1][0] if j1 < len(wt) else a + 0.3 * (i2 - i1); n = i2 - i1
            out += [(a + (b - a) * k / n, a + (b - a) * (k + 1) / n, st[i1 + k]) for k in range(n)]
    return out


def step_captions(c: Ctx, dry: bool):
    C = c.cfg["captions"]; out = aligned_words(c)
    FIX = C.get("fix", {})
    cues, cur = [], []
    def flush():
        if cur: cues.append((cur[0][0], cur[-1][1], " ".join(w[2] for w in cur))); cur.clear()
    MAXC, LINE = C.get("max_chars", 70), C.get("line_chars", 42)
    for w in out:
        text = " ".join(x[2] for x in cur + [w])
        if cur and (len(text) > MAXC or w[1] - cur[0][0] > C.get("max_s", 6.0)):
            k = max([i for i, x in enumerate(cur[:-1]) if x[2].endswith(",") and i >= 2] or [len(cur) - 1])
            rest = cur[k + 1:]; del cur[k + 1:]; flush(); cur.extend(rest)
        cur.append(w)
        if re.search(r"[.?!]\"?$", w[2]) and w[1] - cur[0][0] > 1.0: flush()
    flush()
    def wrap(t):
        if len(t) <= LINE: return t
        words = t.split(); best = None
        for k in range(1, len(words)):
            l1, l2 = " ".join(words[:k]), " ".join(words[k:])
            if len(l1) <= LINE and len(l2) <= LINE:
                sc_ = abs(len(l1) - len(l2)); best = min(best or (sc_, l1, l2), (sc_, l1, l2))
        return best[1] + "\n" + best[2] if best else t
    ts = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{int(round(s % 1 * 1000)) % 1000:03d}"
    lines = []
    for i, (a, b, t) in enumerate(cues, 1):
        nxt = cues[i][0] if i < len(cues) else b + 1
        for k, v in FIX.items(): t = re.sub(re.escape(k), v, t, flags=re.I)
        t = t.replace("—", ", ")
        lines += [str(i), f"{ts(a)} --> {ts(min(b + 0.25, nxt - 0.02))}", wrap(t), ""]
    f = c.o(C["out"]); open(f, "w").write("\n".join(lines)); print(f"captions: {f} ({len(cues)} cues)")


def step_chapters(c: Ctx, dry: bool):
    H = c.cfg["chapters"]; out = aligned_words(c)
    words = [re.sub(r"[^a-z']", "", w[2].lower()) for w in out]
    rows = []
    for ch in H["list"]:
        if not ch.get("phrase"): rows.append((0.0, ch["title"])); continue
        p = ch["phrase"].lower().split(); hit = [i for i in range(len(words) - len(p)) if words[i:i + len(p)] == p]
        if not hit: sys.exit(f"chapter phrase not found: {ch['phrase']}")
        rows.append((out[hit[0]][0], ch["title"]))
    body = "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {title}" for t, title in rows)
    f = c.o(H["out"]); open(f, "w").write(H.get("header", "") + body + "\n"); print(f"chapters: {f}\n{body}")


# ------------------------------------------------------------------ master and QA
def step_master(c: Ctx, dry: bool, name: str | None):
    Mc = c.cfg["master"]; T = c.cfg["timeline"]; NAME = name or T["name"].replace("{v}", c.v)
    outdir = Path(c.o(Mc["dir"] + "/x")).parent; base = Mc["name"].replace("{v}", c.v)
    from tools.editing.longform.qa_gate import check as qa_check
    ok, msg = qa_check(str(c.out), c.v, master=True)
    if not ok and c.out != c.proj: ok, msg = qa_check(str(c.proj), c.v, master=True)
    print("master gate:", msg)
    if dry: print(f"master: would render {NAME} -> {outdir}/{base}.mp4"); return
    if not ok: raise SystemExit("master: stopped by the cut-QA gate (run the qa step, fix or waive its block flags)")
    sys.path.insert(0, str(HERE))
    try:
        from tools.editing.longform.resolve_session import project
    except ImportError as exc:
        raise SystemExit("master: DaVinci Resolve session requires optional tools.editing.longform.resolve_session") from exc
    tl = [project.GetTimelineByIndex(i) for i in range(1, project.GetTimelineCount() + 1) if project.GetTimelineByIndex(i).GetName() == NAME][0]
    project.SetCurrentTimeline(tl)
    if not project.LoadRenderPreset(Mc["preset"]): raise SystemExit(f"master: render preset {Mc['preset']!r} not found in Resolve")
    sys.path.insert(0, str(HERE.parents[2]))
    try:
        from tools.editing.resolve.render import TAGS, apply_settings   # Rec.709 / Rec.709-A, so the master reads 1-1-1, not washed out
    except ImportError as exc:
        raise SystemExit("master: Resolve rendering requires optional tools.editing.resolve.render") from exc
    rs = {"SelectAllFrames": True, "TargetDir": str(outdir), "CustomName": base, **TAGS}
    if Mc.get("width"): rs.update(FormatWidth=Mc["width"], FormatHeight=Mc["height"])
    apply_settings(project, rs); j = project.AddRenderJob()
    if not j: raise SystemExit("master: AddRenderJob refused")
    project.StartRendering([j])
    while project.IsRenderingInProgress(): time.sleep(5)
    print("render:", project.GetRenderJobStatus(j))
    src = str(outdir / f"{base}.mp4"); yt = str(outdir / f"{base}--yt-level.mp4")
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    jj = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    ln = f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={jj['input_i']}:measured_TP={jj['input_tp']}:measured_LRA={jj['input_lra']}:measured_thresh={jj['input_thresh']}:offset={jj['target_offset']}:linear=true"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy", "-tag:v", "hvc1", "-af", ln, "-ar", "48000", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", yt], check=True)
    # phone copy tagged bt709 too; ffmpeg 9 needs setparams in the chain, the flags alone tag only the matrix (2026-10-20)
    phone = str(outdir / f"{base}--phone-540p.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", yt, "-vf", "scale=-2:540,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709",
                    "-c:v", "libx264", "-crf", "28", "-preset", "veryfast", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-c:a", "aac", "-b:a", "96k", phone], check=True)
    print(f"master: {yt} and phone copy")
    from tools.editing.longform.check_tags import check_many   # every delivery must read 1-1-1 (Rec.709), or players show it washed out
    tg = check_many([src, yt, phone]); vd = c.o(f"edit/verification/tags-{c.v}.json")
    os.makedirs(os.path.dirname(vd), exist_ok=True); json.dump(tg, open(vd, "w"), indent=1)
    for r in tg["files"]: print("tags:", ("ok   " if r["ok"] else "FAIL ") + r["message"])
    if not tg["ok"]: raise SystemExit(f"master: colour tags are not 1-1-1 (see {vd}); fix the render tags before promoting")
    cams = [c.p(os.path.join("a-roll", "sony" if "sony" in k else "obs", v["media"])) for k, v in T["cameras"].items()]
    cams = [x for x in cams if os.path.exists(x)][:1]
    if cams:
        g = subprocess.run([sys.executable, str(HERE / "grade_check.py"), "--render", yt, "--source", cams[0], "--out", c.o(f"edit/verification/grade-check-{c.v}/x")[:-2]], capture_output=True, text=True)
        print("grade check:", g.stdout.strip()[-300:])


def step_qa(c: Ctx, dry: bool):
    Q = c.cfg.get("qa", {})
    args = [str(Path(sys.executable)), str(HERE / "cut_qa.py"), "--plan", c.p(c.cfg["edit_plan"]), "--dialogue", c.read_out(c.cfg["voice"]["out"]),
            "--graphics", c.read_out(c.cfg["graphics"]["plan_out"]), "--audio-cues", c.read_out(c.cfg["audio"]["cues_out"]), "--project", str(c.out),
            "--out", c.o(Q.get("out", "edit/verification/cut-qa-{v}"))]
    for k, flag in (("verdicts", "--verdicts"), ("script", "--script"), ("prev_plan", "--prev-plan"), ("render", "--render"), ("words", "--words")):
        if Q.get(k): args += [flag, c.p(Q[k].replace("{v}", c.v))]
    if Q.get("skip"): args += ["--skip", Q["skip"]]
    args += ["--sources", ",".join(f"{k}={c.p(v['audio'])}" for k, v in c.cfg["sources"].items())]   # sync + clipped-word checks
    print("qa:", " ".join(args[2:6]), "...");
    if not dry: subprocess.run(args, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config"); ap.add_argument("steps", nargs="+", choices=["dialogue", "graphics", "audio", "timeline", "captions", "chapters", "master", "qa"])
    ap.add_argument("--out-root"); ap.add_argument("--timeline-name"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(); c = Ctx(a.config, a.out_root)
    for s in a.steps:
        t0 = time.time()
        if s in ("timeline", "master"): {"timeline": step_timeline, "master": step_master}[s](c, a.dry_run, a.timeline_name)
        else: globals()[f"step_{s}"](c, a.dry_run)
        print(f"  ({s}: {time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
