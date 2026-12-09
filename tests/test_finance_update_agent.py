from scripts.finance_update_agent import _safe_error, queue_update, run_once


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload
        self.text = ""

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeHttp:
    def __init__(self, claim, schedule=None):
        self.claim = claim
        self.schedule = schedule
        self.posts = []

    def post(self, url, **kwargs):
        self.posts.append((url, kwargs))
        if url.endswith("/claim"):
            return self.claim
        if url.endswith("/schedule") and self.schedule is not None:
            return self.schedule
        return FakeResponse(200, {"status": "completed"})


def test_agent_does_nothing_when_no_job():
    client = FakeHttp(FakeResponse(204))

    result = run_once(client, lambda: (_ for _ in ()).throw(AssertionError("must not run")), "https://example/finance", "k" * 40)

    assert result == 0
    assert len(client.posts) == 1


def test_agent_claims_builds_and_completes_job():
    client = FakeHttp(FakeResponse(200, {"id": 7, "status": "running"}))
    payload = {"positions": [], "advisory": {"evidence": [], "summary": {"overall_view": "ok"}}}

    result = run_once(client, lambda: payload, "https://example/finance/", "k" * 40)

    assert result == 0
    assert client.posts[-1][0].endswith("/agent/update/7/complete")
    assert client.posts[-1][1]["json"] == payload
    assert client.posts[-1][1]["headers"]["X-Update-Agent-Key"] == "k" * 40


def test_agent_reports_bounded_failure_without_secret():
    client = FakeHttp(FakeResponse(200, {"id": 9, "status": "running"}))

    result = run_once(client, lambda: (_ for _ in ()).throw(RuntimeError("broker failed " + "x" * 1500)), "https://example/finance", "k" * 40)

    assert result == 1
    assert client.posts[-1][0].endswith("/agent/update/9/fail")
    assert len(client.posts[-1][1]["json"]["error"]) <= 1000


def test_queue_update_uses_agent_only_schedule_endpoint():
    client = FakeHttp(FakeResponse(204))

    result = queue_update(client, "https://example/finance", "k" * 40)

    assert result == 0
    assert client.posts[0][0].endswith("/agent/update/schedule")
    assert client.posts[0][1]["headers"]["X-Update-Agent-Key"] == "k" * 40


def test_queue_update_returns_failure_without_traceback():
    client = FakeHttp(FakeResponse(204), schedule=FakeResponse(500))

    assert queue_update(client, "https://example/finance", "k" * 40) == 1


def test_error_text_redacts_query_secrets():
    text = _safe_error(RuntimeError('request failed ?crtfc_key=supersecret&corp_code=123'))

    assert 'supersecret' not in text
    assert 'crtfc_key=[REDACTED]' in text
