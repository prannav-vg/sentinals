"""Loads secrets from .env (never hard-code keys in code that goes to GitHub)."""
import os

from dotenv import load_dotenv

load_dotenv()  # reads the .env file in the folder you run from


def env(name, default=None, required=False):
    value = os.getenv(name, default)
    if required and not value:
        raise SystemExit(f"[settings] missing {name} in .env — see README Week 2 setup")
    return value
