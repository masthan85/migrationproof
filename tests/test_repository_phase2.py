import pytest
from migrationproof.repository_tools import RepositoryTools, Edit, ToolRefusal, ApprovalAuthority, isolated_copy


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
