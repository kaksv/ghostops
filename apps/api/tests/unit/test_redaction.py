from hypothesis import given, settings as hsettings
from hypothesis import strategies as st

from ghostops_api.engines.redact import redact

text_st = st.text(alphabet=st.characters(min_codepoint=32, max_codepoint=126), max_size=300)


@hsettings(max_examples=200)
@given(text_st)
def test_redaction_idempotent(text):
    once = redact(text)
    assert redact(once) == once


@hsettings(max_examples=100)
@given(text_st)
def test_redaction_bounded(text):
    assert len(redact(text)) <= 4100


def test_secrets_removed():
    samples = [
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc",
        "password=hunter2 something",
        "key: AKIAIOSFODNN7EXAMPLE",
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----",
        "token: abc123value",
    ]
    for s in samples:
        out = redact(s)
        assert "hunter2" not in out
        assert "AKIAIOSFODNN7EXAMPLE" not in out
        assert "MIIEow" not in out
        assert "abc123value" not in out
        assert "REDACTED" in out
