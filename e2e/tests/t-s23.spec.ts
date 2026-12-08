import { test, expect } from "@playwright/test";
import { ADMIN_EMAIL, describe, signIn } from "./helpers";

// S23: every look is offered with a real picture, and "Pick one of our looks" (Claude suggests, she accepts) changes the shop.
test("Design my shop: suggest, take a headline, accept, set the page order", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await describe(page);
  await page.goto(`/#/b/${id}`);
  await expect(page.getByRole("heading", { name: "The look of your shop" }).first()).toBeVisible();
  await expect(page.locator(".theme-opt")).toHaveCount(11);
  await expect(page.getByRole("link", { name: "See an example shop ↗" })).toHaveCount(11);
  await page.getByRole("button", { name: "Pick one of our looks" }).click();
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

// S23 fix: while the menu scrolls, the category row sticks UNDER the shop's top bar and never covers its name or links.
for (const slug of ["sunita", "zari", "imran", "sugarcrumb", "ember"]) {
  for (const width of [390, 1440]) {
    test(`${slug} at ${width}px: the stuck category row never covers the top bar`, async ({ page }) => {
      await page.setViewportSize({ width, height: 820 });
      await page.emulateMedia({ reducedMotion: "reduce" }); // instant scrolling, so the positions are final when read
      await page.goto(`/demo/${slug}`);
      await page.evaluate(() => {
        const m = document.querySelector("#cat-1")!;
        window.scrollTo(0, m.getBoundingClientRect().top + window.scrollY - 40);
      });
      const r = await page.evaluate(() => {
        const pill = document.querySelector("header.bar .pill")!.getBoundingClientRect();
        const chips = document.querySelector(".chips")!.getBoundingClientRect();
        const brand = document.querySelector(".brand")!.getBoundingClientRect();
        const hit = document.elementFromPoint(brand.left + 12, brand.top + brand.height / 2);
        return { chipsTop: chips.top, pillBottom: pill.bottom, brandOnTop: !!hit && !!hit.closest(".pill") };
      });
      expect(r.brandOnTop).toBe(true);
      expect(r.chipsTop).toBeGreaterThanOrEqual(r.pillBottom - 6); // under the bar, never above it
      expect(r.chipsTop).toBeLessThan(r.pillBottom + 12); // and right below it (no gap where the menu shows through)
    });
  }
}
