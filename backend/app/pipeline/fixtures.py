"""Serve source URLs from local files (tests and the offline sample run)."""

import json
from pathlib import Path

import httpx

SAMPLE_DIR = Path(__file__).parent / "sample_data"


def fixture_transport(folder: str | Path = SAMPLE_DIR) -> httpx.MockTransport:
    folder = Path(folder)
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in index:
            name, ctype = index[url]
            return httpx.Response(
                200, content=(folder / name).read_bytes(), headers={"content-type": ctype}
            )
        return httpx.Response(404, text="not found")

    return httpx.MockTransport(handler)


class RecordingTransport:
    """Fixture transport factory that remembers which URLs were requested (tests)."""

    def __init__(self, folder: str | Path = SAMPLE_DIR):
        self.inner = fixture_transport(folder)
        self.urls: list[str] = []

    def __call__(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            self.urls.append(str(request.url))
            return self.inner.handle_request(request)

        return httpx.MockTransport(handler)
