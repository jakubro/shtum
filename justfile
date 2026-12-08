# shtum development tasks

set allow-duplicate-variables
set allow-duplicate-recipes

NAME := "shtum"
MEASURE_MINUTES := "90"
MEASURE_MEMORY_MB := "16384"
MEASURE_PROCESS_MB := "32768"

import 'harness/python.just'
import 'harness/node.just'

[private]
install-extra:
    {{ UV_RUN }} python scripts/fetch_dataset.py 2>&1 | tee -a /tmp/shtum--install.log
    {{ UV_RUN }} python -m shtum.extras.ner 2>&1 | tee -a /tmp/shtum--install.log

# Fetch the public evaluation datasets into the cache outside the repository
fetch-data:
    {{ UV_RUN }} python scripts/fetch_dataset.py 2>&1 | tee /tmp/shtum--fetch.log

# Rewrite tests/eval/baseline.json from the saved measurement; with none saved, that is a full measurement
baseline:
    {{ UV_ENV }} nice -n 19 {{ RUN_CAPPED }} {{ MEASURE_MINUTES }} {{ MEASURE_MEMORY_MB }} {{ MEASURE_PROCESS_MB }} -- uv --directory {{ PROJECT_DIR }} run {{ UV_FLAGS }} python scripts/accuracy.py baseline 2>&1 | tee /tmp/shtum--baseline.log

# Fit the verdict calibration on the evaluation's training splits
calibrate:
    {{ UV_RUN }} python scripts/calibrate.py 2>&1 | tee /tmp/shtum--calibrate.log

# Rewrite docs/ACCURACY.md from the saved measurement of the hold-out sets
accuracy:
    {{ UV_ENV }} nice -n 19 {{ RUN_CAPPED }} {{ MEASURE_MINUTES }} {{ MEASURE_MEMORY_MB }} {{ MEASURE_PROCESS_MB }} -- uv --directory {{ PROJECT_DIR }} run {{ UV_FLAGS }} python scripts/accuracy.py 2>&1 | tee /tmp/shtum--accuracy.log

# Fail unless the saved measurement, dated as docs/ACCURACY.md is, writes it as it stands
accuracy-check:
    {{ UV_ENV }} nice -n 19 {{ RUN_CAPPED }} {{ MEASURE_MINUTES }} {{ MEASURE_MEMORY_MB }} {{ MEASURE_PROCESS_MB }} -- uv --directory {{ PROJECT_DIR }} run {{ UV_FLAGS }} python scripts/accuracy.py check 2>&1 | tee /tmp/shtum--accuracy-check.log

# Install the pinned tools into the dev environment and write docs/ACCURACY.md's head-to-head and PIIMB sections
compare:
    {{ UV_ENV }} uv run --no-sync python scripts/compare.py install 2>&1 | tee /tmp/shtum--compare.log
    {{ UV_ENV }} uv run --no-sync python scripts/compare.py run 2>&1 | tee -a /tmp/shtum--compare.log

# Time shtum scan on a pinned public repository beside gitleaks and Betterleaks and write docs/SPEED.md
speed:
    {{ UV_ENV }} uv run --no-sync python scripts/speed.py run 2>&1 | tee /tmp/shtum--speed.log

# Rewrite the generated regions of the numbers, entities and accuracy-reading pages from the shipped files
pages:
    {{ UV_RUN }} python scripts/pages.py write 2>&1 | tee /tmp/shtum--pages.log

# Fail unless the generated regions of the numbers, entities and accuracy-reading pages match the shipped files
pages-check:
    {{ UV_RUN }} python scripts/pages.py check 2>&1 | tee /tmp/shtum--pages-check.log

[private]
lint-extra: pages-check

# Build the documentation site over docs/; not part of check
[group('site')]
[working-directory('site')]
site:
    npm ci 2>&1 | {{ WARNINGS }} | tee /tmp/shtum--site.log
    npm run build 2>&1 | {{ WARNINGS }} | tee -a /tmp/shtum--site.log

# Serve docs/ with live reload; `just preview 0.0.0.0` reaches it from outside the host
[group('site')]
[working-directory('site')]
preview HOST="127.0.0.1" PORT="4321":
    npm ci
    npm run dev -- --host {{ HOST }} --port {{ PORT }}
