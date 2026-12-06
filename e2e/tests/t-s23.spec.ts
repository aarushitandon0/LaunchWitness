import { test, expect } from "@playwright/test";
import { ADMIN_EMAIL, describe, signIn } from "./helpers";

// S23: every look is offered with a real picture, and "Design my shop" (Claude suggests, she accepts) changes the shop.
test("Design my shop: suggest, take a headline, accept, set the page order", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await describe(page);
  await page.goto(`/#/b/${id}`);
  await expect(page.getByRole("heading", { name: "The look of your shop" }).first()).toBeVisible();
  await expect(page.locator(".theme-opt")).toHaveCount(11);
  await expect(page.getByRole("link", { name: "See an example shop ↗" })).toHaveCount(11);
  await page.getByRole("button", { name: "Design my shop" }).click();
  const card = page.getByRole("region", { name: "Suggested design" });
  await expect(card.getByText("Bakery & desserts")).toBeVisible();
  await card.getByRole("button", { name: "Use this headline" }).first().click();
  await expect(page.getByLabel("Big headline")).not.toHaveValue("");
  await card.getByRole("button", { name: "Use this design" }).click();
  await expect(page.getByText("Done: your shop now uses this design.")).toBeVisible();
  await page.getByRole("radio", { name: "Common questions first" }).click();
  await expect(page.getByRole("radio", { name: "Common questions first" })).toHaveAttribute("aria-checked", "true");
  const p = (await (await page.request.get(`/api/businesses/${id}`)).json()).profile;
  expect([p.theme, p.motif, p.section_order]).toEqual(["bakery", "cherries", "questions_first"]);
});
