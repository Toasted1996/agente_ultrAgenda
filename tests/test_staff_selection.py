from app.agent.staff_selection import match_staff

STAFF = [
    {"id": "staff-1", "full_name": "Carla Fuentes", "role": "owner"},
    {"id": "staff-2", "full_name": "Diego Soto", "role": "barber"},
]


class TestMatchStaff:
    def test_matches_full_name(self):
        assert match_staff("Carla Fuentes", STAFF)["id"] == "staff-1"

    def test_matches_first_name_case_insensitive(self):
        assert match_staff("diego", STAFF)["id"] == "staff-2"

    def test_matches_name_within_longer_sentence(self):
        assert match_staff("quiero con Carla porfa", STAFF)["id"] == "staff-1"

    def test_cualquiera_returns_none(self):
        assert match_staff("cualquiera", STAFF) is None

    def test_no_importa_returns_none(self):
        assert match_staff("no importa, el que sea", STAFF) is None

    def test_empty_text_returns_none(self):
        assert match_staff("", STAFF) is None
        assert match_staff(None, STAFF) is None

    def test_unmatched_name_returns_none(self):
        assert match_staff("Pedro Pérez", STAFF) is None
