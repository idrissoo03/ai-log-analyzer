import time

import pytest

from app import analyzer


def test_parse_keeps_only_errors_and_drops_timestamps():
    lines = ["2026-12-19T10:00:00Z ERROR db down", "INFO all good",
             "[2026-12-19 10:00:05,123] CRITICAL out of memory", "no errors here"]
    assert analyzer.parse(lines) == ["ERROR db down", "CRITICAL out of memory"]


@pytest.mark.parametrize("message, category", [
    ("ERROR database connection timeout", "database"),
    ("ERROR connection refused by upstream", "network"),
    ("ERROR login failed for user", "auth"),
    ("CRITICAL OOMKilled: out of memory", "memory"),
    ("ERROR something odd happened", "other"),
])
def test_categorize(message, category):
    assert analyzer.categorize([message])[0]["category"] == category


def test_identical_errors_are_grouped_and_sorted_by_count():
    incidents = analyzer.categorize(["ERROR a", "ERROR b", "ERROR b"])
    assert [(i["message"], i["count"]) for i in incidents] == [("ERROR b", 2), ("ERROR a", 1)]


@pytest.mark.parametrize("secret", [
    "10.0.0.12", "fe80::1ff:fe23:4567:890a", "::1", "2001:db8::",
    "2001:db8:0:0:0:0:2:1", "alice@example.com", "password=hunter2",
    "db_password: hunter2", '"api_key": "abc123xyz"', "Bearer abc.def-ghi",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.sig_abc", "sk-abcdefghijklmnop1234",
    "postgres://admin:hunter2@dbhost/app",
])
def test_mask_removes_secrets(secret):
    masked = analyzer.mask(f"ERROR failed: {secret} end")
    for value in ("10.0.0.12", "fe80", "::1", "2001", "alice@", "hunter2", "abc123xyz", "abc.def",
                  "eyJ", "sk-abc"):
        assert value not in masked
    assert masked.startswith("ERROR failed:") and masked.endswith("end")


def test_mask_keeps_ordinary_text():
    text = "ERROR job at 10:30:00 failed in std::vector, version 2.1.0"
    assert analyzer.mask(text) == text


@pytest.mark.parametrize("chunk", ["a", "eyJ", "a.", "1.", "a:", "://a:", "token= ", "a@a."])
def test_mask_stays_fast_on_hostile_input(chunk):
    line = (chunk * 2000)[:2000]
    start = time.perf_counter()
    for _ in range(20):
        analyzer.mask(line)
    assert time.perf_counter() - start < 2
