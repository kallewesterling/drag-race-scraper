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


class _FakeCommons:
    """Answers imageinfo for two files (a crop with no author, its original) and the crop's wikitext."""
    def get(self, url, params, headers=None, timeout=None):
        class R:
            status_code = 200
            def __init__(self, j): self._j = j
            def json(self): return self._j
            def raise_for_status(self): pass
        if params.get("prop") == "revisions":
            return R({"query": {"pages": [{"revisions": [{"slots": {"main": {"content": "{{Extracted from|1=Orig.jpg}}"}}}]}]}})
        pages = []
        for t in params["titles"].split("|"):
            em = {"LicenseShortName": {"value": "CC BY 2.0"}}
            if t == "File:Orig.jpg":
                em["Artist"] = {"value": '<a href="//x">Someone</a>'}
            pages.append({"title": t, "imageinfo": [{"url": "u", "descriptionurl": "d", "user": "Uploader", "extmetadata": em}]})
        return R({"query": {"pages": pages}})


def test_crop_takes_the_originals_author():
    meta = wikidata.commons_meta(_FakeCommons(), {"Crop.jpg"})
    assert meta["Crop.jpg"]["author"] == "Someone"
    assert "_user" not in meta["Crop.jpg"]
