from who_dialed.compare import compare


def test_compare_sites_including_hosts():
    old = {"sites": {"old.net": {"old.net": {}}, "cdn.org": {"a.cdn.org": {}}}}
    new = {"sites": {"new.net": {"new.net": {}}, "cdn.org": {"b.cdn.org": {}}}}
    assert compare(old, new) == {
        "new": {"new.net": ["new.net"]}, "gone": {"old.net": ["old.net"]},
        "same": {"cdn.org": ["a.cdn.org", "b.cdn.org"]},
    }
