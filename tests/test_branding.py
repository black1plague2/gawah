"""Per-factory branding: Hindi name and logo. Owner-only writes, size and type checks, factory isolation, backup."""
import pytest
from server.api import routes_branding
from server.store import backup
from tests.ops_helpers import FakeBucket
from tests.test_accounts import PASSWORD, add_worker, fast_scrypt, new_client, post, signup, station_phone  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 100
JPG = b"\xff\xd8\xff\xe0" + b"x" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"x" * 100


def put_logo(client, data=PNG, mime="image/png"):
    token = client.get("/api/auth/me").json()["csrf"]
    return client.post("/api/branding/logo", content=data, headers={"X-CSRF-Token": token, "Content-Type": mime})


def put_name(client, name):
    token = client.get("/api/auth/me").json()["csrf"]
    return client.put("/api/branding", json={"name_hi": name}, headers={"X-CSRF-Token": token})


def test_owner_sets_a_hindi_name_and_a_logo_and_reads_them_back():
    owner, _, _ = signup()
    assert owner.get("/api/branding").json() == {"name_hi": "", "logo_url": None}
    assert put_name(owner, "  श्री   प्लास्टिक्स ").json()["name_hi"] == "श्री प्लास्टिक्स"
    r = put_logo(owner)
    assert r.status_code == 200, r.text
    view = owner.get("/api/branding").json()
    assert view["name_hi"] == "श्री प्लास्टिक्स" and view["logo_url"].startswith("/branding/")
    got = owner.get(view["logo_url"])
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    assert got.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("data,mime", [(JPG, "image/jpeg"), (WEBP, "image/webp")])
def test_jpg_and_webp_are_accepted_and_replace_the_old_logo(data, mime):
    owner, _, _ = signup()
    assert put_logo(owner).status_code == 200
    assert put_logo(owner, data, mime).status_code == 200
    got = owner.get(owner.get("/api/branding").json()["logo_url"])
    assert got.content == data and got.headers["content-type"] == mime


def test_logo_size_and_type_checks():
    owner, _, _ = signup()
    assert put_logo(owner, PNG + b"y" * (200 * 1024), "image/png").status_code == 413
    assert put_logo(owner, b"y" * (300 * 1024), "image/png").status_code == 413  # stopped before the route reads it
    assert put_logo(owner, b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml").status_code == 415
    assert put_logo(owner, b"GIF89a" + b"x" * 50, "image/gif").status_code == 415
    assert put_logo(owner, PNG, "image/jpeg").status_code == 415  # the bytes must match what was declared
    assert put_logo(owner, b"", "image/png").status_code == 422
    assert put_logo(owner, PNG[:8] + b"x" * (200 * 1024 - 8), "image/png").status_code == 200  # exactly 200 KB is fine
    assert put_name(owner, "क" * 81).status_code == 422
    assert put_name(owner, "").status_code == 200


def test_only_the_owner_can_change_branding():
    owner, _, _ = signup()
    wid = add_worker(owner)
    assert put_logo(owner).status_code == 200
    phone = station_phone(owner)
    assert post(phone, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    assert put_logo(phone).status_code == 403
    assert put_name(phone, "x").status_code == 403
    token = phone.get("/api/auth/me").json()["csrf"]
    assert phone.delete("/api/branding/logo", headers={"X-CSRF-Token": token}).status_code == 403
    # a worker can read their own factory's branding and fetch the logo
    view = phone.get("/api/branding").json()
    assert view["logo_url"]
    assert phone.get(view["logo_url"]).content == PNG


def test_another_factory_cannot_fetch_the_logo():
    a, _, a_data = signup()
    b, _, _ = signup()
    assert put_logo(a).status_code == 200
    a_url = a.get("/api/branding").json()["logo_url"]
    assert b.get(a_url).status_code == 404
    assert new_client().get(a_url).status_code == 404  # signed out counts as no factory
    assert b.get("/api/branding").json()["logo_url"] is None
    assert b.get(f"/branding/{a_data['factory']['id']}/logo").status_code == 404
    assert b.get("/branding/..%2f..%2fbolo.db/logo").status_code == 404


def test_removing_the_logo():
    owner, _, _ = signup()
    put_logo(owner)
    url = owner.get("/api/branding").json()["logo_url"]
    token = owner.get("/api/auth/me").json()["csrf"]
    assert owner.delete("/api/branding/logo", headers={"X-CSRF-Token": token}).json()["logo_url"] is None
    assert owner.get(url).status_code == 404


def test_branding_is_in_the_cloud_backup_and_comes_back(monkeypatch, tmp_path):
    bucket = FakeBucket()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("GAWAH_BACKUP_BUCKET", "test-bucket")
    monkeypatch.setenv("GAWAH_BACKUP_PREFIX", "t")
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path / "a"))
    backup.set_storage_factory(lambda: bucket)
    backup.reset_state()
    try:
        owner, _, data = signup()
        fid = data["factory"]["id"]
        put_name(owner, "श्री")
        put_logo(owner)
        result = backup.backup_once()
        assert result["ok"] and result["branding"] == 2
        names = bucket.list_names("t/branding/")
        assert sorted(names) == sorted([f"t/branding/{fid}/brand.json", f"t/branding/{fid}/logo.png"])
        assert backup.backup_once()["branding"] == 0  # unchanged: not uploaded again
        put_name(owner, "श्री प्लास्टिक्स")
        assert backup.backup_once()["branding"] == 1  # a changed name is uploaded again

        monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path / "b"))  # a new, empty disk
        assert backup.restore_if_needed()["restored"] is True
        brand = routes_branding.read_brand(fid)
        assert brand["name_hi"] == "श्री प्लास्टिक्स" and brand["logo"] == "logo.png"
        assert (routes_branding.folder(fid) / "logo.png").read_bytes() == PNG
    finally:
        backup.set_storage_factory(None)
        backup.reset_state()
