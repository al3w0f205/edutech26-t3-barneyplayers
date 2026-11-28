from app.adapters.smtp import recipient_allowed


def test_empty_allowlist_sends_to_everyone() -> None:
    assert recipient_allowed("rep-001@example.test", "")


def test_allowlist_matches_emails_and_domains() -> None:
    allowed = " Rep205@Gmail.com , @colegio.ec "
    assert recipient_allowed("rep205@gmail.com", allowed)
    assert recipient_allowed("colecturia@colegio.ec", allowed)
    assert not recipient_allowed("rep-001@example.test", allowed)
    assert not recipient_allowed("otro@gmail.com", allowed)
