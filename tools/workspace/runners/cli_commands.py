"""Argparse registration and thin dispatch from `cs` subcommands to canonical `tools.*` modules."""
from __future__ import annotations

from contextlib import contextmanager
import argparse
import json
import os
from pathlib import Path
from typing import Any, Callable, Iterator

from tools.posting.shared.context import DirectContext, open_direct_context
from tools.shared.http_safety import HttpSafetyError


def _emit(payload: dict[str, Any], *, as_json: bool = True, text_fn: Callable[[dict[str, Any]], str] | None = None) -> int:
    if not as_json and text_fn is not None:
        print(text_fn(payload))
    else:
        print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload.get("ok", True) else 1


def _open_ctx(args: argparse.Namespace, resolve_workspace: Callable[[Path | None], Path]) -> DirectContext:
    ws = resolve_workspace(getattr(args, "workspace", None))
    return open_direct_context(
        ws,
        backend_name=getattr(args, "backend", "env"),
        allow_process_env=not getattr(args, "no_process_env", False),
        vault=getattr(args, "vault", "Content Studio"),
        item=getattr(args, "item", "credentials"),
    )


@contextmanager
def _workspace_env(ws: Path) -> Iterator[None]:
    prev = os.environ.get("CONTENT_STUDIO_WORKSPACE")
    os.environ["CONTENT_STUDIO_WORKSPACE"] = str(ws)
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("CONTENT_STUDIO_WORKSPACE", None)
        else:
            os.environ["CONTENT_STUDIO_WORKSPACE"] = prev


def _add_backend_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--backend", default="env", help="Credential backend (env|keychain|1password)")
    p.add_argument("--vault", default="Content Studio")
    p.add_argument("--item", default="credentials")
    p.add_argument("--no-process-env", action="store_true")
    p.add_argument("--json", action="store_true", help="Emit JSON output")


def _add_poll_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--poll-interval", type=float, default=None, help="Override async job polling interval in seconds")
    p.add_argument("--max-polls", type=int, default=None, help="Override maximum async job poll attempts")


def _add_publish_approval_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--approval-id", default=None, help="Approval ledger entry ID covering this post")
    p.add_argument("--piece", default=None, help="Piece identifier matched by the approval entry")


@contextmanager
def _scoped_env(ctx: DirectContext, key_names: tuple[str, ...]) -> Iterator[None]:
    """Propagate credentials from ctx.backend into os.environ for child canonical tools, then restore."""
    saved: dict[str, str | None] = {name: os.environ.get(name) for name in key_names}
    try:
        for name in key_names:
            val = ctx.get_key(name)
            if val is not None:
                os.environ[name] = val
            elif not ctx.allow_process_env:
                os.environ.pop(name, None)
        yield
    finally:
        for name, prev in saved.items():
            if prev is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = prev


def _resolve_model_entry(model_id: str) -> dict[str, Any]:
    """Look up a model entry from workspace-effective models config (falling back to models.public.json)."""
    from tools.generation import registry

    cfg = registry.load_effective_config()
    entry = (cfg.get("models") or {}).get(model_id)
    if isinstance(entry, dict):
        return entry
    pub_path = Path(registry.CONFIG_PATH).with_name("models.public.json")
    if pub_path.is_file():
        pub_cfg = json.loads(pub_path.read_text(encoding="utf-8"))
        pub_entry = (pub_cfg.get("models") or {}).get(model_id)
        if isinstance(pub_entry, dict):
            return pub_entry
    raise HttpSafetyError(
        "unpriced_model",
        model_id,
        hint=f"Model '{model_id}' is not registered with pricing in tools/generation/models.json.",
    )


def _estimate_direct_usd(
    ws: Path,
    model_id: str,
    *,
    count: int = 1,
    seconds: float | None = None,
) -> float:
    from tools.generation import registry

    with _workspace_env(ws):
        model = _resolve_model_entry(model_id)
        try:
            cost = registry.estimate_usd(model, seconds, None, count=count)
        except registry.NoPrice as exc:
            raise HttpSafetyError("unpriced_model", model_id, hint=str(exc)) from None
    if cost <= 0:
        if seconds is not None and seconds > 0:
            return 0.0001
        raise HttpSafetyError(
            "unpriced_model",
            model_id,
            hint=f"Model '{model_id}' resolved to a non-positive price ({cost}).",
        )
    return float(cost)


def _poll_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    if getattr(args, "poll_interval", None) is not None:
        kwargs["poll_interval"] = args.poll_interval
    if getattr(args, "max_polls", None) is not None:
        kwargs["max_polls"] = args.max_polls
    return kwargs


def _dry_run_preview(
    *,
    provider: str,
    action: str,
    units: str,
    details: dict[str, Any],
    flag: str = "--yes",
) -> dict[str, Any]:
    return {
        "ok": True,
        "dry_run": True,
        "approval_required": True,
        "flag_to_execute": flag,
        "provider": provider,
        "action": action,
        "estimated_units": units,
        "details": details,
    }


def _authorize_spend(
    ws: Path,
    *,
    provider: str,
    estimate: float,
    caller: str,
    decision_type: str,
    video: str | None = None,
) -> Any:
    from tools.shared import spend_gate

    with _workspace_env(ws):
        return spend_gate.authorize(
            provider,
            estimate,
            caller=caller,
            video=video,
            decision_type=decision_type,
        )


def _reject_flag(flag_name: str, reason: str) -> None:
    raise HttpSafetyError("unsupported_flag", flag_name, hint=reason)


def _run_canonical_gen_action(
    ctx: DirectContext,
    args: argparse.Namespace,
) -> int:
    if args.gen_cmd != "image" and args.provider != "fal":
        raise HttpSafetyError(
            "unsupported_provider_for_action",
            "provider",
            hint=(
                f"`cs gen {args.gen_cmd}` is only supported with `--provider fal` "
                f"(got `--provider {args.provider}`). Use `cs gen image --provider {args.provider}` for image generation."
            ),
        )
    details = {
        "prompt": args.prompt,
        "output": str(Path(args.out).expanduser().resolve()),
        "provider": args.provider,
        "model": args.model,
        "aspect_ratio": args.aspect_ratio or "16:9",
        "size": args.size or "1024x1024",
        "image_url": args.image_url,
        "project_id": args.project,
    }
    if not args.yes:
        return _emit(
            _dry_run_preview(
                provider=args.provider,
                action=f"gen_{args.gen_cmd}",
                units="1 generation request",
                details=details,
            )
        )

    if args.provider == "openai" and args.gen_cmd == "image":
        from tools.generation.adapters import openai_image

        if args.image_url is not None:
            _reject_flag("--image-url", "Direct OpenAI image generation via `cs gen image --provider openai` does not accept --image-url.")
        if args.aspect_ratio is not None:
            _reject_flag("--aspect-ratio", "Use --size (e.g. 1024x1024, 1536x1024) with --provider openai.")
        if args.poll_interval is not None or args.max_polls is not None:
            _reject_flag("--poll-interval/--max-polls", "Direct OpenAI image generation is synchronous and does not accept polling flags.")

        api_key = ctx.require_key("OPENAI_API_KEY", provider_hint="openai")
        est_usd = _estimate_direct_usd(ctx.workspace, "openai-gpt-image-1", count=1)
        ticket = _authorize_spend(
            ctx.workspace,
            provider="image",
            estimate=est_usd,
            caller="cs.gen.image.openai",
            decision_type="image_generation",
            video=args.project,
        )
        res = openai_image.run(
            args.prompt,
            args.out,
            model=args.model or "gpt-image-1",
            size=args.size or "1024x1024",
            api_key=api_key,
        )
        ticket.record(est_usd, provider="openai", model=res["model"])
        return _emit({**res, "estimated_usd": est_usd})

    if args.provider == "gemini" and args.gen_cmd == "image":
        from tools.generation.adapters import gemini_image

        if args.image_url is not None:
            _reject_flag("--image-url", "Direct Gemini Imagen via `cs gen image --provider gemini` does not accept --image-url.")
        if args.size is not None:
            _reject_flag("--size", "Use --aspect-ratio (e.g. 16:9, 9:16, 1:1) with --provider gemini.")
        if args.poll_interval is not None or args.max_polls is not None:
            _reject_flag("--poll-interval/--max-polls", "Direct Gemini Imagen generation is synchronous and does not accept polling flags.")

        api_key = ctx.require_key("GEMINI_API_KEY", provider_hint="gemini")
        est_usd = _estimate_direct_usd(ctx.workspace, "gemini-imagen-4", count=1)
        ticket = _authorize_spend(
            ctx.workspace,
            provider="image",
            estimate=est_usd,
            caller="cs.gen.image.gemini",
            decision_type="image_generation",
            video=args.project,
        )
        res = gemini_image.run(
            args.prompt,
            args.out,
            model=args.model or "imagen-4.0-generate-001",
            aspect_ratio=args.aspect_ratio or "16:9",
            api_key=api_key,
        )
        ticket.record(est_usd, provider="gemini", model=res["model"])
        return _emit({**res, "estimated_usd": est_usd})

    if args.gen_cmd == "upscale":
        raise HttpSafetyError(
            "unsupported_action",
            "upscale",
            hint="Upscaling runs through its dedicated tool (`tools.thumbnails.generation.fal_api` / `esrgan`), not `cs gen upscale --provider fal`.",
        )
    if args.gen_cmd == "edit" and not args.image_url:
        raise HttpSafetyError(
            "missing_argument",
            "image_url",
            hint="`cs gen edit --provider fal` requires `--image-url`.",
        )
    if args.size is not None:
        _reject_flag("--size", "Use --aspect-ratio with `cs gen --provider fal` (tools.generation.generate does not accept --size).")
    if args.poll_interval is not None or args.max_polls is not None:
        _reject_flag("--poll-interval/--max-polls", "`tools.generation.generate` manages polling internally and does not accept polling override flags.")

    from tools.generation import generate as gen_mod

    job = "video" if args.gen_cmd == "video" else "image"
    argv = ["run", "--job", job, "--prompt", args.prompt, "--out", str(args.out)]
    if args.model:
        argv += ["--model", args.model]
    if args.image_url:
        argv += ["--image", args.image_url]
    if args.aspect_ratio:
        argv += ["--aspect", args.aspect_ratio]
    if args.project:
        argv += ["--video", args.project]
    with _workspace_env(ctx.workspace), _scoped_env(ctx, ("FAL_KEY", "FAL_AI_API_KEY")):
        return int(gen_mod.main(argv))


def register_runner_commands(sub: argparse._SubParsersAction) -> None:
    """Attach workspace, local media/motion, generation, social, and companion commands."""
    # cs status
    p_st = sub.add_parser("status", allow_abbrev=False, help="Show workspace project phases, pending approvals, banks, releases, and spend")
    p_st.add_argument("--json", action="store_true")

    # cs recall
    p_rec = sub.add_parser("recall", allow_abbrev=False, help="Search past projects, scripts, social drafts, and banks")
    p_rec.add_argument("query", help="Search query terms")
    p_rec.add_argument("--limit", type=int, default=20)
    p_rec.add_argument("--json", action="store_true")

    # cs reindex
    p_idx = sub.add_parser("reindex", allow_abbrev=False, help="Rebuild projects/index.json and refresh bank catalogs")
    p_idx.add_argument("--dry-run", action="store_true")
    p_idx.add_argument("--json", action="store_true")

    # cs graph
    p_grp = sub.add_parser("graph", allow_abbrev=False, help="Build and query the workspace Content Graph (`build`, `find`, `around`, `strays`, `unused`, `tree`, `goals`, `status`)")
    p_grp.add_argument("graph_args", nargs=argparse.REMAINDER)

    # cs media
    p_med = sub.add_parser("media", allow_abbrev=False, help="Cross-platform FFmpeg media utilities")
    msub = p_med.add_subparsers(dest="media_cmd", required=True)
    p_mp = msub.add_parser("probe", allow_abbrev=False, help="Inspect video/audio duration, dimensions, codecs, and optional LUFS")
    p_mp.add_argument("path", type=Path)
    p_mp.add_argument("--lufs", action="store_true")
    p_mcs = msub.add_parser("cut-silence", allow_abbrev=False, help="Detect and trim silent spans using FFmpeg")
    p_mcs.add_argument("input", type=Path)
    p_mcs.add_argument("-o", "--out", type=Path, required=True)
    p_mcs.add_argument("--noise-db", type=float, default=-35.0)
    p_mcs.add_argument("--min-silence", type=float, default=0.45)
    p_mcs.add_argument("--pad", type=float, default=0.08)
    p_mcs.add_argument("--dry-run", action="store_true")
    p_mm = msub.add_parser("mix-audio", allow_abbrev=False, help="Normalize voice and optionally duck/mix a music bed to target LUFS")
    p_mm.add_argument("voice", type=Path)
    p_mm.add_argument("-o", "--out", type=Path, required=True)
    p_mm.add_argument("--music", type=Path, default=None)
    p_mm.add_argument("--music-db", type=float, default=-20.0)
    p_mm.add_argument("--target-lufs", type=float, default=-14.0)
    p_mm.add_argument("--dry-run", action="store_true")
    p_mtr = msub.add_parser("transcribe", allow_abbrev=False, help="Transcribe local audio/video offline via whisper-cli into SRT and optional word JSON")
    p_mtr.add_argument("media", type=Path)
    p_mtr.add_argument("-o", "--out", type=Path, required=True)
    p_mtr.add_argument("--words-out", type=Path, default=None)
    p_mtr.add_argument("--model", type=Path, default=None)
    p_mtr.add_argument("--language", default="en")
    p_mtr.add_argument("--max-words", type=int, default=6)
    p_mtr.add_argument("--script", default=None, help="Optional script text or file path for exact word alignment")
    p_mtr.add_argument("--dry-run", action="store_true")
    p_mcap = msub.add_parser("caption", allow_abbrev=False, help="Generate a timed SRT caption file from text/script or local --audio transcription")
    p_mcap.add_argument("text", nargs="?", default=None, help="Caption text or path to a text file (omit when using --audio)")
    p_mcap.add_argument("-o", "--out", type=Path, required=True)
    p_mcap.add_argument("--duration", type=float, default=None)
    p_mcap.add_argument("--max-words", type=int, default=None)
    p_mcap.add_argument("--audio", type=Path, default=None, help="Audio/video file to transcribe locally with whisper-cli")
    p_mcap.add_argument("--words-out", type=Path, default=None)
    p_mcap.add_argument("--model", type=Path, default=None)
    p_mcap.add_argument("--language", default="en")
    p_mcap.add_argument("--script", default=None, help="Optional script text or file path for exact word alignment with --audio")
    p_mcap.add_argument("--dry-run", action="store_true")
    p_mburn = msub.add_parser("burn-captions", allow_abbrev=False, help="Burn an SRT caption file onto a video")
    p_mburn.add_argument("video", type=Path)
    p_mburn.add_argument("srt", type=Path)
    p_mburn.add_argument("-o", "--out", type=Path, required=True)
    p_mburn.add_argument("--preset", choices=("landscape", "vertical"), default="landscape")
    p_mburn.add_argument("--font-size", type=int, default=None)
    p_mburn.add_argument("--margin-v", type=int, default=None)
    p_mburn.add_argument("--dry-run", action="store_true")
    p_msh = msub.add_parser("contact-sheet", allow_abbrev=False, help="Extract an evenly spaced PNG QA contact sheet")
    p_msh.add_argument("video", type=Path)
    p_msh.add_argument("-o", "--out", type=Path, required=True)
    p_msh.add_argument("--cols", type=int, default=3)
    p_msh.add_argument("--rows", type=int, default=2)
    p_msh.add_argument("--width", type=int, default=480)
    p_msh.add_argument("--dry-run", action="store_true")
    p_mrs = msub.add_parser("render-short", allow_abbrev=False, help="Render a 9:16 H.264/AAC vertical Short with optional audio and captions")
    p_mrs.add_argument("video", type=Path)
    p_mrs.add_argument("-o", "--out", type=Path, required=True)
    p_mrs.add_argument("--audio", type=Path, default=None)
    p_mrs.add_argument("--srt", type=Path, default=None)
    p_mrs.add_argument("--width", type=int, default=1080)
    p_mrs.add_argument("--height", type=int, default=1920)
    p_mrs.add_argument("--dry-run", action="store_true")

    # cs motion
    p_mot = sub.add_parser("motion", allow_abbrev=False, help="HyperFrames HTML/CSS/Canvas motion render and preview")
    motsub = p_mot.add_subparsers(dest="motion_cmd", required=True)
    p_mr = motsub.add_parser("render", allow_abbrev=False, help="Render a HyperFrames scene directory to video")
    p_mr.add_argument("scene_dir", type=Path)
    p_mr.add_argument("-o", "--out", type=Path, required=True)
    p_mr.add_argument("--composition", default=None)
    p_mr.add_argument("--fps", type=int, default=30)
    p_mr.add_argument("--quality", choices=("draft", "looks", "delivery"), default=None)
    p_mr.add_argument("--format", dest="fmt", choices=("mp4", "webm", "mov", "gif", "png-sequence", "hls"), default=None)
    p_mr.add_argument("--package", default=None)
    p_mr.add_argument("--contact-sheet", type=Path, default=None)
    p_mr.add_argument("--dry-run", action="store_true")
    p_mprev = motsub.add_parser("preview", allow_abbrev=False, help="Preview a HyperFrames scene locally")
    p_mprev.add_argument("scene_dir", type=Path)
    p_mprev.add_argument("--port", type=int, default=3002)
    p_mprev.add_argument("--foreground", action="store_true", help="Run preview in foreground instead of --background")
    p_mprev.add_argument("--stop", action="store_true", help="Stop background preview server on --port")
    p_mprev.add_argument("--package", default=None)
    p_mprev.add_argument("--dry-run", action="store_true")

    # cs voice (canonical presenter/voice + audio/music)
    p_voice = sub.add_parser("voice", allow_abbrev=False, help="ElevenLabs narration and music generation (delegates to canonical spend-gated tools)")
    _add_backend_flags(p_voice)
    vsub = p_voice.add_subparsers(dest="voice_cmd", required=True)
    p_vs = vsub.add_parser("speak", allow_abbrev=False, help="Synthesize narration via tools.presenter.voice.presenter_voice")
    p_vs.add_argument("text")
    p_vs.add_argument("-o", "--out", type=Path, required=True)
    p_vs.add_argument("--preset", default="natural")
    p_vs.add_argument("--voice-id", default=None)
    p_vs.add_argument("--model-id", default=None)
    p_vs.add_argument("--output-format", default=None)
    p_vs.add_argument("--project", default=None)
    p_vs.add_argument("--yes", action="store_true", help="Execute through spend-gated presenter_voice")
    p_vm = vsub.add_parser("music", allow_abbrev=False, help="Compose music track via tools.audio.music.eleven_music")
    p_vm.add_argument("prompt")
    p_vm.add_argument("-o", "--out", type=Path, required=True)
    p_vm.add_argument("--duration-ms", type=int, default=30000)
    p_vm.add_argument("--model-id", default=None)
    p_vm.add_argument("--vocals", action="store_true", help="Allow vocals (default: instrumental only)")
    p_vm.add_argument("--project", default=None)
    p_vm.add_argument("--yes", action="store_true")
    p_vsfx = vsub.add_parser("sfx", allow_abbrev=False, help="Preview or route SFX generation")
    p_vsfx.add_argument("prompt")
    p_vsfx.add_argument("-o", "--out", type=Path, required=True)
    p_vsfx.add_argument("--duration", type=float, default=None)
    p_vsfx.add_argument("--project", default=None)
    p_vsfx.add_argument("--yes", action="store_true")

    # cs gen (canonical tools.generation.generate + adapters)
    p_gen = sub.add_parser("gen", allow_abbrev=False, help="AI image/edit/upscale/video generation via tools.generation (dry-run unless --yes)")
    _add_backend_flags(p_gen)
    gsub = p_gen.add_subparsers(dest="gen_cmd", required=True)
    p_gmenu = gsub.add_parser("menu", allow_abbrev=False, help="Show available generation models and prices via tools.generation.generate")
    p_gmenu.add_argument("--job", default="video", choices=("image", "video"))
    p_gmenu.add_argument("--video-type", default=None)
    p_gkeys = gsub.add_parser("keys", allow_abbrev=False, help="Show generation provider key names and configured booleans")
    p_gkeys.add_argument("--job", default="video", choices=("image", "video"))
    p_gquote = gsub.add_parser("quote", allow_abbrev=False, help="Estimate generation cost via tools.generation.generate")
    p_gquote.add_argument("--job", default="video", choices=("image", "video"))
    p_gquote.add_argument("--model", default=None)
    p_gquote.add_argument("--seconds", type=int, default=None)
    p_gquote.add_argument("--resolution", default=None)
    p_gquote.add_argument("--n", type=int, default=1)
    for kind in ("image", "edit", "upscale", "video"):
        pg = gsub.add_parser(kind, allow_abbrev=False, help=f"Generate/process {kind}")
        pg.add_argument("prompt")
        pg.add_argument("-o", "--out", type=Path, required=True)
        pg.add_argument("--provider", choices=("fal", "gemini", "openai"), default="fal")
        pg.add_argument("--model", default=None)
        pg.add_argument("--image-url", default=None)
        pg.add_argument("--aspect-ratio", default=None)
        pg.add_argument("--size", default=None)
        pg.add_argument("--project", default=None)
        _add_poll_flags(pg)
        pg.add_argument("--yes", action="store_true")

    # cs study (canonical analyze_reference_gemini)
    p_study = sub.add_parser("study", allow_abbrev=False, help="Reference video analysis via tools.editing.longform.analyze_reference_gemini")
    _add_backend_flags(p_study)
    ssub = p_study.add_subparsers(dest="study_cmd", required=True)
    p_sv = ssub.add_parser("video", allow_abbrev=False, help="Analyze pacing, hooks, and structure of a local video or YouTube URL")
    p_sv.add_argument("media", type=str, help="Local video file path or public YouTube URL")
    p_sv.add_argument("--out-dir", type=Path, default=None)
    p_sv.add_argument("--prompt", choices=("reel", "vlog"), default="reel")
    p_sv.add_argument("--model", default="gemini-2.5-flash")
    p_sv.add_argument("--project", default=None)
    p_sv.add_argument("--yes", action="store_true")

    # cs transcribe (canonical openai_transcribe adapter)
    p_tr = sub.add_parser("transcribe", allow_abbrev=False, help="Transcribe audio/video via OpenAI Whisper adapter (dry-run unless --yes)")
    _add_backend_flags(p_tr)
    p_tr.add_argument("audio", type=Path)
    p_tr.add_argument("-o", "--out", type=Path, default=None)
    p_tr.add_argument("--model", default="whisper-1")
    p_tr.add_argument("--format", dest="response_format", default="srt")
    p_tr.add_argument("--language", default=None)
    p_tr.add_argument("--project", default=None)
    p_tr.add_argument("--yes", action="store_true")

    # cs sfx (canonical fetch_sound_library)
    p_sfx = sub.add_parser("sfx", allow_abbrev=False, help="Search and fetch licensed CC0 SFX via tools.audio.catalog.fetch_sound_library")
    _add_backend_flags(p_sfx)
    sfxsub = p_sfx.add_subparsers(dest="sfx_cmd", required=True)
    p_sfxs = sfxsub.add_parser("search", allow_abbrev=False, help="Search Freesound CC0 effects")
    p_sfxs.add_argument("query")
    p_sfxs.add_argument("--limit", type=int, default=10)
    p_sfxd = sfxsub.add_parser("download", allow_abbrev=False, help="Fetch a Freesound CC0 search pair into the sound bank")
    p_sfxd.add_argument("pair", help='Search pair formatted as "<query>:<category>"')
    p_sfxd.add_argument("--limit", type=int, default=1)
    p_sfxd.add_argument("--dry-run", action="store_true")

    # cs presenter (canonical render_avatar_lines)
    p_pres = sub.add_parser("presenter", allow_abbrev=False, help="Optional HeyGen avatar video rendering via tools.presenter.avatar.render_avatar_lines")
    _add_backend_flags(p_pres)
    prsub = p_pres.add_subparsers(dest="presenter_cmd", required=True)
    p_prr = prsub.add_parser("render", allow_abbrev=False, help="Render an avatar presenter clip")
    p_prr.add_argument("script", nargs="?", default="", help="Spoken text or path (optional when --audio-url or --audio-asset-id is supplied)")
    p_prr.add_argument("-o", "--out", type=Path, required=True)
    p_prr.add_argument("--avatar-id", default=None)
    p_prr.add_argument("--voice-id", default=None)
    p_prr.add_argument("--audio-url", default=None)
    p_prr.add_argument("--audio-asset-id", default=None)
    p_prr.add_argument("--width", type=int, default=None)
    p_prr.add_argument("--height", type=int, default=None)
    p_prr.add_argument("--project", default=None)
    _add_poll_flags(p_prr)
    p_prr.add_argument("--yes", action="store_true")

    # cs publish
    p_pub = sub.add_parser("publish", allow_abbrev=False, help="Pre-publish verification and 5-platform publishing (dry-run unless --confirm-publish)")
    _add_backend_flags(p_pub)
    pubsub = p_pub.add_subparsers(dest="publish_cmd", required=True)
    p_pc = pubsub.add_parser("check", allow_abbrev=False, help="Run caption lint, media check, and credential check before publishing")
    p_pc.add_argument("platform", choices=("youtube", "instagram", "linkedin", "x", "tiktok"))
    p_pc.add_argument("--caption", default="")
    p_pc.add_argument("--caption-file", type=Path, default=None)
    p_pc.add_argument("--media", type=Path, default=None)
    p_pc.add_argument("--media-url", default=None)

    p_pyt = pubsub.add_parser("youtube", allow_abbrev=False, help="Upload video to YouTube Data API v3 (defaults to unlisted)")
    p_pyt.add_argument("video", type=Path)
    p_pyt.add_argument("--title", required=True)
    p_pyt.add_argument("--description", default="")
    p_pyt.add_argument("--tags", default="")
    p_pyt.add_argument("--privacy", choices=("private", "unlisted", "public"), default="unlisted")
    p_pyt.add_argument("--thumbnail", type=Path, default=None)
    p_pyt.add_argument("--category-id", default="28")
    p_pyt.add_argument("--made-for-kids", action="store_true")
    p_pyt.add_argument("--synthetic-media", action="store_true")
    p_pyt.add_argument("--short", dest="is_short", action="store_true")
    p_pyt.add_argument("--project", default=None)
    _add_publish_approval_flags(p_pyt)
    p_pyt.add_argument("--confirm-publish", action="store_true")

    p_pig = pubsub.add_parser("instagram", allow_abbrev=False, help="Publish Reel/image/carousel via Instagram Graph API v23.0")
    p_pig.add_argument("--media-url", default=None)
    p_pig.add_argument("--media-urls", action="append", default=[], help="Public HTTPS media URLs for CAROUSEL (repeatable or comma-separated)")
    p_pig.add_argument("--media", type=Path, default=None)
    p_pig.add_argument("--caption", default="")
    p_pig.add_argument("--media-type", choices=("REELS", "IMAGE", "VIDEO", "STORIES", "CAROUSEL"), default="REELS")
    p_pig.add_argument("--cover-url", default=None)
    p_pig.add_argument("--no-share-to-feed", action="store_true", help="Do not share Reel to main profile grid")
    p_pig.add_argument("--project", default=None)
    _add_poll_flags(p_pig)
    _add_publish_approval_flags(p_pig)
    p_pig.add_argument("--confirm-publish", action="store_true")

    p_pli = pubsub.add_parser("linkedin", allow_abbrev=False, help="Publish text/image/document/video via LinkedIn REST /rest/posts")
    p_pli.add_argument("text")
    p_pli.add_argument("--media", type=Path, default=None)
    p_pli.add_argument("--media-kind", choices=("image", "document", "video"), default=None)
    p_pli.add_argument("--first-comment", default=None)
    p_pli.add_argument("--author-urn", default=None)
    p_pli.add_argument("--project", default=None)
    _add_poll_flags(p_pli)
    _add_publish_approval_flags(p_pli)
    p_pli.add_argument("--confirm-publish", action="store_true")

    p_px = pubsub.add_parser("x", allow_abbrev=False, help="Publish post/thread with native v2 media upload on X")
    p_px.add_argument("text")
    p_px.add_argument("--media", action="append", type=Path, default=[])
    p_px.add_argument("--thread", action="append", default=[])
    p_px.add_argument("--project", default=None)
    _add_poll_flags(p_px)
    _add_publish_approval_flags(p_px)
    p_px.add_argument("--confirm-publish", action="store_true")

    p_ptt = pubsub.add_parser("tiktok", allow_abbrev=False, help="Upload local video to TikTok Inbox draft (FILE_UPLOAD)")
    p_ptt.add_argument("video", type=Path)
    p_ptt.add_argument("--project", default=None)
    _add_poll_flags(p_ptt)
    _add_publish_approval_flags(p_ptt)
    p_ptt.add_argument("--confirm-publish", action="store_true")

    # cs analytics
    p_ana = sub.add_parser("analytics", allow_abbrev=False, help="Pull owned post analytics across YouTube, Instagram, LinkedIn, X, and TikTok")
    _add_backend_flags(p_ana)
    asub = p_ana.add_subparsers(dest="analytics_cmd", required=True)
    p_ap = asub.add_parser("pull", allow_abbrev=False, help="Pull metrics for recorded releases into analytics/metrics.json")
    p_ap.add_argument("--project", default=None)
    p_ap.add_argument("--platform", action="append", default=[])
    for plat in ("youtube", "instagram", "linkedin", "x", "tiktok"):
        pp = asub.add_parser(plat, allow_abbrev=False, help=f"Fetch metrics for one {plat} post ID")
        pp.add_argument("remote_id")

    # cs studio
    p_stu = sub.add_parser("studio", allow_abbrev=False, help="Sync with your self-hosted Studio Cloudflare Worker")
    _add_backend_flags(p_stu)
    stsub = p_stu.add_subparsers(dest="studio_cmd", required=True)
    stsub.add_parser("status", allow_abbrev=False, help="Check Studio Worker health")
    p_sp = stsub.add_parser("push", allow_abbrev=False, help="Push workspace project status to Studio")
    p_sp.add_argument("--project", default=None)
    p_sp.add_argument("--dry-run", action="store_true")
    stsub.add_parser("pull", allow_abbrev=False, help="Pull pending Studio inbox decisions/requests")

    # cs dm
    p_dm = sub.add_parser("dm", allow_abbrev=False, help="Manage your self-hosted Comment-to-DM Cloudflare Worker")
    _add_backend_flags(p_dm)
    dsub = p_dm.add_subparsers(dest="dm_cmd", required=True)
    dsub.add_parser("status", allow_abbrev=False, help="List active Comment-to-DM rules")
    p_dmo = dsub.add_parser("offers", allow_abbrev=False, help="List Comment-to-DM offers or fetch one offer by ID")
    p_dmo.add_argument("--offer-id", type=int, default=None)
    p_dmo.add_argument("--status", default=None)
    for name in ("plan", "apply"):
        pd = dsub.add_parser(name, allow_abbrev=False, help=f"{'Validate' if name == 'plan' else 'Apply'} a Comment-to-DM rule")
        pd.add_argument("--post-id", required=True)
        pd.add_argument("--keyword", required=True)
        pd.add_argument("--dm-text", required=True)
        pd.add_argument("--reply-text", default=None)
        if name == "apply":
            pd.add_argument("--confirm", action="store_true", help="Confirm live rule write")


RUNNER_COMMANDS = frozenset({
    "status", "recall", "reindex", "graph",
    "media", "motion",
    "voice", "gen", "study", "transcribe", "sfx", "presenter",
    "publish", "analytics",
    "studio", "dm",
})


def dispatch_runner_command(
    args: argparse.Namespace,
    resolve_workspace: Callable[[Path | None], Path],
) -> int:
    cmd = args.command
    if cmd == "status":
        from tools.workspace.workspace_status import format_status_text, workspace_summary

        rep = workspace_summary(resolve_workspace(args.workspace))
        return _emit(rep, as_json=args.json, text_fn=format_status_text)

    if cmd == "recall":
        from tools.workspace.recall import recall_workspace

        return _emit(recall_workspace(resolve_workspace(args.workspace), args.query, limit=args.limit), as_json=True)

    if cmd == "reindex":
        from tools.workspace.recall import reindex_workspace

        return _emit(reindex_workspace(resolve_workspace(args.workspace), dry_run=args.dry_run), as_json=True)

    if cmd == "graph":
        from tools.workspace import graph as graph_mod

        ws = resolve_workspace(args.workspace)
        graph_args = list(getattr(args, "graph_args", ()) or ["status"])
        with _workspace_env(ws):
            return int(graph_mod.main(graph_args))

    if cmd == "media":
        from tools.editing.shared import media_ops as ml

        mc = args.media_cmd
        if mc == "probe":
            return _emit(ml.probe_media(args.path, measure_lufs=args.lufs))
        if mc == "cut-silence":
            return _emit(ml.cut_silence(args.input, args.out, noise_db=args.noise_db, min_silence=args.min_silence, pad_s=args.pad, dry_run=args.dry_run))
        if mc == "mix-audio":
            return _emit(ml.mix_audio(args.voice, args.out, music_path=args.music, music_db=args.music_db, target_lufs=args.target_lufs, dry_run=args.dry_run))
        if mc == "transcribe":
            local_ctx = open_direct_context(resolve_workspace(args.workspace))
            return _emit(ml.transcribe_local_whisper(
                local_ctx,
                args.media,
                args.out,
                words_out=args.words_out,
                model=args.model,
                language=args.language,
                max_words=args.max_words,
                script_text=args.script,
                dry_run=args.dry_run,
            ))
        if mc == "caption":
            if args.audio is not None:
                local_ctx = open_direct_context(resolve_workspace(args.workspace))
                script_arg = args.script if args.script is not None else args.text
                return _emit(ml.transcribe_local_whisper(
                    local_ctx,
                    args.audio,
                    args.out,
                    words_out=args.words_out,
                    model=args.model,
                    language=args.language,
                    max_words=6 if args.max_words is None else args.max_words,
                    script_text=script_arg,
                    dry_run=args.dry_run,
                ))
            if not args.text:
                raise HttpSafetyError(
                    "missing_argument",
                    "text",
                    hint="Provide caption text/file with --duration, or pass --audio <media> to transcribe locally.",
                )
            if args.duration is None:
                raise HttpSafetyError(
                    "missing_argument",
                    "duration",
                    hint="Provide --duration <seconds> with text, or pass --audio <media> to transcribe locally.",
                )
            txt = args.text
            if "\n" not in args.text and len(args.text) < 1024:
                src = Path(args.text)
                try:
                    if src.is_file():
                        txt = src.read_text(encoding="utf-8")
                except OSError:
                    pass
            return _emit(ml.generate_caption_srt(
                txt,
                args.out,
                duration_s=args.duration,
                max_words_per_cue=7 if args.max_words is None else args.max_words,
                dry_run=args.dry_run,
            ))
        if mc == "burn-captions":
            return _emit(ml.burn_captions(
                args.video,
                args.srt,
                args.out,
                preset=args.preset,
                font_size=args.font_size,
                margin_v=args.margin_v,
                dry_run=args.dry_run,
            ))
        if mc == "contact-sheet":
            return _emit(ml.make_contact_sheet(args.video, args.out, cols=args.cols, rows=args.rows, tile_width=args.width, dry_run=args.dry_run))
        if mc == "render-short":
            return _emit(ml.render_short(args.video, args.out, audio_path=args.audio, srt_path=args.srt, width=args.width, height=args.height, dry_run=args.dry_run))

    if cmd == "motion":
        from tools.motion.runtime import render as mot

        if args.motion_cmd == "render":
            return _emit(mot.render_motion(
                args.scene_dir,
                args.out,
                composition=args.composition,
                fps=args.fps,
                quality=args.quality,
                fmt=args.fmt,
                package=args.package,
                contact_sheet_path=args.contact_sheet,
                dry_run=args.dry_run,
            ))
        if args.motion_cmd == "preview":
            return _emit(mot.preview_motion(
                args.scene_dir,
                port=args.port,
                background=not args.foreground,
                stop=args.stop,
                package=args.package,
                dry_run=args.dry_run,
            ))

    ctx = _open_ctx(args, resolve_workspace)

    if cmd == "gen":
        from tools.generation import generate as gen_mod

        if args.gen_cmd == "menu":
            argv = ["menu", "--job", args.job]
            if args.video_type:
                argv += ["--video-type", args.video_type]
            with _workspace_env(ctx.workspace):
                return int(gen_mod.main(argv))
        if args.gen_cmd == "keys":
            with _workspace_env(ctx.workspace):
                return int(gen_mod.main(["keys", "--job", args.job]))
        if args.gen_cmd == "quote":
            argv = ["quote", "--job", args.job, "--n", str(args.n)]
            if args.model:
                argv += ["--model", args.model]
            if args.seconds is not None:
                argv += ["--seconds", str(args.seconds)]
            if args.resolution:
                argv += ["--resolution", args.resolution]
            with _workspace_env(ctx.workspace):
                return int(gen_mod.main(argv))
        return _run_canonical_gen_action(ctx, args)

    if cmd == "voice":
        if args.voice_cmd == "sfx":
            if not args.yes:
                return _emit(_dry_run_preview(provider="elevenlabs", action="sfx", units="1 sound effect", details={"prompt": args.prompt, "output": str(args.out)}))
            raise HttpSafetyError("use_canonical_sfx", "voice.sfx", hint="Use `cs sfx search` / `tools.audio.catalog.fetch_sound_library` for CC0 SFX.")
        if not args.yes:
            return _emit(_dry_run_preview(provider="elevenlabs", action=args.voice_cmd, units="1 audio render", details={"output": str(args.out), "project_id": args.project}))
        if args.voice_cmd == "music":
            if args.vocals:
                _reject_flag("--vocals", "tools.audio.music.eleven_music generates instrumental-only tracks (force_instrumental=True).")
            from tools.audio.music import eleven_music

            out_path = Path(args.out).expanduser().resolve()
            argv = ["eleven_music.py", "--out-dir", str(out_path.parent), "--seconds", str(max(1.0, args.duration_ms / 1000.0)), "--prompt", args.prompt, "--name", out_path.stem]
            if args.model_id:
                argv += ["--model", args.model_id]
            if args.project:
                argv += ["--video", args.project]
            import sys as _sys

            prev_argv = _sys.argv
            try:
                _sys.argv = argv
                with _workspace_env(ctx.workspace), _scoped_env(ctx, ("ELEVENLABS_API_KEY", "ELEVENLABS_KEY")):
                    return int(eleven_music.main() or 0)
            finally:
                _sys.argv = prev_argv

        if args.voice_id is not None:
            _reject_flag("--voice-id", "tools.presenter.voice.presenter_voice selects the voice from voice-presets.yaml via --preset.")
        if args.model_id is not None:
            _reject_flag("--model-id", "tools.presenter.voice.presenter_voice selects the model from voice-presets.yaml via --preset.")
        from tools.presenter.voice import presenter_voice

        argv = ["presenter_voice.py", "--preset", args.preset, "--text", args.text, "--out", str(args.out)]
        if args.output_format:
            argv += ["--format", args.output_format]
        if args.project:
            argv += ["--video", args.project]
        import sys as _sys

        prev_argv = _sys.argv
        try:
            _sys.argv = argv
            with _workspace_env(ctx.workspace), _scoped_env(ctx, ("ELEVENLABS_API_KEY", "ELEVENLABS_KEY", "HEYGEN_API_KEY")):
                return int(presenter_voice.main() or 0)
        finally:
            _sys.argv = prev_argv

    if cmd == "study":
        if not args.yes:
            return _emit(_dry_run_preview(provider="gemini", action="study_video", units="1 video analysis", details={"media": args.media, "prompt": args.prompt, "model": args.model, "project_id": args.project}))
        from tools.editing.longform import analyze_reference_gemini

        out_dir = Path(args.out_dir or (ctx.workspace / "research")).expanduser().resolve()
        argv = ["analyze_reference_gemini.py", "--out", str(out_dir), "--prompt", args.prompt, "--model", args.model, args.media]
        if args.project:
            argv += ["--video", args.project]
        import sys as _sys

        prev_argv = _sys.argv
        try:
            _sys.argv = argv
            with _workspace_env(ctx.workspace), _scoped_env(ctx, ("GEMINI_API_KEY",)):
                return int(analyze_reference_gemini.main() or 0)
        finally:
            _sys.argv = prev_argv

    if cmd == "transcribe":
        if not args.yes:
            return _emit(_dry_run_preview(provider="openai", action="transcribe", units="1 audio transcription", details={"audio": str(args.audio), "model": args.model, "format": args.response_format, "language": args.language}))
        from tools.editing.shared import media_ops
        from tools.generation.adapters import openai_transcribe

        api_key = ctx.require_key("OPENAI_API_KEY", provider_hint="openai")
        probe = media_ops.probe_media(args.audio, measure_lufs=False)
        duration_s = probe.get("duration_s")
        if not isinstance(duration_s, (int, float)) or duration_s <= 0:
            raise HttpSafetyError(
                "missing_audio_duration",
                str(args.audio),
                hint="Could not determine audio duration to price OpenAI Whisper spend before sending.",
            )
        est_usd = _estimate_direct_usd(ctx.workspace, "openai-whisper-1", seconds=float(duration_s))
        ticket = _authorize_spend(
            ctx.workspace,
            provider="analysis",
            estimate=est_usd,
            caller="cs.transcribe.openai",
            decision_type="transcription",
            video=args.project,
        )
        res = openai_transcribe.run(
            args.audio,
            model=args.model,
            language=args.language,
            response_format=args.response_format,
            output_path=args.out,
            api_key=api_key,
        )
        ticket.record(est_usd, provider="openai", model=args.model, duration_s=round(float(duration_s), 3))
        return _emit({**res, "estimated_usd": est_usd, "duration_s": round(float(duration_s), 3)})

    if cmd == "sfx":
        from tools.audio.catalog import fetch_sound_library

        if args.sfx_cmd == "search":
            ctx.require_key("FREESOUND_API_KEY", provider_hint="freesound")
            with _scoped_env(ctx, ("FREESOUND_API_KEY",)):
                items = fetch_sound_library.freesound(args.query, args.limit)
            return _emit({"ok": True, "provider": "freesound", "query": args.query, "count": len(items), "results": items})
        argv = ["fetch_sound_library.py", "freesound", args.pair, "--limit", str(args.limit)]
        if args.dry_run:
            argv.append("--dry-run")
        import sys as _sys

        prev_argv = _sys.argv
        try:
            _sys.argv = argv
            with _workspace_env(ctx.workspace), _scoped_env(ctx, ("FREESOUND_API_KEY",)):
                return int(fetch_sound_library.main() or 0)
        finally:
            _sys.argv = prev_argv

    if cmd == "presenter":
        if not args.yes:
            dim = {"width": args.width, "height": args.height} if (args.width is not None or args.height is not None) else None
            return _emit(_dry_run_preview(provider="heygen", action="render_avatar", units="1 avatar render", details={"output": str(args.out), "voice_type": "audio" if (args.audio_url or args.audio_asset_id) else "text", "dimension": dim, "avatar_id": args.avatar_id, "voice_id": args.voice_id, "audio_url": args.audio_url, "audio_asset_id": args.audio_asset_id, "project_id": args.project}))
        from tools.presenter.avatar import render_avatar_lines

        heygen_key = ctx.get_key("HEYGEN_API_KEY")
        if heygen_key:
            avatar_id = (args.avatar_id or ctx.get_key("HEYGEN_AVATAR_ID") or "").strip()
            if not avatar_id:
                raise HttpSafetyError(
                    "missing_credential",
                    "HEYGEN_AVATAR_ID",
                    hint="Pass --avatar-id or set HEYGEN_AVATAR_ID in your credential backend.",
                )
            est_credits = float(render_avatar_lines.MIN_CREDITS_PER_CLIP)
            if args.script and not args.audio_url and not args.audio_asset_id:
                cand = Path(args.script)
                if cand.is_file() and cand.suffix.lower() in render_avatar_lines._AUDIO_SUFFIXES:
                    dur = render_avatar_lines.duration(cand)
                    if isinstance(dur, (int, float)) and dur > 0:
                        est_credits = max(float(render_avatar_lines.MIN_CREDITS_PER_CLIP), round(float(dur) * render_avatar_lines.CREDITS_PER_SECOND, 2))
            ticket = _authorize_spend(
                ctx.workspace,
                provider="twin",
                estimate=est_credits,
                caller="cs.presenter.render.rest",
                decision_type="twin_render",
                video=args.project,
            )
            with _scoped_env(ctx, ("HEYGEN_API_KEY", "HEYGEN_VOICE_ID")):
                res = render_avatar_lines.heygen_rest_render(
                    args.script or "",
                    avatar_id,
                    args.out,
                    api_key=heygen_key,
                    voice_id=args.voice_id or ctx.get_key("HEYGEN_VOICE_ID"),
                    audio_url=args.audio_url,
                    audio_asset_id=args.audio_asset_id,
                    width=args.width,
                    height=args.height,
                    **_poll_kwargs(args),
                )
            ticket.record(est_credits, provider="heygen", avatar_id=avatar_id)
            return _emit(res)

        unsupported_cli_flags = [
            name
            for name, val in (
                ("--avatar-id", args.avatar_id),
                ("--voice-id", args.voice_id),
                ("--audio-url", args.audio_url),
                ("--audio-asset-id", args.audio_asset_id),
                ("--width", args.width),
                ("--height", args.height),
                ("--poll-interval", args.poll_interval),
                ("--max-polls", args.max_polls),
            )
            if val is not None
        ]
        if unsupported_cli_flags:
            raise HttpSafetyError(
                "unsupported_flag",
                ",".join(unsupported_cli_flags),
                hint="These flags require HeyGen REST mode (set HEYGEN_API_KEY) and are not accepted by local CLI `render_avatar_lines.py`.",
            )
        if not args.script or not Path(args.script).is_file():
            raise HttpSafetyError(
                "invalid_argument",
                "script",
                hint="Local CLI mode requires an existing --lines text file path (or set HEYGEN_API_KEY for direct REST renders).",
            )

        out_dir = Path(args.out).expanduser().resolve().parent
        argv = ["render_avatar_lines.py", "--out-dir", str(out_dir), "--lines", str(Path(args.script))]
        if args.project:
            argv += ["--video", args.project]
        import sys as _sys

        prev_argv = _sys.argv
        try:
            _sys.argv = argv
            with _workspace_env(ctx.workspace), _scoped_env(ctx, ("ELEVENLABS_API_KEY", "ELEVENLABS_KEY")):
                return int(render_avatar_lines.main() or 0)
        finally:
            _sys.argv = prev_argv

    if cmd == "publish":
        pc = args.publish_cmd
        if pc == "check":
            from tools.posting.shared import context as posting_ctx

            cap = args.caption_file.read_text(encoding="utf-8") if args.caption_file else args.caption
            return _emit(posting_ctx.publish_check(ctx, platform=args.platform, caption=cap, media_path=args.media, media_url=args.media_url))
        if pc == "youtube":
            from tools.posting.platforms.youtube.publish import publish_youtube

            tags = tuple(t.strip() for t in args.tags.split(",") if t.strip())
            return _emit(publish_youtube(
                ctx,
                args.video,
                title=args.title,
                description=args.description,
                tags=tags,
                privacy=args.privacy,
                thumbnail_path=args.thumbnail,
                category_id=args.category_id,
                made_for_kids=args.made_for_kids,
                synthetic_media=args.synthetic_media,
                is_short=args.is_short,
                project_id=args.project,
                approval_id=args.approval_id,
                piece=args.piece,
                confirm_publish=args.confirm_publish,
            ))
        if pc == "instagram":
            from tools.posting.platforms.instagram.publish import publish_instagram

            parsed_urls: list[str] = []
            for entry in args.media_urls:
                for item in str(entry).split(","):
                    cleaned = item.strip()
                    if cleaned:
                        parsed_urls.append(cleaned)
            return _emit(publish_instagram(
                ctx,
                media_url=args.media_url,
                media_urls=tuple(parsed_urls),
                media_path=args.media,
                caption=args.caption,
                media_type=args.media_type,
                cover_url=args.cover_url,
                share_to_feed=not args.no_share_to_feed,
                project_id=args.project,
                approval_id=args.approval_id,
                piece=args.piece,
                confirm_publish=args.confirm_publish,
                **_poll_kwargs(args),
            ))
        if pc == "linkedin":
            from tools.posting.platforms.linkedin.publish import publish_linkedin

            return _emit(publish_linkedin(
                ctx,
                args.text,
                media_path=args.media,
                media_kind=args.media_kind,
                first_comment=args.first_comment,
                author_urn=args.author_urn,
                project_id=args.project,
                approval_id=args.approval_id,
                piece=args.piece,
                confirm_publish=args.confirm_publish,
                **_poll_kwargs(args),
            ))
        if pc == "x":
            from tools.posting.platforms.x.publish import publish_x

            return _emit(publish_x(
                ctx,
                args.text,
                media_paths=tuple(args.media),
                thread_texts=tuple(args.thread),
                project_id=args.project,
                approval_id=args.approval_id,
                piece=args.piece,
                confirm_publish=args.confirm_publish,
                **_poll_kwargs(args),
            ))
        if pc == "tiktok":
            from tools.posting.platforms.tiktok.publish import publish_tiktok

            return _emit(publish_tiktok(
                ctx,
                args.video,
                project_id=args.project,
                approval_id=args.approval_id,
                piece=args.piece,
                confirm_publish=args.confirm_publish,
                **_poll_kwargs(args),
            ))

    if cmd == "analytics":
        from tools.analytics import pull_post_metrics as sa

        ac = args.analytics_cmd
        if ac == "pull":
            plats = tuple(args.platform) if args.platform else None
            return _emit(sa.analytics_pull(ctx, project_id=args.project, platforms=plats))
        if ac == "youtube":
            from tools.posting.platforms.youtube.analytics_client import analytics_youtube

            return _emit(analytics_youtube(ctx, args.remote_id))
        fn = getattr(sa, f"analytics_{ac}")
        return _emit(fn(ctx, args.remote_id))

    if cmd == "studio":
        from tools.planning.calendar import studio_api

        if args.studio_cmd == "status":
            return _emit(studio_api.studio_status(ctx))
        if args.studio_cmd == "push":
            return _emit(studio_api.studio_push(ctx, project_id=args.project, dry_run=args.dry_run))
        if args.studio_cmd == "pull":
            return _emit(studio_api.studio_pull(ctx))

    if cmd == "dm":
        from tools.posting.platforms.instagram import comment_dm

        if args.dm_cmd == "status":
            return _emit(comment_dm.dm_status(ctx))
        if args.dm_cmd == "offers":
            return _emit(comment_dm.dm_offers(ctx, offer_id=args.offer_id, status=args.status))
        if args.dm_cmd == "plan":
            return _emit(comment_dm.dm_plan(ctx, post_id=args.post_id, keyword=args.keyword, dm_text=args.dm_text, reply_text=args.reply_text))
        if args.dm_cmd == "apply":
            return _emit(comment_dm.dm_apply(ctx, post_id=args.post_id, keyword=args.keyword, dm_text=args.dm_text, reply_text=args.reply_text, confirm=args.confirm))

    raise HttpSafetyError("unknown_command", cmd)
