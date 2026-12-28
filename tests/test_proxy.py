"""Proxy selection and retry behavior when YouTube blocks an IP."""

import pytest

from youtube_transcript_mcp import transcript
from youtube_transcript_mcp.env import proxy

WEBSHARE_URL = "http://user-rotate:pass@p.webshare.io:80/"
BOT_CHECK = "Sign in to confirm you're not a bot"


@pytest.fixture
def webshare(monkeypatch):
    monkeypatch.setenv("WEBSHARE_PROXY_USERNAME", "user")
    monkeypatch.setenv("WEBSHARE_PROXY_PASSWORD", "pass")
    monkeypatch.setenv("YTM_PROXY", "http://other.example:80")


@pytest.fixture
def generic(monkeypatch):
    monkeypatch.delenv("WEBSHARE_PROXY_USERNAME", raising=False)
    monkeypatch.delenv("WEBSHARE_PROXY_PASSWORD", raising=False)
    monkeypatch.setenv("YTM_PROXY", "http://other.example:80")


def _capture_config(monkeypatch):
    import youtube_transcript_api

    seen = {}

    class Fake:
        def __init__(self, proxy_config=None):
            seen["config"] = proxy_config

        def fetch(self, video_id, languages):
            return type("Fetched", (), {"snippets": []})()

    monkeypatch.setattr(youtube_transcript_api, "YouTubeTranscriptApi", Fake)
    transcript._via_transcript_api("x", ["en"])
    return seen["config"]


def test_webshare_wins_and_retries_when_both_are_set(webshare, monkeypatch):
    assert proxy() == WEBSHARE_URL
    config = _capture_config(monkeypatch)
    assert config.url == WEBSHARE_URL
    assert config.retries_when_blocked == 10


def test_ytm_proxy_is_used_alone(generic, monkeypatch):
    assert proxy() == "http://other.example:80"
    assert _capture_config(monkeypatch).http_url == "http://other.example:80"


def _fail_with(monkeypatch, messages):
    calls = []

    def once(video_id, languages):
        calls.append(video_id)
        if len(calls) <= len(messages):
            raise RuntimeError(messages[len(calls) - 1])
        return "ok"

    monkeypatch.setattr(transcript, "_yt_dlp_once", once)
    return calls


def test_yt_dlp_retries_a_blocked_ip(webshare, monkeypatch):
    calls = _fail_with(monkeypatch, [BOT_CHECK, "HTTP Error 429"])
    assert transcript._via_yt_dlp("x", ["en"]) == "ok"
    assert len(calls) == 3


def test_yt_dlp_gives_up_eventually(webshare, monkeypatch):
    calls = _fail_with(monkeypatch, [BOT_CHECK] * 10)
    with pytest.raises(RuntimeError):
        transcript._via_yt_dlp("x", ["en"])
    assert len(calls) == transcript._YT_DLP_TRIES


def test_yt_dlp_does_not_retry_other_errors(webshare, monkeypatch):
    calls = _fail_with(monkeypatch, ["Private video"])
    with pytest.raises(RuntimeError):
        transcript._via_yt_dlp("x", ["en"])
    assert len(calls) == 1


def test_yt_dlp_does_not_retry_without_rotation(generic, monkeypatch):
    calls = _fail_with(monkeypatch, [BOT_CHECK])
    with pytest.raises(RuntimeError):
        transcript._via_yt_dlp("x", ["en"])
    assert len(calls) == 1
