#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# Read the configured model from outsider/config.py without importing the package.
MODEL="$(python3 - <<'PY'
import ast
from pathlib import Path

tree = ast.parse(Path("outsider/config.py").read_text(encoding="utf-8"))
for node in tree.body:
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "MODEL":
                print(ast.literal_eval(node.value))
                raise SystemExit(0)
raise SystemExit("Could not find MODEL in outsider/config.py")
PY
)"

echo "== The Outsider setup =="
echo "Project: $PROJECT_DIR"
echo "Model:   $MODEL"
echo

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is not installed."
    echo "On CachyOS/Arch: sudo pacman -S python"
    exit 1
fi

PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
echo "Using Python $PYTHON_VERSION"

if ! python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
    echo "Error: Python 3.10 or newer is required."
    exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
    echo "Error: Ollama is not installed."
    echo "Install Ollama first: https://ollama.com/download"
    exit 1
fi

if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Ollama server is not responding. Trying to start it..."
    if command -v systemctl >/dev/null 2>&1 && systemctl --user start ollama.service >/dev/null 2>&1; then
        :
    else
        nohup ollama serve >/tmp/the-outsider-ollama.log 2>&1 &
    fi

    for _ in {1..20}; do
        if curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
            break
        fi
        sleep 1
    done
fi

if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Error: could not reach Ollama at http://127.0.0.1:11434."
    echo "Start it manually with: ollama serve"
    exit 1
fi

if [[ ! -d ".venv" ]]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

echo "Installing/updating Python dependencies..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo "Checking Ollama model..."
if ! ollama list | awk 'NR > 1 {print $1}' | grep -Fxq "$MODEL"; then
    echo "Model '$MODEL' is missing. Pulling it now..."
    ollama pull "$MODEL"
else
    echo "Model '$MODEL' is already available."
fi

echo
echo "Setup complete."
echo "Start the game with: ./run.sh"
