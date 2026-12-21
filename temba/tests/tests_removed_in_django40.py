import re
from pathlib import Path

from django.test import TestCase

TEMBA_DIR = Path(__file__).resolve().parent.parent

# each pattern is split so that this file does not match its own search
REMOVED_API_PATTERNS = (
    r"\bu" + r"gettext\w*",
    r"\bun" + r"gettext\w*",
    r"\bforce_" + r"text\b",
    r"django\.conf\.urls im" + r"port .*\burl\b",
    r"\burl" + r"quote",
    r"\burl" + r"unquote\b",
    r"is_safe" + r"_url",
    r"\.is_" + r"ajax\(",
    r"django\.utils\.timezone" + r"\.utc",
)
DJANGO_TIMEZONE_IMPORT = re.compile(r"^from django\.utils im" + r"port (.*\b)?timezone\b", re.MULTILINE)
TIMEZONE_UTC = re.compile(r"(^|[^.\w])timezone" + r"\.utc\b")


class RemovedDjango40ApiInventoryTest(TestCase):
    def test_no_removed_api_remains(self):
        removed_api = re.compile("|".join(f"(?:{pattern})" for pattern in REMOVED_API_PATTERNS))
        found = []

        for path in sorted(TEMBA_DIR.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            uses_django_timezone = DJANGO_TIMEZONE_IMPORT.search(source) is not None

            for number, line in enumerate(source.splitlines(), start=1):
                if removed_api.search(line) or (uses_django_timezone and TIMEZONE_UTC.search(line)):
                    found.append(f"{path.relative_to(TEMBA_DIR.parent)}:{number}")

        self.assertEqual([], found)
