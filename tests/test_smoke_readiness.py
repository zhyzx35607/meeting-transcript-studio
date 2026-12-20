from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

smoke_script = Path(__file__).resolve().parents[1] / "scripts" / "smoke_transcript_search.py"
smoke_spec = importlib.util.spec_from_file_location("smoke_transcript_search", smoke_script)
assert smoke_spec is not None and smoke_spec.loader is not None
smoke_transcript_search = importlib.util.module_from_spec(smoke_spec)
smoke_spec.loader.exec_module(smoke_transcript_search)


def test_wait_for_server_drains_response_with_startup_timeout(monkeypatch) -> None:
    response = MagicMock()
    response.__enter__.return_value = response
    response.read.return_value = b"ready"
    observed: dict[str, object] = {}

    def open_response(url: str, timeout: float) -> MagicMock:
        observed["url"] = url
        observed["timeout"] = timeout
        return response

    monkeypatch.setattr(smoke_transcript_search.urllib.request, "urlopen", open_response)

    smoke_transcript_search.wait_for_server(SimpleNamespace(poll=lambda: None), "http://localhost/")

    assert observed == {"url": "http://localhost/", "timeout": 5}
    response.read.assert_called_once_with()
