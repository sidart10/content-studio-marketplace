#!/usr/bin/env python3
"""One numbered comparison clip for picking a Short's music: the same opening under each track, a label bar per take.

    music_audition.py --video CUT_WITH_VOICE.mov --voice VOICE.wav --out OUT.mp4 [--seconds 17] [--music-start 0]
                      --track "Vastness=workspace/4-Resources/sound-library/music/cinematic-epic/vastness--mixkit-music-184.mp3" ...

Each take is add_music_bed.py at its defaults (or at --under/--duck, the master's level) over --seconds of the cut (so it sounds as it would in the master),
scaled to 720x1280 with "N  Name" in a dark bar near the bottom, then all takes are joined in order. A track may set
its own start with "Name=path@42" (seconds into the music). Sid picks by number on his phone (2026-10-22: "Any other
music that we can use?"; he compared six numbered takes in one clip).
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # rerun under the workspace .venv
    for parent in Path(__file__).resolve().parents:
        venv = parent / ".venv/bin/python"
        if venv.is_file():
            os.execv(str(venv), [str(venv), *sys.argv])
    raise

HERE = Path(__file__).resolve().parent
FONT = engine_root() / "tools/motion/runtime/fonts/Anton-Regular.ttf"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", type=Path, required=True, help="the cut with voice (and SFX), no music")
    ap.add_argument("--voice", type=Path, required=True, help="the narration on the cut's clock, for ducking")
    ap.add_argument("--track", action="append", required=True, help='"Name=path" or "Name=path@start_s"')
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seconds", type=float, default=17)
    # the level the master will use, so Sid judges each bed as it will sound (How AI learns, 2026-11-12: beds 4 dB lower)
    ap.add_argument("--under", type=float, default=None, help="passed to add_music_bed.py (its default when omitted)")
    ap.add_argument("--duck", type=float, default=None, help="passed to add_music_bed.py (its default when omitted)")
    a = ap.parse_args()
    level = (["--under", str(a.under)] if a.under is not None else []) + (["--duck", str(a.duck)] if a.duck is not None else [])
    font = ImageFont.truetype(str(FONT), 58)
    with tempfile.TemporaryDirectory() as tmp:
        takes = []
        for i, spec in enumerate(a.track, 1):
            name, _, rest = spec.partition("=")
            path, _, start = rest.partition("@")
            music = Path(path)
            if start:
                music = Path(tmp, f"m{i}.wav")
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", start, "-i", path, str(music)], check=True)
            raw = Path(tmp, f"raw{i}.mp4")
            subprocess.run([sys.executable, str(HERE / "add_music_bed.py"), "--video", str(a.video), "--music", str(music),
                            "--voice", str(a.voice), "--out", str(raw), "--start", "0", "--duration", str(a.seconds), *level],
                           check=True, capture_output=True, stdin=subprocess.DEVNULL)
            lab = Image.new("RGBA", (720, 130), (0, 0, 0, 190))
            d = ImageDraw.Draw(lab)
            text = f"{i}   {name}"
            d.text(((720 - d.textlength(text, font=font)) / 2, 28), text, font=font, fill="white")
            lab.save(Path(tmp, f"lab{i}.png"))
            take = Path(tmp, f"take{i}.mp4")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw), "-i", str(Path(tmp, f"lab{i}.png")), "-filter_complex",
                            "[0:v]scale=720:1280[v];[v][1:v]overlay=0:1150", "-c:v", "libx264", "-crf", "26", "-c:a", "aac", "-b:a", "160k",
                            "-ar", "48000", str(take)], check=True, stdin=subprocess.DEVNULL)
            takes.append(take)
            print(i, name)
        lst = Path(tmp, "list.txt")
        lst.write_text("".join(f"file '{t}'\n" for t in takes))
        a.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(a.out)], check=True)
    print(a.out)


if __name__ == "__main__":
    main()
