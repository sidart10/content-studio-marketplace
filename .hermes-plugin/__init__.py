"""Expose the flagship Content Studio plugin skills through Hermes' native catalogue."""

import os
import re
from functools import lru_cache
from pathlib import Path

# The exporter moves adapters/hermes/ to .hermes-plugin/ at the repository root.
_HERE = Path(__file__).resolve().parent
_PLUGINS = (_HERE.parent.parent if _HERE.name == "hermes" else _HERE.parent) / "plugins"
_FLAGSHIP = _PLUGINS / "content-studio"
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---(?:\n|$)", re.DOTALL)


def _skill_dir():
    directory = _FLAGSHIP / "skills"
    return directory if directory.is_dir() else None


def _description(source):
    header = _FRONTMATTER.match(source)
    if not header:
        return ""
    field = re.search(r"^description:([^\n]*(?:\n[ \t]+[^\n]*)*)", header[1], re.MULTILINE)
    if not field:
        return ""
    value = re.sub(r"^[>|][+-]?\s*", "", field[1].strip())
    return re.sub(r"\n\s*", " ", value).strip().strip("\"'")


@lru_cache(maxsize=1)
def _bootstrap():
    skill = _FLAGSHIP / "skills" / "using-content-studio"
    try:
        source = (skill / "SKILL.md").read_text(encoding="utf-8")
        mapping = (skill / "references" / "hermes-tools.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    body = _FRONTMATTER.sub("", source).strip()
    return (
        '<content-studio-bootstrap host="hermes">\n'
        "Follow the loaded using-content-studio skill now. Do not reload it.\n\n"
        f"{body}\n\n{mapping.strip()}\n</content-studio-bootstrap>"
    )


def pre_llm_call(
    session_id=None, user_message=None, conversation_history=None,
    is_first_turn=None, model=None, platform=None, **kwargs
):
    if is_first_turn is not True or platform == "subagent" or _skill_dir() is None:
        return None
    for directory in (os.getcwd(), os.getenv("CONTENT_STUDIO_WORKSPACE")):
        if directory and (Path(directory) / "creator.json").is_file():
            context = _bootstrap()
            return {"context": context} if context else None
    return None


def register(ctx):
    directory = _skill_dir()
    if directory is None:
        return
    for skill_md in sorted(directory.glob("*/SKILL.md")):
        if skill_md.parent.name.startswith(".") or not skill_md.is_file():
            continue
        try:
            description = _description(skill_md.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            continue
        ctx.register_skill(skill_md.parent.name, skill_md, description=description)
    ctx.register_hook("pre_llm_call", pre_llm_call)
