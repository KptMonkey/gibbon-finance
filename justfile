set shell := ["bash", "-euo", "pipefail", "-c"]

default:
    @just --list

setup:
    uv sync
    pnpm --dir web install

types:
    mkdir -p build web/src/lib/generated
    uv run python -m gibbon_finance.api.schema build/api-schema.json
    pnpm --dir web exec json2ts -i ../build/api-schema.json -o src/lib/generated/api-types.ts --unreachableDefinitions

types-check:
    mkdir -p build
    uv run python -m gibbon_finance.api.schema build/api-schema.json
    pnpm --dir web exec json2ts -i ../build/api-schema.json -o ../build/api-types.check.ts --unreachableDefinitions
    diff -u web/src/lib/generated/api-types.ts build/api-types.check.ts

# -m on the command line beats PYTEST_ADDOPTS: this recipe never runs the real_data tests.
test:
    uv run pytest -m 'not real_data'

# Opens the private PDFs under data/. Run by the user, not the agent.
test-real:
    uv run pytest -m real_data tests/test_ing_real_pdfs.py

# Installs the market extra: the Import button fetches prices (not with GIBBON_FINANCE_DEMO=1).
# --no-access-log: the plan request carries the amount in its query string. Errors still log.
# Run the app on data_dir. The default is the real data/ folder, for the user only.
dev data_dir="data":
    #!/usr/bin/env bash
    trap 'kill 0' EXIT
    GIBBON_FINANCE_DATA_DIR={{data_dir}} uv run --extra market uvicorn gibbon_finance.api.app:app --host 127.0.0.1 --port 8000 --no-access-log --reload --reload-dir src &
    pnpm --dir web dev --port 5173 --strictPort &
    wait

check: lint test types-check docs-check privacy-check
    pnpm --dir web check

lint:
    uv run ruff check .
    uv run ruff format --check .

fixture PDF NAME:
    uv run python tools/make_fixture.py {{PDF}} tests/fixtures/ing/{{NAME}}.txt

# How many distinct layouts are in a folder of PDFs, and which fixture is missing.
survey DIR:
    uv run python tools/survey_formats.py {{DIR}}

# The app on the synthetic demo data. The only mode an agent may look at. Never fetches prices.
dev-demo:
    GIBBON_FINANCE_DEMO=1 just dev tests/fixtures/demo

# Regenerate the synthetic demo data set.
demo-data:
    uv run python tools/make_demo_data.py tests/fixtures/demo

import:
    uv run python -m gibbon_finance.importer data/raw data/events.csv

import-verbose:
    uv run python -m gibbon_finance.importer data/raw data/events.csv --verbose

reconcile:
    uv run python -m gibbon_finance.reconcile data/events.csv data/adjustments.csv data/raw/ing/auszug

reconcile-verbose:
    uv run python -m gibbon_finance.reconcile data/events.csv data/adjustments.csv data/raw/ing/auszug --verbose

# Add a blank row to data/securities.csv for every open ISIN that lacks one. Counts only.
securities-template:
    uv run python -m gibbon_finance.market.securities data/securities.csv data/events.csv data/adjustments.csv

# Uses the network: sends tickers and dates to Yahoo. Run by the user, here or with the Import button.
fetch-market:
    uv run --extra market python -m gibbon_finance.market.fetch data/securities.csv data/events.csv data/adjustments.csv data/benchmarks.csv data/market

fetch-market-verbose:
    uv run --extra market python -m gibbon_finance.market.fetch data/securities.csv data/events.csv data/adjustments.csv data/benchmarks.csv data/market --verbose

docs-check:
    #!/usr/bin/env bash
    set -u
    fail=0
    dirs=$(find src/gibbon_finance -mindepth 2 -name __init__.py -exec dirname {} \;)
    [ -d web ] && dirs="$dirs web"
    [ -d tests ] && dirs="$dirs tests"
    for d in $dirs; do
        f="$d/ARCHITECTURE.md"
        if [ ! -f "$f" ]; then
            echo "missing $f"
            fail=1
            continue
        fi
        for h in "## Purpose" "## Interface" "## How it works" "## Decisions and reasons" \
                 "## Invariants and gotchas" "## How to extend" "## Known gaps"; do
            grep -qxF "$h" "$f" || { echo "$f: missing heading '$h'"; fail=1; }
        done
        grep -qF "$f" OVERVIEW.md || { echo "OVERVIEW.md: no link to $f"; fail=1; }
    done
    exit $fail

privacy-check:
    #!/usr/bin/env bash
    set -u
    fail=0
    code_dirs="src"
    [ -d web/src ] && code_dirs="$code_dirs web/src"
    # Allowed: the one line in api/app.py that declares the write guard's dev-server origins.
    if grep -rnE "https?://" $code_dirs --include='*.py' --include='*.ts' --include='*.js' --include='*.svelte' --include='*.css' --include='*.html' \
        | grep -vE '^src/gibbon_finance/api/app\.py:[0-9]+:ALLOWED_ORIGINS = frozenset\(\{"http://localhost:5173", "http://127\.0\.0\.1:5173"\}\)$'; then
        echo "absolute URL found in app code"
        fail=1
    fi
    if grep -rnE "^[[:space:]]*(import|from)[[:space:]]+(requests|httpx|urllib|aiohttp|socket|http\.client)([^A-Za-z0-9_]|$)" src; then
        echo "network import found in src"
        fail=1
    fi
    if grep -rn "yfinance" src --include='*.py' | grep -v '^src/gibbon_finance/market/yahoo.py:'; then
        echo "yfinance used outside market/yahoo.py"
        fail=1
    fi
    if grep -rnE "gibbon_finance\.market\.(yahoo|fetch)|from gibbon_finance\.market import .*(yahoo|fetch)" src/gibbon_finance/api; then
        echo "api imports the fetch code"
        fail=1
    fi
    # Outside market/, refresh.py may name the fetch module in one string, to start it as a process.
    if grep -rnE "gibbon_finance\.market\.fetch|yahoo" src --include='*.py' | grep -v '^src/gibbon_finance/market/' \
        | sed -E 's/^(src\/gibbon_finance\/refresh\.py:.*)"gibbon_finance\.market\.fetch"/\1/' \
        | grep -E "gibbon_finance\.market\.fetch|yahoo"; then
        echo "fetch code named outside market/"
        fail=1
    fi
    if grep -rnE "^[[:space:]]*from[[:space:]]+(gibbon_finance\.market|\.+market|\.+)[[:space:]]+import[[:space:]]*(\($|(.*[^A-Za-z0-9_])?(fetch|yahoo)([^A-Za-z0-9_]|$))|^[[:space:]]*(from|import)[[:space:]]+\.+market\.(fetch|yahoo)" src --include='*.py' \
        | grep -v '^src/gibbon_finance/market/'; then
        echo "fetch code imported outside market/"
        fail=1
    fi
    if ! git check-ignore -q data/raw/x.pdf; then
        echo "data/ is not git-ignored"
        fail=1
    fi
    exit $fail
