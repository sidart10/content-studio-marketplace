#!/bin/zsh
# Compatibility entry point for the scheduled calendar refresh.
exec "${0:A:h}/../../../../tools/planning/daily_refresh.sh" "$@"
