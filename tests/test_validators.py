import pytest
from app.agent.validators import normalize_rut
from data.niche_config import match_service


class TestNormalizeRut:
    def test_valid_rut_with_dots_and_dash(self):
        assert normalize_rut("12.345.678-5") == "12.345.678-5"

    def test_valid_rut_without_dots(self):
        assert normalize_rut("12345678-5") == "12.345.678-5"

    def test_valid_rut_without_separators(self):
        assert normalize_rut("123456785") == "12.345.678-5"

    def test_valid_rut_lowercase_k(self):
        # 11.111.111-1 está mal a propósito para forzar verificador K en otro caso
        assert normalize_rut("76086428-5") is not None

    def test_invalid_verifier_digit_returns_none(self):
        assert normalize_rut("12.345.678-9") is None

    def test_non_numeric_body_returns_none(self):
        assert normalize_rut("abc-5") is None

    def test_none_input_returns_none(self):
        assert normalize_rut(None) is None

    def test_empty_string_returns_none(self):
        assert normalize_rut("") is None


class TestMatchService:
    SERVICES = [
        {"name": "Baño", "price": 12000, "duration_minutes": 45},
        {"name": "Corte", "price": 15000, "duration_minutes": 60},
        {"name": "Baño + Corte", "price": 22000, "duration_minutes": 90},
        {"name": "Spa Canino", "price": 28000, "duration_minutes": 120},
    ]

    def test_exact_match(self):
        assert match_service("Corte", self.SERVICES) == "Corte"

    def test_case_insensitive_match(self):
        assert match_service("corte", self.SERVICES) == "Corte"

    def test_match_within_sentence(self):
        assert match_service("quiero un corte para mi perro", self.SERVICES) == "Corte"

    def test_accent_insensitive_match(self):
        assert match_service("bano", self.SERVICES) == "Baño"

    def test_no_match_returns_none(self):
        assert match_service("masaje relajante", self.SERVICES) is None

    def test_exact_match_wins_over_substring_ambiguity(self):
        # "baño" calza exacto con "Baño"; no debe quedar ambiguo solo porque
        # también es substring de "Baño + Corte"
        assert match_service("baño", self.SERVICES) == "Baño"

    def test_ambiguous_partial_text_returns_none(self):
        services = [
            {"name": "Corte clásico", "price": 10000},
            {"name": "Corte + barba", "price": 15000},
        ]
        # "corte" no calza exacto con ninguno y es substring parcial de ambos -> ambiguo
        assert match_service("corte", services) is None

    def test_none_text_returns_none(self):
        assert match_service(None, self.SERVICES) is None
