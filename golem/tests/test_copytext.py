"""`just copy`: every page's words from demo data, the demo's own masked."""

from golem import copytext


def test_every_page_renders_and_only_the_apps_words_are_written(tmp_path):
    with copytext.golem(tmp_path) as client:
        got, broken = copytext.read(client)
    text = copytext.write(got, broken)

    assert broken == []
    assert "Pages that didn't render" not in text
    for route in ("## /", "## /insights", "## /p/{slug}", "## /p/{slug}/settings", "## /steps/{id}"):
        assert f"\n{route}\n" in text
    assert "#### Time to live" in text and "`button.primary` Send" in text  # the app's words, by element
    assert "Tree Cards" not in text and "a flashcard game" not in text  # the demo's, masked
    assert "## On every page" in text and text.count("`nav.tabs` Insights") == 1  # the nav, once


def test_a_step_label_is_masked_only_as_a_whole_part():
    demo = copytext.Data(copytext.re.compile("(?!)"), {"change", "ship"})
    assert copytext.masked("Ship: done", demo) == "‹…›: done"
    assert copytext.masked("What to change…", demo) == "What to change…"
    assert copytext.masked("✓ change", demo) == ""
