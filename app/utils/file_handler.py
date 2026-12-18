import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel


def read_text_file(path: Path | str, *, allow_empty: bool = False) -> str:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"File not found: {file_path}")

    content = file_path.read_text(encoding="utf-8")
    if not allow_empty and not content.strip():
        raise ValueError(f"File is empty: {file_path}")
    return content


def write_text_file(path: Path | str, content: str) -> Path:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return file_path


def read_json_file(path: Path | str) -> Any:
    raw = read_text_file(path)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc.msg}") from exc


def write_json_file(path: Path | str, data: Any) -> Path:
    payload = data.model_dump() if isinstance(data, BaseModel) else data
    serialized = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    return write_text_file(path, serialized)
