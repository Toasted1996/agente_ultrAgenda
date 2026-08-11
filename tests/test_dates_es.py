import pytest
from app.agent.dates_es import format_date_es


class TestFormatDateEs:
    def test_formats_august_date(self):
        assert format_date_es("2026-08-05") == "5 de agosto"

    def test_formats_january_date(self):
        assert format_date_es("2026-01-01") == "1 de enero"

    def test_formats_december_date(self):
        assert format_date_es("2026-12-25") == "25 de diciembre"
