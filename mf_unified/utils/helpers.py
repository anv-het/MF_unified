"""
Helper / utility functions used across the project.
"""

import re
import json
from pathlib import Path
from typing import Any


def sanitize_filename(name: str) -> str:
    """
    Convert a fund name into a safe filesystem filename.
    e.g. "HDFC Balanced Advantage Fund - DIRECT / Growth" → "HDFC_Balanced_Advantage_Fund_DIRECT_Growth"
    """
    # Remove special chars except alphanumeric, spaces, hyphens
    cleaned = re.sub(r"[^\w\s-]", "", name)
    # Collapse whitespace / hyphens to single underscore
    cleaned = re.sub(r"[\s-]+", "_", cleaned.strip())
    # Remove trailing underscores
    cleaned = cleaned.strip("_")
    # Truncate to avoid OS path limits
    if len(cleaned) > 200:
        cleaned = cleaned[:200]
    return cleaned


def save_json(data: Any, filepath: Path) -> None:
    """Write data to a JSON file with pretty formatting."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_json(filepath: Path) -> Any:
    """Read and return JSON data from a file."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def safe_get(data: dict, *keys, default=None):
    """
    Safely traverse nested dicts.
    safe_get(d, "a", "b", "c") → d["a"]["b"]["c"] or default
    """
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            return default
    return current
