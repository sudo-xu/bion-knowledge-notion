import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_bion_content import validate_content


def write_valid_content(root: Path) -> None:
    databases = root / "notion_content" / "databases"
    databases.mkdir(parents=True)
    (databases / "source_registry.csv").write_text(
        "Name,Source ID,Type,Domain,Status,URL,Last checked,Owner,Reviewer,Evidence level\n"
        "Source,SRC-1,Guideline,Test,Needs scientific review,https://example.org,2026-05-15,Owner,Reviewer,NEEDS_EVIDENCE_GRADING\n",
        encoding="utf-8",
    )
    (databases / "clinical_facts.csv").write_text(
        "Fact title,Fact ID,Domain,Status,Evidence level,Source IDs,Last reviewed,Owner,Reviewer\n"
        "Fact,FACT-1,Test,Needs scientific review,NEEDS_EVIDENCE_GRADING,SRC-1,2026-05-15,Owner,Reviewer\n",
        encoding="utf-8",
    )
    (databases / "decision_rules.csv").write_text(
        "Rule name,Rule ID,Domain,Status,Risk class,Source IDs,Fact IDs,Owner,Reviewer,Last reviewed,Evidence level,Fallback outcome\n"
        "Rule,RULE-1,Test,Needs technical review,Safety,SRC-1,FACT-1,Owner,Reviewer,2026-05-15,NEEDS_EVIDENCE_GRADING,insufficient_data\n",
        encoding="utf-8",
    )


def test_valid_content_passes_strict_validation(tmp_path):
    write_valid_content(tmp_path)

    findings = validate_content(tmp_path, strict=True)

    assert [finding for finding in findings if finding.level == "error"] == []


def test_decision_rule_without_fallback_fails(tmp_path):
    write_valid_content(tmp_path)
    decision_rules = tmp_path / "notion_content" / "databases" / "decision_rules.csv"
    decision_rules.write_text(
        "Rule name,Rule ID,Domain,Status,Risk class,Source IDs,Fact IDs,Owner,Reviewer,Last reviewed,Evidence level,Fallback outcome\n"
        "Rule,RULE-1,Test,Needs technical review,Safety,SRC-1,FACT-1,Owner,Reviewer,2026-05-15,NEEDS_EVIDENCE_GRADING,manual_review\n",
        encoding="utf-8",
    )

    findings = validate_content(tmp_path, strict=True)

    assert any("insufficient_data" in finding.message for finding in findings)
