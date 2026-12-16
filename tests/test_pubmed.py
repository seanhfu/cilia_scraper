import pytest

from cilia_scraper.pubmed import PubMedClient, PubMedError


class FakeResponse:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.posts = []

    def post(self, url, data, timeout):
        self.posts.append((url, data))
        return self.responses.pop(0)


def make_client(responses, monkeypatch):
    monkeypatch.setattr("cilia_scraper.pubmed.time.sleep", lambda s: None)
    return PubMedClient(api_key="k", session=FakeSession(responses))


def test_search_sends_dates_and_dedupes(monkeypatch):
    client = make_client([FakeResponse(200, {"esearchresult": {"count": "3", "idlist": ["1", "2", "2"]}})], monkeypatch)
    assert client.search("cilia", "2024/01/01", "2024/12/31") == ["1", "2"]
    url, data = client.session.posts[0]
    assert url.endswith("esearch.fcgi")
    assert data["mindate"] == "2024/01/01" and data["datetype"] == "pdat" and data["api_key"] == "k"


def test_retries_then_succeeds(monkeypatch):
    client = make_client([FakeResponse(429), FakeResponse(200, text="<xml/>")], monkeypatch)
    assert list(client.fetch(["1"])) == ["<xml/>"]
    assert len(client.session.posts) == 2


def test_fetch_batches(monkeypatch):
    client = make_client([FakeResponse(200, text="a"), FakeResponse(200, text="b")], monkeypatch)
    assert list(client.fetch([str(i) for i in range(250)])) == ["a", "b"]
    assert client.session.posts[0][1]["id"].count(",") == 199


def test_bad_query_raises(monkeypatch):
    client = make_client([FakeResponse(200, {"esearchresult": {"ERROR": "bad"}})], monkeypatch)
    with pytest.raises(PubMedError, match="bad"):
        client.search("(", "2024/01/01", "2024/12/31")


def test_client_error_not_retried(monkeypatch):
    client = make_client([FakeResponse(400, text="nope")], monkeypatch)
    with pytest.raises(PubMedError, match="400"):
        client.search("x", "2024/01/01", "2024/12/31")
