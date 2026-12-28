import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile
import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    # Spawned query processes import the checker by name.
    sys.modules[name] = module
    sys.path.append(str((ROOT / path).parent))
    spec.loader.exec_module(module)
    return module


builder = load("build_agensi_skill", "scripts/build-agensi-skill.py")
checker = load("check_migration", "skills/migrationproof/scripts/check_migration.py")


def test_package_has_one_top_level_folder(tmp_path):
    output = tmp_path / "skill.zip"
    builder.build(output)
    names = zipfile.ZipFile(output).namelist()
    assert "migrationproof/SKILL.md" in names
    assert {name.split("/")[0] for name in names} == {"migrationproof"}
    assert not any("__pycache__" in name for name in names)


def test_skill_pins_the_project_versions():
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    skill = (builder.SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert checker.PACKAGES in skill
    assert all(f'"{package}"' in project for package in checker.PACKAGES.split())


def test_checker_runs_alone_from_a_temporary_file(tmp_path):
    """Agensi agents run each script from a temporary file, without the package."""
    script = tmp_path / "copied.py"
    script.write_bytes(Path(checker.__file__).read_bytes())
    result = subprocess.run(
        [sys.executable, str(script), "run", "--source", "sqlite", "--target", "duckdb",
         "--source-sql", "SELECT 5 / 2"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 1, result.stderr
    assert json.loads(result.stdout)["missing_examples"] == ["2"]


def test_listing_fits_the_form():
    listing = (ROOT / "agensi" / "listing.md").read_text(encoding="utf-8")
    fields = dict(re.findall(r"^## (.+?)\n\n(.+?)(?=\n\n## |\Z)", listing, re.DOTALL | re.MULTILINE))
    assert len(fields["Skill name"]) <= 60
    assert len(fields["Summary"]) <= 300
    assert 3 <= len(fields["What it does"].splitlines()) <= 6
    assert len(fields["Technical details"]) <= 1500
    assert len(fields["Note for buyers"]) <= 300
    # Agensi refuses listing text that links to another website.
    assert not re.search(r"https?://|www\.", listing)


@pytest.mark.parametrize("source, target, verdict", [
    ([[1, None]], [[1, None]], "match"),
    ([[1]], [[1.0]], "type_drift"),
    ([[1]], [[True]], "type_drift"),
    ([[1]], [["1"]], "mismatch"),
    ([[None]], [[""]], "mismatch"),
    ([[1], [1]], [[1]], "mismatch"),
    ([[2**53]], [[2**53 + 1]], "mismatch"),
    ([[float("nan")]], [[float("nan")]], "match"),
    ([[float("inf")]], [[float("inf")]], "match"),
    ([[1], [2]], [[2], [1]], "order_mismatch"),
    ([], [], "not_checked"),
    ([], [[1]], "mismatch"),
])
def test_reconcile(source, target, verdict):
    assert checker.reconcile(source, target, ordered=True)["verdict"] == verdict


def check(capsys, *args):
    code = checker.main(list(args))
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("source, target, code, verdict", [
    ("SELECT a / b FROM t", "SELECT a / b FROM t", 1, "mismatch"),
    ("SELECT a / b FROM t", "SELECT a // NULLIF(b, 0) FROM t", 0, "match"),
    ("SELECT a FROM t ORDER BY a", "SELECT a FROM t ORDER BY a", 1, "order_mismatch"),
    ("SELECT a FROM t", "SELECT missing FROM t", 1, "target_error"),
    ("SELECT a FROM t WHERE a > 99", "SELECT a FROM t WHERE a > 99", 2, "not_checked"),
    ("DROP TABLE t", "SELECT 1", 2, "not_checked"),
])
def test_run(capsys, source, target, code, verdict):
    result = check(capsys, "run", "--source", "sqlite", "--target", "duckdb",
                   "--schema", "t(a INTEGER, b INTEGER)", "--source-sql", source, "--target-sql", target)
    assert (result[0], result[1]["verdict"]) == (code, verdict)


def test_duckdb_cannot_read_files(capsys, tmp_path):
    secret = tmp_path / "private.csv"
    secret.write_text("value\nsentinel\n", encoding="utf-8")
    code, report = check(capsys, "run", "--source", "duckdb", "--target", "duckdb",
                         "--source-sql", f"SELECT * FROM read_csv('{secret.as_posix()}')")
    assert code == 2 and "sentinel" not in json.dumps(report)


def test_documented_fixture_works(capsys, tmp_path):
    text = (builder.SKILL / "references" / "fixtures-and-results.md").read_text(encoding="utf-8")
    fixture = tmp_path / "tables.json"
    fixture.write_text(text.split("```json\n")[1].split("```")[0], encoding="utf-8")
    sql = "SELECT c.region, SUM(o.total) FROM customers c JOIN orders o ON c.id = o.customer_id GROUP BY 1"
    code, report = check(capsys, "run", "--source", "sqlite", "--target", "duckdb",
                         "--fixture", str(fixture), "--source-sql", sql)
    assert code == 0 and report["source_rows"] == 2


def test_compare_exported_results(capsys, tmp_path):
    for name, rows in (("a", [[1, "x"]]), ("b", [[1, "y"]])):
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    assert check(capsys, "compare", str(tmp_path / "a.json"), str(tmp_path / "b.json"))[0] == 1
    assert check(capsys, "compare", str(tmp_path / "a.json"), str(tmp_path / "absent.json"))[0] == 2
