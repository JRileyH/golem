import { expect, test } from "@playwright/test";

test("add a note and see it in the list", async ({ page }) => {
  await page.goto("/notes");
  await page.getByRole("link", { name: "New note" }).click();
  await page.getByLabel("Note").fill("Buy oat milk");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/notes$/);
  await expect(page.getByText("Buy oat milk")).toBeVisible();
});
