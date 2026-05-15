import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from notion_md_importer import markdown_to_blocks, title_from_markdown


def test_markdown_to_blocks_basic_elements():
    markdown = """# Title

Paragraph text.

## Section
- bullet
1. numbered
> quote

```python
print("ok")
```

| A | B |
| - | - |
| 1 | 2 |
"""

    blocks = markdown_to_blocks(markdown)
    types = [block["type"] for block in blocks]

    assert "heading_1" in types
    assert "heading_2" in types
    assert "paragraph" in types
    assert "bulleted_list_item" in types
    assert "numbered_list_item" in types
    assert "quote" in types
    assert "code" in types


def test_title_from_first_h1():
    assert title_from_markdown(Path("example.md"), "# Русский заголовок\n\ntext") == "Русский заголовок"
