from playwright.sync_api import Page, expect


def test_adds_a_note(page: Page, site_url: str) -> None:
    page.goto(f"{site_url}/notes")
    page.get_by_label("New note").fill("Water the ferns")
    page.get_by_role("button", name="Add note").click()
    expect(page.get_by_text("Water the ferns")).to_be_visible()
    expect(page.get_by_label("New note")).to_have_value("")
