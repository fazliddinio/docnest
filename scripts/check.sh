#!/bin/sh
# Every check for this project, on your own machine. After `make setup` it also runs before each push.
# Needs no Docker, network or API key.
set -eu
cd "$(dirname "$0")/.."

tmp=$(mktemp -d /tmp/docnest-check.XXXXXX)
trap 'pg_ctl -D "$tmp/data" stop -m immediate >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT

backend() {
    cd backend
    uv run --locked ruff check --quiet .
    uv run --locked ruff format --check --quiet .
    uv run --locked mypy app
    uv run --locked python -m evals --offline
}

backend_tests() {
    cd backend
    uv run --locked pytest -q
}

frontend() {
    cd frontend
    npm run --silent lint
    npm run --silent type-check
    npm test --silent
}

# Two tests need Postgres. If it is installed, use a throwaway server that is reachable only through
# a private folder. Without it, those two are skipped.
if [ -z "${TEST_POSTGRES_URL:-}" ] && command -v initdb >/dev/null && command -v pg_ctl >/dev/null; then
    initdb -D "$tmp/data" -A trust -U postgres >/dev/null
    pg_ctl -D "$tmp/data" -l "$tmp/log" -w -o "-k $tmp -c listen_addresses= -c fsync=off" start >/dev/null
    export TEST_POSTGRES_URL="postgresql+asyncpg://postgres@/postgres?host=$tmp"
fi

(set -e; backend) >"$tmp/backend.log" 2>&1 &
backend_pid=$!
(set -e; backend_tests) >"$tmp/tests.log" 2>&1 &
tests_pid=$!
(set -e; frontend) >"$tmp/frontend.log" 2>&1 &
frontend_pid=$!

failed=0
wait "$backend_pid" || { failed=1; echo "Backend lint, types or evaluation failed:"; cat "$tmp/backend.log"; }
wait "$tests_pid" || { failed=1; echo "Backend tests failed:"; cat "$tmp/tests.log"; }
wait "$frontend_pid" || { failed=1; echo "Frontend failed:"; cat "$tmp/frontend.log"; }
[ "$failed" -eq 0 ] || exit 1

tail -n 1 "$tmp/tests.log"
grep "^Tests:" "$tmp/frontend.log" || true
echo "All checks passed."
