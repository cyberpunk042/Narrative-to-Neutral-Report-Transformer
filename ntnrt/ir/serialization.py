"""
IR Serialization — JSON import/export for IR artifacts.
"""

from pathlib import Path

from ntnrt.ir.schema_v0_1 import TransformResult


def to_json(result: TransformResult, indent: int = 2) -> str:
    """Serialize a TransformResult to JSON string."""
    return result.model_dump_json(indent=indent)


def from_json(json_str: str) -> TransformResult:
    """Deserialize a TransformResult from JSON string."""
    return TransformResult.model_validate_json(json_str)


def save(result: TransformResult, path: str | Path) -> None:
    """Save a TransformResult to a JSON file."""
    path = Path(path)
    path.write_text(to_json(result), encoding="utf-8")


def load(path: str | Path) -> TransformResult:
    """Load a TransformResult from a JSON file."""
    path = Path(path)
    return from_json(path.read_text(encoding="utf-8"))
