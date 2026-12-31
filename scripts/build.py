from datetime import date, timedelta
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_ENTRIES = 184
GROUP_COUNT = 10
CARD_VALUES = {"لازم است": "yes", "لازم نیست": "no", "نامشخص": "unknown"}
OFFER_VALUES = {"همیشه رایگان": "free", "اعتبار یا آزمایشی": "credit"}
PERSIAN_RE = re.compile(r"[\u0600-\u06FF]")


def extract_persian_entries():
    text = (ROOT / "source.md").read_text(encoding="utf-8")
    data = []
    sections = re.split(r"(?m)^## بخش \d+: ", text)[1:]
    for group, section in enumerate(sections, 1):
        parts = re.split(r"(?m)^### (\d+)\. ", section)
        for number, entry in zip(parts[1::2], parts[2::2]):
            title, body = entry.split("\n", 1)
            status = (
                "active"
                if "✅" in title
                else "conditional"
                if "⚠️" in title
                else "inactive"
            )
            name = re.sub(r"[✅⚠️🔴❌~]", "", title).strip()
            url = re.search(r"\*\*لینک:\*\*\s*(https?://\S+)", body)
            description = re.search(
                r"\*\*توضیحات و منابع:\*\*\s*(.*?)(?=\n\s*\n\*\*محدودیت)",
                body,
                re.S,
            )
            limits = re.search(
                r"\*\*محدودیت ها:\*\*\s*(.*?)(?=\n\s*\n\*\*راه حل)",
                body,
                re.S,
            )
            solutions = re.search(
                r"\*\*راه حل ها:\*\*\s*(.*?)(?=\n\s*---|\Z)", body, re.S
            )

            def clean(value):
                return re.sub(r"\*+|`|~~", "", value or "").strip()

            added = re.search(r"\*\*افزوده‌شده:\*\*\s*(\d{4}-\d{2}-\d{2})", body)
            entry = {
                "id": int(number),
                "name": name,
                "url": url.group(1) if url else "",
                "group": group,
                "status": status,
                "description": clean(description.group(1) if description else ""),
                "limits": clean(limits.group(1) if limits else ""),
                "solutions": clean(solutions.group(1) if solutions else ""),
            }
            tags = re.search(r"\*\*برچسب‌ها:\*\*\s*([^\n]+)", body)
            assert tags, f"Missing tag line for entry {number}"
            fields = dict(
                part.split(":", 1) for part in (p.strip() for p in tags.group(1).split("·")) if ":" in part
            )
            fields = {k.strip(): v.strip() for k, v in fields.items()}
            entry["card"] = CARD_VALUES[fields["کارت بانکی"]]
            entry["offer"] = OFFER_VALUES[fields["نوع رایگان"]]
            entry["pick"] = fields.get("پیشنهاد ویژه") == "بله"
            if added:
                entry["addedAt"] = added.group(1)
            data.append(entry)
    return data


def load_english():
    return json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8"))


def validate(data, english):
    assert len(data) == EXPECTED_ENTRIES, f"Incomplete extraction: {len(data)}"
    expected_ids = list(range(1, EXPECTED_ENTRIES + 1))
    assert sorted(item["id"] for item in data) == expected_ids, "IDs must be 1..N"
    assert {item["group"] for item in data} == set(range(1, GROUP_COUNT + 1)), "Groups must be 1..10"
    assert set(english) == {str(i) for i in expected_ids}, "English IDs must be 1..N"
    for item in data:
        for key in ("name", "url", "description", "limits", "solutions"):
            assert item[key], f"Missing {key} for entry {item['id']}"
        assert item["url"].startswith(("http://", "https://")), item["id"]
        if item.get("addedAt"):
            try:
                added = date.fromisoformat(item["addedAt"])
            except ValueError:
                raise AssertionError(f"Invalid addedAt date for entry {item['id']}: {item['addedAt']}")
            assert added <= date.today() + timedelta(days=1), (
                f"Future addedAt for entry {item['id']}: {item['addedAt']}"
            )
        en = english[str(item["id"])]
        for key in ("name", "description", "limits", "solutions"):
            assert en.get(key), f"Missing English {key} for entry {item['id']}"
            assert not PERSIAN_RE.search(en[key]), f"Persian text in English {key} for entry {item['id']}"
            assert "**" not in en[key] and "`" not in en[key], f"Markdown left in English {key} for entry {item['id']}"
        item["en"] = {
            key: en[key].strip() for key in ("name", "description", "limits", "solutions")
        }


def main():
    data = extract_persian_entries()
    english = load_english()
    validate(data, english)

    (ROOT / "data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    template = (ROOT / "template.html").read_text(encoding="utf-8")
    assert template.count("__DATA__") == 1, "Template must contain exactly one __DATA__ placeholder"
    embedded = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    (ROOT / "index.html").write_text(
        template.replace("__DATA__", embedded), encoding="utf-8"
    )
    print(f"Built {len(data)} entries (FA + EN)")


if __name__ == "__main__":
    main()
