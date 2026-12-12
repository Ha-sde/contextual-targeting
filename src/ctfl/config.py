"""Config loading: YAML file -> nested dict with attribute-free access."""
from __future__ import annotations
import yaml
from pathlib import Path


def load_config(path: str | Path = "config.yaml") -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
