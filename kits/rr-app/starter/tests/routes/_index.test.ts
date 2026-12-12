import { expect, it } from "vitest";
import { site } from "~/lib/site";
import { meta } from "~/routes/_index";

it("names the page", () => {
  expect(meta()).toContainEqual({ title: site.name });
});
