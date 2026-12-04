"""File capabilities, isolated copies, reviewable edits and human approval."""
import pytest

from migrationproof.repository_tools import ApprovalAuthority, Edit, RepositoryTools, ToolRefusal, isolated_copy


# Path capabilities, tamper checks, approval and isolated copies.


def repository(tmp_path, **options):
    (tmp_path / "code.py").write_text("value = 1\n")
    (tmp_path / "test_code.py").write_text("assert True\n")
    return RepositoryTools(tmp_path, readable=["code.py", "test_code.py"], editable=["code.py"], **options)


@pytest.mark.parametrize("path", ["../secret.py", "/secret.py", "C:/secret.py", ".env", "code.py:stream", "x\\code.py"])
def test_file_escape_refused(tmp_path, path):
    tools = repository(tmp_path)
    with pytest.raises(ToolRefusal):
        tools.read(path)


def test_test_tampering_refused(tmp_path):
    tools = repository(tmp_path)
    with pytest.raises(ToolRefusal):
        tools.apply([Edit("test_code.py", "True", "False")])
    assert tools.read("test_code.py") == "assert True\n"


def test_patch_is_reviewable_and_resettable(tmp_path):
    tools = repository(tmp_path)
    tools.apply([Edit("code.py", "value = 1", "value = 2")])
    assert "+value = 2" in tools.diff() and "-value = 1" in tools.diff()
    tools.reset()
    assert tools.diff() == ""


def test_shared_edit_requires_bound_single_use_human_approval(tmp_path):
    authority = ApprovalAuthority()
    tools = repository(tmp_path, shared=True, authority=authority)
    edits = [Edit("code.py", "value = 1", "value = 2")]
    with pytest.raises(ToolRefusal):
        tools.apply(edits)
    with pytest.raises(ToolRefusal):
        authority.approve(tools, edits)
    token = authority.approve(tools, edits, human_confirmed=True)
    tools.apply(edits, approval=token)
    assert tools.read("code.py") == "value = 2\n"
    with pytest.raises(ToolRefusal):
        authority.consume(token, tools, edits)


def test_approval_invalidated_by_changed_target(tmp_path):
    authority = ApprovalAuthority()
    tools = repository(tmp_path, shared=True, authority=authority)
    edits = [Edit("code.py", "value = 1", "value = 2")]
    token = authority.approve(tools, edits, human_confirmed=True)
    (tmp_path / "test_code.py").write_text("assert False\n")
    with pytest.raises(ToolRefusal):
        tools.apply(edits, approval=token)
    assert tools.read("code.py") == "value = 1\n"


def test_multi_file_preflight_prevents_partial_edit(tmp_path):
    tools = repository(tmp_path)
    with pytest.raises(ToolRefusal):
        tools.apply([Edit("code.py", "1", "2"), Edit("test_code.py", "True", "False")])
    assert tools.read("code.py") == "value = 1\n"


def test_isolated_copy_excludes_nonapproved_files(tmp_path):
    source, copies = tmp_path / "source", tmp_path / "copies"
    source.mkdir()
    copies.mkdir()
    (source / "code.py").write_text("pass\n")
    (source / ".env").write_text("not copied")
    copy = isolated_copy(source, copies, ["code.py"])
    assert (copy / "code.py").exists() and not (copy / ".env").exists()


def test_link_swapping_refused(tmp_path):
    tools = repository(tmp_path)
    target = tmp_path / "target.py"
    target.write_text("private")
    (tmp_path / "code.py").unlink()
    try:
        (tmp_path / "code.py").symlink_to(target)
    except OSError:
        pytest.skip("Host requires symlink privilege")
    with pytest.raises(ToolRefusal):
        tools.read("code.py")


# Several ordered edits to one file.


def _tools(tmp_path, text):
    (tmp_path / "code.py").write_text(text, encoding="utf-8")
    return RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])


def test_two_edits_to_one_file_are_both_applied(tmp_path):
    tools = _tools(tmp_path, "def first():\n    return 1\n\n\ndef second():\n    return 2\n")
    tools.apply([Edit("code.py", "return 1", "return 10"), Edit("code.py", "return 2", "return 20")])
    assert tools.read("code.py") == "def first():\n    return 10\n\n\ndef second():\n    return 20\n"


def test_each_edit_must_match_the_text_left_by_the_previous_one_and_nothing_is_written_otherwise(tmp_path):
    tools = _tools(tmp_path, "value = 1\nother = 1\n")
    with pytest.raises(ToolRefusal, match="edit_preimage_not_unique"):
        tools.apply([Edit("code.py", "value = 1", "value = 2"), Edit("code.py", "value = 1", "value = 3")])
    assert tools.read("code.py") == "value = 1\nother = 1\n"


@pytest.mark.parametrize("count", [0, 9])
def test_the_edit_budget_is_still_one_to_eight_edits(tmp_path, count):
    tools = _tools(tmp_path, "".join(f"v{i} = 0\n" for i in range(9)))
    with pytest.raises(ToolRefusal, match="edit_budget_exceeded"):
        tools.apply([Edit("code.py", f"v{i} = 0", f"v{i} = 1") for i in range(count)])


def test_patch_tool_tells_the_model_how_edits_to_one_file_combine():
    from migrationproof.reasoning import function_tools
    patch = next(t for t in function_tools({"patch"}) if t["function"]["name"] == "patch")
    description = patch["function"]["description"]
    assert "exactly once" in description and "apply in order" in description
