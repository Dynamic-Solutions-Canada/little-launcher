#!/usr/bin/env bash
# Runs the Linux Python tests in the container the AppImage is built in, so with the Python, Qt and libraries that
# ship. Needs Docker, and nothing else installed. Arguments go to unittest instead of running every test:
#   linux/tests/run.sh
#   linux/tests/run.sh test_native.SomeTests
set -euo pipefail
cd "$(dirname "$0")/../.."

# The same name as in packaging/build.py, so that both share one image.
image=little-launcher-appimage-builder:local
docker build --quiet --tag "$image" linux/packaging >/dev/null

if [ $# -eq 0 ]; then
    set -- discover -s linux/tests
fi

# Tests skip themselves where Qt is missing, which would pass unseen here, so a skipped test fails the run.
docker run --rm --network none --memory 3g --memory-swap 3g --user "$(id -u):$(id -g)" -v "$PWD:/source:ro" -w /source \
    -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e QT_QPA_PLATFORM=offscreen \
    -e PYTHONPATH=/opt/little-launcher-site:/source/linux:/source/linux/tests \
    "$image" bash -euo pipefail -c '
        python3 -m unittest "$@" 2>&1 | tee /tmp/results
        if grep -Eq "^OK \(.*skipped=" /tmp/results; then
            echo "run.sh: tests were skipped, so this proves too little. Run one with -v to see why." >&2
            exit 1
        fi' run "$@"
