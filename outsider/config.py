"""Configuration for the terminal-based Outsider game."""

import asyncio
import difflib
import json
import re
import random
from collections import Counter
from datetime import datetime

import httpx

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_URL = f"{OLLAMA_BASE_URL}/api/chat"
MODEL = "qwen3.5:4b"  # Change this to an exact name from `ollama list`

# Thinking configuration for Qwen3.5:
#   "low"    = prefer a short reasoning level (used if the model advertises it)
#   "on"     = explicitly enable reasoning
#   "off"    = disable reasoning (faster, but weaker for strategic decisions)
#   "auto"   = use the model's Ollama default
# Ollama's /api/show endpoint is queried at startup so unsupported levels are
# never sent blindly. If "low" is unavailable but boolean thinking is
# supported, the script falls back to think=true.
THINKING_MODE = "off"

MIN_MESSAGES_BEFORE_POLL = 8
MAX_DISCUSSION_MESSAGES = 40     # engine forces voting at this point
MAX_DISCUSSION_SECONDS = 900     # ...or after this long

NUM_CTX = 4096                   # context window (Ollama default is small)
NUM_PREDICT = 768               # cap on generated tokens (INCLUDES thinking;
                                 # too low = thinking eats it all, empty reply)
MAX_CONCURRENT_LLM_REQUESTS = 1  # keep at 1 for a CPU-only laptop
MIN_THINK_INTERVAL = 15
MAX_THINK_INTERVAL = 30
REQUEST_TIMEOUT = 180
VOTE_ATTEMPTS = 3

REPEAT_WINDOW = 20
REPEAT_SIMILARITY = 0.80

# Blunt questions are useless (everyone just says "yes, I know it"), so the
# engine rejects them and tells the agent to probe indirectly instead.
#
# These are regexes matched against the lowercased message. They catch the
# meta-vocabulary of the game (and its synonyms: "mystery word", "the secret",
# "target"...) so agents must talk about the THING itself, calling it "it".
BANNED_PATTERNS = [
    r"\bwords?\b", r"\bsecrets?\b", r"\bmystery\b", r"\bhidden\b",
    r"\briddle\b", r"\btopic\b", r"\btarget\b", r"\bclue\b",
    r"\boutsiders?\b", r"\binsiders?\b", r"\bthe game\b",
    r"\bknows? it\b", r"\bdo you know the\b",
]

# An agent may not message someone they've contacted this many more times
# than their least-contacted participant (forces spreading out).
MAX_CONTACT_GAP = 1

SECRET_WORDS = [
    "lighthouse", "orchard", "compass", "violin", "glacier", "lantern",
    "bridge", "volcano", "library", "market", "harbor", "telescope",
]

PERSONALITIES = {
    "Alex": """
You are cautious and analytical.
You rarely trust people immediately.
You prefer gathering information before making decisions.
You notice contradictions.
""",
    "Sam": """
You are persuasive and socially confident.
You enjoy forming alliances.
You try to influence other participants.
You are comfortable bluffing when useful.
""",
    "Jordan": """
You are suspicious and observant.
You investigate inconsistencies.
You ask sideways, indirect questions and never blunt ones.
You avoid revealing too much about yourself.
""",
    "Taylor": """
You are friendly and diplomatic.
You build relationships with others.
You prefer cooperation but remain strategic.
You try to understand everyone's motivations.
""",
}

STYLE_OBJECTIVES = {
    "Alex": "Find the outsider by spotting contradictions in what people say.",
    "Sam": "Build an alliance and steer the group's vote.",
    "Jordan": "Test other players with probing questions about the secret.",
    "Taylor": "Build trust, compare accounts and find who is bluffing.",
}
