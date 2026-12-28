"""Validate skills/migrationproof and build the ZIP that Agensi accepts."""
import argparse
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "migrationproof"
TEXT = {".md", ".txt", ".py"}


def frontmatter(text):
    """Read the scalar and list fields used in SKILL.md."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        raise ValueError("SKILL.md has no frontmatter")
    fields = {}
    for line in match[1].splitlines():
        if line.startswith("  - "):
            fields[key].append(line[4:])
        else:
            key, _, value = line.partition(":")
            fields[key] = value.strip() or []
    return fields


def validate(skill=SKILL):
    files = sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    fields = frontmatter((skill / "SKILL.md").read_text(encoding="utf-8"))
    checks = {
        "name matches the folder": fields["name"] == skill.name,
        "description is at most 1,024 characters": 0 < len(fields["description"]) <= 1024,
        "summary is at most 300 characters": 0 < len(fields["summary"]) <= 300,
        "at most 10 tags": len(fields["tags"]) <= 10,
        "at most 10 keywords": len(fields["keywords"]) <= 10,
        "at most 8 use cases": len(fields["use_cases"]) <= 8,
        "at most 100 files": len(files) <= 100,
        "at most 5 MB": sum(p.stat().st_size for p in files) <= 5_000_000,
        "scripts are under 20 KB": all(p.stat().st_size < 20_000 for p in files if p.suffix == ".py"),
        "no links to other websites in SKILL.md": "://" not in (skill / "SKILL.md").read_text(encoding="utf-8"),
        "text files only": all(p.suffix in TEXT and not p.is_symlink() for p in files),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("Package check failed: " + "; ".join(failed))
    return files


def build(output):
    files = validate()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(SKILL.parent).as_posix())
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "migrationproof.zip")
    args = parser.parse_args()
    print(f"Wrote {args.output} ({len(build(args.output))} files)")
