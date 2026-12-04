# The Outsider

A terminal-only, four-agent social deduction game powered by a local Ollama model.

## How the game works

- Four AI participants are assigned roles: three insiders and one outsider.
- Insiders receive a secret word; the outsider must infer it from conversation.
- Participants exchange private messages during discussion.
- The group votes on who they think the outsider is.
- If the outsider is caught, they get one guess at the secret word.
- The result and per-player scores are printed in the terminal.

This project runs **one game per execution**. It does not include tournament mode,
batch simulations, dashboards, or a web interface.

## Requirements

- Python 3.10+
- Ollama installed and running
- A model pulled locally (default: `qwen3.5:4b`)

## Setup (CachyOS / Arch Linux)

Install the system prerequisites if needed:

```bash
sudo pacman -S python python-pip curl
```

Install Ollama separately if it is not already installed:
https://ollama.com/download

Then run the setup script:

```bash
chmod +x setup.sh run.sh
./setup.sh
```

The script creates `.venv`, installs Python dependencies, checks the Ollama
server, and pulls the configured model if it is missing.

## Run

```bash
./run.sh
```

You can also run the game directly with `.venv/bin/python run.py`.

Change `MODEL` and other game settings in `outsider/config.py`.

## Project layout

```text
the_outsider/
├── outsider/
│   ├── __init__.py
│   ├── agent.py          # agent prompts, memory, Ollama calls and decisions
│   ├── config.py         # model and game configuration
│   ├── game.py           # game rules, messaging, voting and scoring
│   ├── logging_utils.py  # timestamped terminal output
│   └── main.py           # one-game orchestration
├── tests/
├── requirements.txt
├── setup.sh
├── run.sh
├── run.py
└── README.md
```
