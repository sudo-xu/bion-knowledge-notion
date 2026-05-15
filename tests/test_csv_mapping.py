import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from notion_csv_to_database import build_property, load_config, validate_database_mapping


def test_build_supported_property_types():
    assert build_property("Title", "title")["title"][0]["text"]["content"] == "Title"
    assert build_property("A; B", "multi_select")["multi_select"] == [{"name": "A"}, {"name": "B"}]
    assert build_property("42,5", "number")["number"] == 42.5
    assert build_property("да", "checkbox")["checkbox"] is True
    assert build_property("2026-05-15", "date")["date"]["start"] == "2026-05-15"


def test_config_env_expansion(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTION_DB_TEST_ID", "test_database_id")
    config = tmp_path / "config.yaml"
    config.write_text(
        """
databases:
  Test:
    csv: test.csv
    database_id: "${NOTION_DB_TEST_ID}"
    title_column: "Name"
    properties:
      Name: { notion: "Name", type: "title" }
""",
        encoding="utf-8",
    )

    assert load_config(config)["databases"]["Test"]["database_id"] == "test_database_id"


def test_validate_database_mapping_reports_missing_column(tmp_path):
    csv_path = tmp_path / "test.csv"
    csv_path.write_text("Name\nRow\n", encoding="utf-8")
    config = {
        "csv": "test.csv",
        "title_column": "Name",
        "properties": {
            "Name": {"notion": "Name", "type": "title"},
            "Missing": {"notion": "Missing", "type": "rich_text"},
        },
    }

    try:
        validate_database_mapping(csv_path, "Test", config)
    except ValueError as exc:
        assert "Missing" in str(exc)
    else:
        raise AssertionError("validate_database_mapping should fail on missing CSV column")
