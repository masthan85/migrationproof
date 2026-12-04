"""Explicit file capabilities, isolated copies, reviewable edits and human approval."""
from dataclasses import dataclass, asdict
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import tempfile


class ToolRefusal(ValueError):
    pass


@dataclass(frozen=True)
class Edit:
    path: str
    old: str
    new: str


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def patch_digest(edits):
    return digest(json.dumps([asdict(e) for e in edits], sort_keys=True))


class ApprovalAuthority:
    """In-process, single-use capabilities issued by the trusted operator interface.

    This object is never exposed through the model's tool dispatcher.
    """
    def __init__(self):
        self._grants = {}

    def approve(self, tools, edits, *, human_confirmed=False):
        if human_confirmed is not True:
            raise ToolRefusal("explicit_human_approval_required")
        token = secrets.token_urlsafe(32)
        self._grants[token] = (patch_digest(edits), tools.fingerprint())
        return token

    def consume(self, token, tools, edits):
        grant = self._grants.pop(token, None)
        if grant != (patch_digest(edits), tools.fingerprint()):
            raise ToolRefusal("approval_missing_stale_or_reused")


class RepositoryTools:
    def __init__(self, root, *, readable, editable=(), shared=False, authority=None):
        original = Path(root)
        if original.is_symlink():
            raise ToolRefusal("symlink_root")
        self.root = original.resolve(strict=True)
        self.readable, self.editable = frozenset(readable), frozenset(editable)
        self.shared, self.authority = shared, authority
        if not self.editable <= self.readable or len(self.readable) > 2000:
            raise ToolRefusal("invalid_file_capabilities")
        for name in self.readable:
            self.path(name)
        self._original = {name: self.read(name) for name in self.editable}
        self.initial_fingerprint = self.fingerprint()

    def path(self, name):
        if not isinstance(name, str) or "\\" in name or ":" in name or "\x00" in name:
            raise ToolRefusal("invalid_path")
        relative = PurePosixPath(name)
        if relative.is_absolute() or not relative.parts or any(
                p in {".", ".."} or p.startswith(".") for p in relative.parts):
            raise ToolRefusal("hidden_or_traversing_path")
        if name not in self.readable:
            raise ToolRefusal("file_not_authorized")
        current = self.root
        for part in relative.parts:
            current = current / part
            if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
                raise ToolRefusal("link_path")
        if not current.resolve().is_relative_to(self.root) or not current.is_file():
            raise ToolRefusal("path_outside_repository")
        if current.stat().st_size > 500_000:
            raise ToolRefusal("file_budget_exceeded")
        return current

    def read(self, name):
        return self.path(name).read_text(encoding="utf-8")

    def fingerprint(self):
        return digest(json.dumps({n: hashlib.sha256(self.path(n).read_bytes()).hexdigest()
                                  for n in sorted(self.readable)}, sort_keys=True))

    def apply(self, edits, *, approval=None):
        if not 0 < len(edits) <= 8:
            raise ToolRefusal("edit_budget_exceeded")
        originals, current = {}, {}
        for edit in edits:
            if edit.path not in self.editable or len(edit.old) + len(edit.new) > 64_000 or not edit.old:
                raise ToolRefusal("edit_not_authorized")
            if edit.path not in current:
                originals[edit.path] = current[edit.path] = self.read(edit.path)
            # Edits to one file apply in order, each to the text the previous edit left.
            text = current[edit.path]
            if text.count(edit.old) != 1:
                raise ToolRefusal("edit_preimage_not_unique")
            current[edit.path] = text.replace(edit.old, edit.new, 1)
            if len(current[edit.path].encode()) > 500_000:
                raise ToolRefusal("file_budget_exceeded")
        prepared = [(name, originals[name], current[name]) for name in originals]
        if self.shared:
            if self.authority is None:
                raise ToolRefusal("explicit_human_approval_required")
            self.authority.consume(approval, self, edits)
        changed = []
        try:
            for name, before, after in prepared:
                target = self.path(name)
                if target.read_text(encoding="utf-8") != before:
                    raise ToolRefusal("concurrent_file_change")
                temporary = target.with_name(target.name + ".migrationproof.tmp")
                if temporary.exists():
                    raise ToolRefusal("temporary_file_exists")
                try:
                    with temporary.open("x", encoding="utf-8", newline="") as stream:
                        stream.write(after)
                    if os.name == "posix":
                        temporary.chmod(target.stat().st_mode & 0o777)
                    os.replace(temporary, target)
                finally:
                    if temporary.exists():
                        temporary.unlink()
                changed.append((name, before))
        except (Exception, KeyboardInterrupt):
            for name, before in reversed(changed):
                self.path(name).write_text(before, encoding="utf-8")
            raise
        return patch_digest(edits)

    def reset(self):
        if self.shared:
            raise ToolRefusal("cannot_reset_shared_checkout")
        for name, original in self._original.items():
            self.path(name).write_text(original, encoding="utf-8")

    def diff(self):
        output = []
        for name, original in sorted(self._original.items()):
            output.extend(difflib.unified_diff(original.splitlines(True), self.read(name).splitlines(True),
                                              fromfile="a/"+name, tofile="b/"+name))
        return "".join(output)

    def review_edits(self):
        """Produce context-bound replacements for explicit operator approval."""
        edits = []
        for name, original in sorted(self._original.items()):
            current = self.read(name)
            if original == current:
                continue
            before, after = original.splitlines(True), current.splitlines(True)
            first = 0
            while first < min(len(before), len(after)) and before[first] == after[first]:
                first += 1
            suffix = 0
            while (suffix < len(before)-first and suffix < len(after)-first and
                   before[len(before)-suffix-1] == after[len(after)-suffix-1]):
                suffix += 1
            start, end_before, end_after = max(0, first-3), len(before)-suffix, len(after)-suffix
            context = min(3, suffix)
            end_before, end_after = end_before+context, end_after+context
            old, new = "".join(before[start:end_before]), "".join(after[start:end_after])
            if not old or original.count(old) != 1 or len(old)+len(new) > 64_000:
                raise ToolRefusal("proposal_requires_manual_review")
            edits.append(Edit(name, old, new))
        return edits


def isolated_copy(source, destination_parent, paths):
    """Copy only approved files; .git, credentials and future history are excluded."""
    source_tools = RepositoryTools(source, readable=paths)
    root = Path(tempfile.mkdtemp(prefix="migrationproof-", dir=destination_parent))
    if os.name == "posix":
        # The host sees a private outer directory. Docker mounts only its child.
        root = root / "repo"
        root.mkdir()
        root.chmod(0o755)
    total = 0
    for name in sorted(paths):
        data = source_tools.path(name).read_bytes()
        total += len(data)
        if total > 20_000_000:
            raise ToolRefusal("workspace_budget_exceeded")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if os.name == "posix":
            target.chmod(0o644)
            directory = target.parent
            while directory != root:
                directory.chmod(0o755)
                directory = directory.parent
    return root
