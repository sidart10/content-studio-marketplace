#!/usr/bin/env bash
SCRIPT_PATH="$0"
while [ -L "$SCRIPT_PATH" ]; do
  SCRIPT_DIR="$(cd -P "$(dirname "$SCRIPT_PATH")" && pwd)" || exit 1
  LINK_TARGET="$(readlink "$SCRIPT_PATH")" || exit 1
  case "$LINK_TARGET" in
    /*) SCRIPT_PATH="$LINK_TARGET" ;;
    *) SCRIPT_PATH="$SCRIPT_DIR/$LINK_TARGET" ;;
  esac
done
ROOT="$(cd -P "$(dirname "$SCRIPT_PATH")/../../.." && pwd)" || exit 1
exec "$ROOT/tools/workspace/reindex.sh" "$@"
