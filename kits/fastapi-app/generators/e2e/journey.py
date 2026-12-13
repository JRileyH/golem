import re

from playwright.sync_api import Page, expect


def test_{{name.snake}}(page: Page, site_url: str) -> None:
    page.goto(site_url)
    # KIT-TODO: the journey as someone takes it: page.get_by_role("link", name="…").click(),
    # page.get_by_label("…").fill("…"), then expect() what they'd see at the end.
    expect(page).to_have_title(re.compile(r".+"))
