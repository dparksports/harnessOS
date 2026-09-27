#!/usr/bin/env bash
# The single entry point for every acceptance run (SPEC.md Tooling section).
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -m unittest discover -s test -v
