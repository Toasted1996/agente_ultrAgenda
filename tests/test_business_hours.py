import pytest
from datetime import time
from app.calendar.business_hours import parse_business_hours


def test_parses_weekday_range():
    result = parse_business_hours("Lun-Vie 09:00-19:00")
    assert result[0] == (time(9, 0), time(19, 0))   # lunes
    assert result[4] == (time(9, 0), time(19, 0))   # viernes
    assert 5 not in result   # sábado no incluido
    assert 6 not in result   # domingo no incluido


def test_parses_full_week_range():
    result = parse_business_hours("Lun-Dom 10:00-20:00")
    assert len(result) == 7
    assert result[6] == (time(10, 0), time(20, 0))   # domingo


def test_invalid_format_raises_value_error():
    with pytest.raises(ValueError, match="formato"):
        parse_business_hours("Lunes a Viernes 9 a 19")


def test_empty_string_raises_value_error():
    with pytest.raises(ValueError, match="formato"):
        parse_business_hours("")
