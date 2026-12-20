"""One vocabulary for content types, shared by the planner, the calendar, the idea bank, the stand-alone writer and
measurement. The 13 names are plan-content-month's (month_plan.py OWNERS); every older or skill-local spelling found in
the banks maps to one of them here, so no script keeps its own table. Old rows are read through `normalize`, never
rewritten."""
from __future__ import annotations

TYPES = ["long-form", "short", "cutdown-short", "trial-reel",
         "x-post", "x-long-post", "x-thread", "x-article", "linkedin-post",
         "carousel", "quote-card", "ig-story", "yt-community-post"]
WRITTEN = ["x-post", "x-long-post", "x-thread", "x-article", "linkedin-post", "carousel", "quote-card"]   # write-social-posts

# older or skill-local names -> type ("post" and friends depend on the platform, below)
LEGACY = {"long": "long-form", "longform": "long-form", "youtube-longform": "long-form", "tutorial": "long-form",
          "reel": "short", "youtube-short": "short", "clip": "cutdown-short", "clips": "cutdown-short",
          "thread": "x-thread", "threads": "x-thread", "threads-and-posts": "x-thread",
          "long-post": "x-long-post", "article": "x-article",
          "image": "quote-card", "card": "quote-card", "cards": "quote-card",
          "story": "ig-story", "stories": "ig-story",
          "community-post": "yt-community-post", "community-posts": "yt-community-post", "yt-post": "yt-community-post"}
POSTLIKE = {"", "none", "post", "posts", "text-post", "photo-post-captions"}
POST_BY_PLATFORM = {"x": "x-post", "linkedin": "linkedin-post", "youtube": "yt-community-post"}

FAMILY = {"long-form": "long-form", "short": "short", "cutdown-short": "short", "trial-reel": "short",
          "x-post": "text", "x-long-post": "text", "x-thread": "text", "x-article": "text", "linkedin-post": "text",
          "carousel": "carousel", "quote-card": "card", "ig-story": "story", "yt-community-post": "community"}


def normalize(fmt, platform: str | None = None, item_id: str | None = None) -> str | None:
    """The type name for a stored format, or None when it can't be told (a bare "post" on Instagram with no hint)."""
    f = str(fmt or "").strip().lower()
    if f in FAMILY:
        return f
    if f.startswith("carousel"):
        return "carousel"
    if f.startswith("card") or f.startswith("quote"):
        return "quote-card"
    if f in LEGACY:
        return LEGACY[f]
    if f in POSTLIKE:
        if platform == "instagram" and "carousel" in str(item_id or ""):
            return "carousel"
        return POST_BY_PLATFORM.get(str(platform or ""))
    return None


def family(fmt, platform: str | None = None) -> str | None:
    """The slot-matching family (a planned x-post slot can be filled by the video's X long post). None = unknown, fits any."""
    t = normalize(fmt, platform)
    return FAMILY.get(t) if t else None


def self_test() -> bool:
    cases = {("x-post", None): "x-post", ("post", "x"): "x-post", ("post", "linkedin"): "linkedin-post", ("thread", "x"): "x-thread",
             ("clip", "tiktok"): "cutdown-short", ("reel", "instagram"): "short", ("cards-5", "linkedin"): "quote-card",
             ("carousel-sketch", "instagram"): "carousel", ("community-posts", "youtube"): "yt-community-post", ("post", "instagram"): None}
    ok = all(normalize(f, p) == want for (f, p), want in cases.items())
    return ok and family("x-long-post") == family("post", "x") == "text" and family("trial-reel") == "short" and set(TYPES) == set(FAMILY)


if __name__ == "__main__":
    import sys
    print("content_types self-test:", "passed" if self_test() else "FAILED")
    sys.exit(0 if self_test() else 1)
