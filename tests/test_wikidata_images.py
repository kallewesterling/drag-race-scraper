"""Pictures from Wikimedia Commons: the credit text, and tracking parameters dropped."""

import json

from dragrace import wikidata


def test_plain_strips_html():
    html = '<a href="//commons.wikimedia.org/wiki/User:X" title="User:X">Some&nbsp;Body</a> &amp; <span>Other</span>'
    assert wikidata._plain(html) == "Some Body & Other"
    assert wikidata._plain("") is None and wikidata._plain(None) is None


def test_images_offline_from_cache(tmp_path):
    cache = tmp_path / "images.json"
    cache.write_text(json.dumps({
        "Q1": {"file": "A.jpg", "thumb": "https://thumb.example/a.jpg?utm_source=x", "page": "p", "author": "a",
               "license": "CC BY 2.0", "license_url": "u"},
        "Q2": None,
    }))
    got = wikidata.images({"Q1", "Q2", "Q3", "not-a-qid"}, offline=True, cache_file=cache)
    assert set(got) == {"Q1"}                       # no picture, unknown or invalid: left out
    assert got["Q1"]["thumb"] == "https://thumb.example/a.jpg"   # no tracking parameters


def test_files_offline_from_cache(tmp_path):
    cache = tmp_path / "files.json"
    cache.write_text(json.dumps({"A.jpg": {"file": "A.jpg", "thumb": "t", "page": "p", "author": "a",
                                           "license": "CC BY 4.0", "license_url": "u"}}))
    got = wikidata.files({"A.jpg", "B.jpg", ""}, offline=True, cache_file=cache)
    assert set(got) == {"A.jpg"}     # files never looked up (or not found) are left out
