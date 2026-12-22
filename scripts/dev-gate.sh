#!/bin/sh
# The MCP launcher and CLI may use different interpreters. Prefer the
# control checkout's development tools even in a detached validation tree.
set -eu
common=$(git rev-parse --path-format=absolute --git-common-dir)
bin="$(dirname "$common")/.venv/bin"
if [ -d "$bin" ]; then
  export PATH="$bin:$PATH"
fi
exec "$@"
