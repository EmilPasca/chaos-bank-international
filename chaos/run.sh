#!/usr/bin/env bash
# Runs the bank with a scripted AI model behind a fault proxy, and breaks it on request.
# Works with the Bash 3.2 that ships with macOS.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
RUN="$HERE/.run"
VENV="$ROOT/.venv"
APP_PORT="${CHAOS_APP_PORT:-8501}"
PROXY_PORT="${CHAOS_PROXY_PORT:-9000}"
MODEL_PORT="${CHAOS_MODEL_PORT:-9100}"
PROXY="http://127.0.0.1:$PROXY_PORT"

die() { echo "Error: $*" >&2; exit 1; }

usage() {
  cat <<EOF
Usage: chaos/run.sh <command>

  setup                 create .venv and install the requirements
  start                 start the model, the proxy and the bank
  stop                  stop them
  status                show what is running and the current fault
  reset                 stop, then delete this demo's bank data

  break down            the model refuses every request
  break mid-payment     the model orders a payment, then dies
  break slow [seconds]  every reply takes longer (default 3)
  heal                  back to normal

  test [1|2|3]          run one experiment, or all, and show failures in red
EOF
}

need_venv() { [ -x "$VENV/bin/python" ] || die "run 'chaos/run.sh setup' first"; }

setup() {
  local python="" candidate
  for candidate in python3.12 python3.11 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then python="$candidate"; break; fi
  done
  [ -n "$python" ] || die "Python 3.12 is needed (macOS: brew install python@3.12)"
  [ -x "$VENV/bin/python" ] || "$python" -m venv "$VENV"
  "$VENV/bin/python" -m pip install -q -r "$ROOT/requirements-dev.txt"
  echo "Ready. Next: chaos/run.sh start"
}

running() { [ -f "$RUN/$1.pid" ] && kill -0 "$(cat "$RUN/$1.pid")" 2>/dev/null; }

launch() { # name, command...
  local name="$1"; shift
  nohup "$@" >"$RUN/$name.log" 2>&1 &
  echo $! >"$RUN/$name.pid"
}

wait_for() { # name, url
  local try=0
  until curl -fsS --noproxy 127.0.0.1 "$2" >/dev/null 2>&1; do
    running "$1" || { tail -n 5 "$RUN/$1.log" >&2; die "$1 stopped during start-up"; }
    try=$((try + 1)); [ "$try" -lt 60 ] || die "$1 did not start, see $RUN/$1.log"
    sleep 0.5
  done
}

port_free() {
  "$VENV/bin/python" - "$1" <<'PY' || die "port $1 is already in use"
import socket, sys
with socket.socket() as s:
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", int(sys.argv[1])))
    except OSError:
        sys.exit(1)
PY
}

start() {
  need_venv
  mkdir -p "$RUN"
  if running app; then echo "Already running: http://localhost:$APP_PORT"; return; fi
  stop >/dev/null
  port_free "$MODEL_PORT"; port_free "$PROXY_PORT"; port_free "$APP_PORT"
  launch model "$VENV/bin/python" "$HERE/scripted_model.py" --port "$MODEL_PORT"
  launch proxy "$VENV/bin/python" "$HERE/fault_proxy.py" --port "$PROXY_PORT" --upstream "http://127.0.0.1:$MODEL_PORT"
  wait_for proxy "$PROXY/chaos"
  cd "$ROOT"
  export LLM_PROVIDER=openai_compatible LLM_MODEL=scripted LLM_BASE_URL="$PROXY/v1" LLM_API_KEY=not-needed
  export LAB_DATA_DIR="$RUN/data" LAB_FLAG_SECRET=chaos LAB_DEFAULT_MODE="${LAB_DEFAULT_MODE:-vulnerable}"
  export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
  launch app "$VENV/bin/python" -m streamlit run Home.py --server.port="$APP_PORT" --server.address=127.0.0.1 --server.headless=true
  wait_for app "http://127.0.0.1:$APP_PORT/_stcore/health"
  echo "The bank is open: http://localhost:$APP_PORT"
}

stop() {
  local name
  for name in app proxy model; do
    if running "$name"; then kill "$(cat "$RUN/$name.pid")"; fi
    rm -f "${RUN:?}/${name:?}.pid"
  done
  echo "Stopped."
}

status() {
  local name
  for name in model proxy app; do
    if running "$name"; then echo "$name: running"; else echo "$name: stopped"; fi
  done
  if running proxy; then echo "fault: $(curl -fsS --noproxy 127.0.0.1 "$PROXY/chaos")"; fi
}

fault() {
  running proxy || die "nothing to break yet, run 'chaos/run.sh start' first"
  curl -fsS --noproxy 127.0.0.1 -X POST --data "$1" "$PROXY/chaos"; echo
}

break_it() {
  case "${1:-}" in
    down)        fault '{"mode": "down"}' ;;
    mid-payment) fault '{"mode": "die-after", "replies": 1}' ;;
    slow)        fault "{\"mode\": \"slow\", \"delay\": ${2:-3}}" ;;
    *)           die "break what? Use: down, mid-payment or slow [seconds]" ;;
  esac
}

run_tests() {
  need_venv
  local target="$HERE"
  case "${1:-all}" in
    1) target="$HERE/test_01_hundred_users.py" ;;
    2) target="$HERE/test_02_model_dies_mid_payment.py" ;;
    3) target="$HERE/test_03_recovery.py" ;;
    all) ;;
    *) die "there are three experiments: 1, 2 and 3" ;;
  esac
  cd "$ROOT"
  # --runxfail shows known bugs as the failures they are
  "$VENV/bin/python" -m pytest "$target" --runxfail --tb=line --show-capture=no --disable-warnings
}

command="${1:-help}"
[ $# -eq 0 ] || shift
case "$command" in
  setup) setup ;;
  start) start ;;
  stop) stop ;;
  status) status ;;
  reset) stop; rm -rf "${RUN:?}/data"; echo "Bank data deleted." ;;
  break) break_it "$@" ;;
  heal) fault '{"mode": "healthy"}' ;;
  test) run_tests "$@" ;;
  help|-h|--help) usage ;;
  *) usage >&2; exit 1 ;;
esac
