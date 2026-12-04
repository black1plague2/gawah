import os
import time

import pytest

from server.domain.contracts import WitnessResult
from server.store import witness_store

RESULT = WitnessResult(reading=165, unit="C", legible=True, reason="Visible", status="none")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


def make(n=0):
    return witness_store.save("oven-line", b"\x89PNG\r\n\x1a\nimg%d" % n, "png", RESULT)


def age(root, stored, seconds):
    then = time.time() - seconds
    for path in (root / "witness" / f"{stored['witness_id']}.json",):
        os.utime(path, (then, then))


def present(root, stored):
    return ((root / "witness" / f"{stored['witness_id']}.json").exists(),
            (root / "photos" / f"{stored['witness_id']}.png").exists())


def test_old_unclaimed_photo_and_record_are_deleted_on_next_save(isolated):
    old = make(1)
    age(isolated, old, 31 * 60)
    fresh = make(2)
    assert present(isolated, old) == (False, False)
    assert present(isolated, fresh) == (True, True)


def test_old_claimed_photo_is_never_deleted(isolated):
    claimed = make(1)
    witness_store.consume(claimed["witness_id"])
    age(isolated, claimed, 24 * 3600)
    make(2)
    assert present(isolated, claimed) == (True, True)


def test_unclaimed_files_are_capped_at_newest(isolated, monkeypatch):
    monkeypatch.setattr(witness_store, "MAX_UNCLAIMED", 5)
    stored = []
    for n in range(8):
        stored.append(make(n))
        age(isolated, stored[-1], 100 - n)  # later = newer
    make(99)
    left = [s for s in stored if present(isolated, s) == (True, True)]
    assert len(left) == 4  # 5 cap including the just-saved one
    assert left == stored[-4:]


def test_cap_never_removes_claimed_photos(isolated, monkeypatch):
    monkeypatch.setattr(witness_store, "MAX_UNCLAIMED", 2)
    claimed = []
    for n in range(4):
        claimed.append(make(n))
        witness_store.consume(claimed[-1]["witness_id"])
    make(50), make(51), make(52)
    assert all(present(isolated, c) == (True, True) for c in claimed)
