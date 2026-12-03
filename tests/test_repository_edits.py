import pytest

from migrationproof.repository_tools import Edit, RepositoryTools, ToolRefusal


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
