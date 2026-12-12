import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { {{name}} } from "~/components/{{feature}}/{{name}}";

it("draws what it's given", () => {
  // KIT-TODO: what it should draw for the props it takes.
  expect(renderToStaticMarkup(<{{name}} label="hello" />)).toContain("hello");
});
