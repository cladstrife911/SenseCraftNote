#!/usr/bin/env bash
# Run the test suite inside the app's Docker image (no local Python setup needed).
# Tests use temporary databases: the running container and its data are not touched.
set -euo pipefail
cd "$(dirname "$0")/.."

docker build -q -t sensecraftnote-test . >/dev/null
docker run --rm -v "$PWD/tests:/tests:ro" -w /tmp sensecraftnote-test sh -c \
  "pip install -q --disable-pip-version-check --root-user-action=ignore pytest==8.3.3 && \
   python -m pytest -p no:cacheprovider /tests $*"
