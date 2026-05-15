import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from validate_bion_content import validate_secrets


def test_secret_detection_flags_realistic_key(tmp_path):
    secret_file = tmp_path / "settings.py"
    secret_file.write_text("OPENAI_API_KEY='sk-" + "a" * 40 + "'\n", encoding="utf-8")

    findings = validate_secrets(tmp_path)

    assert any(finding.level == "error" for finding in findings)


def test_secret_detection_allows_placeholders(tmp_path):
    env_example = tmp_path / ".env.example"
    env_example.write_text("NOTION_TOKEN=REPLACE_WITH_NOTION_TOKEN\n", encoding="utf-8")

    findings = validate_secrets(tmp_path)

    assert findings == []
