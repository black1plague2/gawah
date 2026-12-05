"""The operator page leads with Devanagari and keeps the Roman wording as a gloss."""
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
HTML = (WEB / "operator.html").read_text(encoding="utf-8")
JS = (WEB / "station" / "station.js").read_text(encoding="utf-8")


def test_mic_title_is_devanagari_with_a_sample_link_under_it():
    assert 'id="mic-label" lang="hi">बोलने के लिए दबाएँ' in HTML
    assert 'id="mic-sample"' in HTML and "No mic? Try a sample" in HTML
    assert 'id="live-badge"' in HTML


def test_roman_glosses_stay_in_the_page_script():
    # Demo script and docs quote these strings; they are now the small gloss under the Devanagari.
    assert "Daba ke bolo" not in HTML  # comes from the language pack
    assert "${lang.labels.mic} · hold and speak" in JS
    assert '"हाँ"' in JS and '"नहीं"' in JS and "lang.labels.yes" in JS
    for word in ("बैच", "मशीन", "तापमान", "रिजेक्ट"):
        assert word in JS


def test_type_instead_label_is_not_repeated_on_screen():
    assert 'class="sr-only" for="typed"' in HTML
