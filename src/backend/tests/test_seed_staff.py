import pytest

from scripts.seed import staff_from_env


def test_seed_staff_parses_and_deduplicates() -> None:
    raw = " Ana@Colegio.ec:admin ; luis@colegio.ec:COLECTURIA,ana@colegio.ec:DIRECCION,,"
    assert staff_from_env(raw) == [
        ("ana@colegio.ec", "DIRECCION"),
        ("luis@colegio.ec", "COLECTURIA"),
    ]


def test_seed_staff_skips_demo_user_and_empty() -> None:
    assert staff_from_env("") == []
    assert staff_from_env("demo@example.test:ADMIN") == []


@pytest.mark.parametrize("raw", ["ana@colegio.ec", "ana@colegio.ec:GUARDIAN", "sin-arroba:ADMIN"])
def test_seed_staff_rejects_bad_entries(raw: str) -> None:
    with pytest.raises(SystemExit):
        staff_from_env(raw)
