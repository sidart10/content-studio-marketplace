#!/usr/bin/env bash
# reindex.sh — regenerate machine-generated OKF index.md files.
#
# Part of OKF Pass 7 (decision #15 amendment, 2026-06-28). The index is a derived
# view of each folder's contents — never hand-edited. The Claude Stop hook regenerates it automatically.
# Run this script manually when the hook is unavailable.
# python3 -m tools.workspace.workspace_status reports stale, missing and orphaned indexes.
#
# Usage:
#   reindex.sh                     rebuild the whole workspace: each bucket root (shallow) and every
#                                  child of 1-Projects, 2-Areas, 4-Resources and 5-Archive (recursive);
#                                  deletes generated indexes that no longer belong (orphans)
#   reindex.sh <dir>               rebuild one bundle: <dir> and everything below it
#   reindex.sh <dir> --each-child  rebuild each immediate subdir of <dir> as its own bundle
#   reindex.sh --check             read-only JSON report for the whole workspace
set -euo pipefail

SCRIPT_PATH="$0"
while [ -L "$SCRIPT_PATH" ]; do
  SCRIPT_DIR="$(cd -P "$(dirname "$SCRIPT_PATH")" && pwd)" || exit 1
  LINK_TARGET="$(readlink "$SCRIPT_PATH")" || exit 1
  case "$LINK_TARGET" in
    /*) SCRIPT_PATH="$LINK_TARGET" ;;
    *) SCRIPT_PATH="$SCRIPT_DIR/$LINK_TARGET" ;;
  esac
done
ROOT="${CLAUDE_PROJECT_DIR:-$(cd -P "$(dirname "$SCRIPT_PATH")/../.." && pwd)}"
GEN="$ROOT/tools/workspace/okf-index.mjs"

if [[ $# -eq 0 ]]; then
  exec node "$GEN" --workspace "$ROOT/workspace"
fi
if [[ "$1" == "--check" ]]; then
  exec node "$GEN" --check --workspace "$ROOT/workspace"
fi

DIR="$1"
MODE="${2:-}"
if [[ ! -d "$DIR" ]]; then
  echo "reindex: not a directory: $DIR" >&2
  exit 1
fi

if [[ "$MODE" == "--each-child" ]]; then
  shopt -s nullglob
  children=()
  for child in "$DIR"/*/; do children+=("${child%/}"); done
  [[ ${#children[@]} -gt 0 ]] && node "$GEN" "${children[@]}"
else
  node "$GEN" "$DIR"
fi
