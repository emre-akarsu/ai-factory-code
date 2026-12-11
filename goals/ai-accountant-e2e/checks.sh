#!/usr/bin/env bash
# Exits 0 only when this goal meets the exit gate of its stage.
# Usage: ./checks.sh          (stage T0)
#        STAGE=T1 ./checks.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
python3 "$here/../../scripts/check_stage.py" --goal-dir "$here" --stage "${STAGE:-T0}"
