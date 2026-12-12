import { expect, test } from "@playwright/test";

test("{{name.words}}", async ({ page }) => {
  // KIT-TODO: the journey, as someone would take it: go somewhere, do something, see that it worked.
  await page.goto("/");
  await expect(page.locator("body")).toBeVisible();
});
