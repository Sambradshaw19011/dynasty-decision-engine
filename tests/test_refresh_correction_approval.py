from src.ingestion.nflverse.refresh_dst import correction_is_approved


def test_exact_digest_only():
    digest = "a" * 64
    assert correction_is_approved(digest, digest)
    assert not correction_is_approved(digest, "b" * 64)
    assert not correction_is_approved(digest, "")
    assert not correction_is_approved("yes", "yes")
    assert not correction_is_approved(None, "")
