"""Shared by the pilot-ops tests: a fake bucket (never real GCS) and a helper that saves rows through the API."""
from pathlib import Path

from fastapi.testclient import TestClient


class FakeBucket:
    """The same small interface as backup.GcsStorage, held in a dict."""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.fail_list = False  # simulate an unreachable bucket
        self.writes = 0

    def list_names(self, prefix):
        if self.fail_list:
            raise ConnectionError("bucket unreachable")
        return sorted(n for n in self.objects if n.startswith(prefix))

    def upload_file(self, local, name):
        self.writes += 1
        self.objects[name] = Path(local).read_bytes()

    def upload_text(self, name, text):
        self.writes += 1
        self.objects[name] = text.encode("utf-8")

    def download_file(self, name, local):
        Path(local).write_bytes(self.objects[name])

    def read_text(self, name):
        return self.objects[name].decode("utf-8")


def save_row(client: TestClient, batch=21, machine="Oven 1", temp=180, rejects=2, transcript="batch ek", station="oven-line"):
    r = client.post("/api/rows", json={"station_id": station, "batch_no": batch, "machine": machine,
                                       "temperature_c": temp, "rejects": rejects, "transcript": transcript,
                                       "source": "typed", "audio_url": None})
    assert r.status_code == 201, r.text
    return r.json()
