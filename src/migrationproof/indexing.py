"""Explicit public-file indexing; never scan a user's whole filesystem."""
from dataclasses import dataclass
import hashlib
from pathlib import Path

@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    source: str
    revision: str
    rule: str | None = None

def index_files(root, paths, *, source, revision):
    if not revision or not source.startswith("https://github.com/"):
        raise ValueError("Public source and pinned revision required")
    root = Path(root).resolve()
    chunks = []
    for name in paths:
        path = (root / name).resolve()
        if not path.is_relative_to(root) or path.is_symlink():
            raise ValueError("Path escapes repository")
        if path.suffix not in {".sql", ".md", ".py"} or any(
            part.startswith(".") for part in Path(name).parts):
            raise ValueError("Unapproved file")
        if path.stat().st_size > 100_000:
            raise ValueError("File budget exceeded")
        text = path.read_text(encoding="utf-8")
        for offset in range(0, len(text), 2000):
            content = text[offset:offset+2000]
            identity = hashlib.sha256((revision+name+str(offset)+content).encode()).hexdigest()
            chunks.append(Chunk(identity, content, source+"/"+name, revision))
            if len(chunks) > 100:
                raise ValueError("Index budget exceeded")
    return chunks
