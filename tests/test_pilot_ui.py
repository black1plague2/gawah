"""The restyled owner-side screens: one shared language switch, the tonal colour tokens, honest navs, no inline code."""
import re

from server import config

OWNER_PAGES = ["owner/owner.html", "studio/studio.html", "setup/setup.html", "setup/qr.html", "accounts/team.html"]
NAV_PAGES = OWNER_PAGES[:]


def read(rel):
    return (config.WEB_DIR / rel).read_text(encoding="utf-8")


def test_owner_pages_share_one_language_switch():
    for page in OWNER_PAGES:
        html = read(page)
        assert '<script src="/shared/lang.js"></script>' in html, page
        assert "data-lang-toggle" in html, page
        assert "/shared/ui.css" in html, page
        assert "/shared/auth.js" in html, page
        assert html.index("/shared/lang.js") < html.index("/shared/auth.js"), page
        assert 'data-default-lang="en"' in html, page


def test_owner_page_navs_point_at_the_new_screens_not_the_old_dashboard():
    for page in NAV_PAGES:
        html = read(page)
        nav = re.search(r"<nav[^>]*aria-label=\"Pages\"[^>]*>(.*?)</nav>", html, re.S).group(1)
        assert 'href="/owner"' in nav, page
        assert 'href="/dashboard"' not in nav, page


def test_language_module_uses_the_workers_storage_key_and_no_inline_code():
    js = read("shared/lang.js")
    assert '"gawah.worker.lang"' in js
    assert "innerHTML" not in js
    assert "gawah.worker.lang" in read("worker/worker.js")


def test_tonal_tokens_exist_and_pages_use_them():
    tokens = read("shared/tokens.css")
    for name in ("--tint-1", "--tint-2", "--tint-3", "--tint-4", "--tint-strong"):
        assert re.search(rf"{name}:\s*#[0-9A-Fa-f]{{6}}", tokens), name
    css = read("shared/ui.css") + read("owner/owner.css") + read("studio/studio.css") + read("worker/worker.css")
    assert "var(--tint-2)" in css and "var(--tint-strong)" in css
    # colour literals live in tokens.css only
    for rel in ("shared/ui.css", "owner/owner.css", "studio/studio.css", "setup/setup.css", "accounts/accounts.css", "worker/worker.css"):
        assert not re.search(r"#[0-9A-Fa-f]{3,8}\b", read(rel)), rel


def test_owner_dashboard_shows_labels_not_raw_keys_and_hides_the_name_box_when_signed_in():
    js = read("owner/owner.js")
    assert "friendlySummary" in js and "label_hi" in js
    assert "nameFromLogin" in js
    assert "item.machine !== item.station_name" in js  # the station name is not printed twice


def test_saved_card_labels_wrap_at_spaces():
    css = read("worker/worker.css")
    block = re.search(r"\.wk-lines \.k \{[^}]*\}", css).group(0)
    assert "overflow-wrap: anywhere" not in block
    assert "word-break: normal" in block


def test_sign_in_sign_up_and_worker_pages_use_the_shared_language_switch():
    for page, default in (("accounts/signin.html", "en"), ("accounts/signup.html", "en"), ("accounts/worker.html", "hi")):
        html = read(page)
        assert '<script src="/shared/lang.js"></script>' in html, page
        assert "data-lang-toggle" in html, page
        assert f'data-default-lang="{default}"' in html, page
        assert "<span lang=\"hi\"" not in html and "<small lang=" not in html, page  # no fixed Hindi next to English any more
