"""Small terminal logging helpers for The Outsider."""

from datetime import datetime

def now():
    return datetime.now().strftime("%H:%M:%S")

def log(message):
    print(f"[{now()}] {message}", flush=True)
