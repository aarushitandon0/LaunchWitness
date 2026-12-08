import { test, expect, type Page } from "@playwright/test";
import * as fs from "fs";
import * as path from "path";
import { ADMIN_EMAIL, api, describe, signIn } from "./helpers";

// S23b: "Designed for you by Claude": make a version, preview it, use it, switch back to a template. The page made from
// the custom design is checked at 390 and 1440 px: no console errors, no sideways scrolling.
// LW_SHOTS=<dir> saves screenshots (e.g. docs/screenshots/s23b).
const SHOTS = process.env.LW_SHOTS || "";

function watchConsole(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  return errors;
}

async function shot(page: Page, name: string) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: name.startsWith("shop") });
}

test("Designed for you by Claude: make, preview, use, switch back", async ({ page }) => {
  const errors = watchConsole(page);
  await signIn(page, ADMIN_EMAIL);
  const id = await describe(page);
  await page.goto(`/#/b/${id}`);
  // S25: with SITE_DESIGNER_ENABLED the same button reads "Just change colours and fonts"
  await page.getByRole("button", { name: /^(Design it for me|Just change colours and fonts)$/ }).click();
  const card = page.getByRole("region", { name: "Designed for you by Claude" });
  await expect(card.getByText("Split image")).toBeVisible();
  await expect(card.getByText("Bodoni Moda and Figtree")).toBeVisible();
  await expect(page.getByText("2 more versions today.")).toBeVisible();
  await expect(page.getByText("Preview of the design made for you. Nothing has changed on your shop yet.")).toBeVisible();
  const frame = page.frameLocator("iframe.theme-preview");
  await expect(frame.locator("body.custom.cards-outlined")).toHaveCount(1);
  await card.scrollIntoViewIfNeeded();
  await shot(page, "review-card-1440");
  await card.getByRole("button", { name: "Use this design" }).click();
  await expect(page.getByText("Done: your shop now uses the design made for you.")).toBeVisible();
  await expect(card.getByText("Your shop uses this design now.")).toBeVisible();
  await expect(frame.locator("body.custom")).toHaveCount(1);
  // no template looks chosen while the custom design is on
  await expect(page.locator('.theme-opt[aria-checked="true"]')).toHaveCount(0);
  // the page order alone keeps it on
  await page.getByRole("radio", { name: "Common questions first" }).click();
  await expect(page.getByRole("radio", { name: "Common questions first" })).toHaveAttribute("aria-checked", "true");
  let biz = await (await page.request.get(`/api/businesses/${id}`)).json();
  expect(biz.theme.custom_on).toBe(true);
  // back to any template in one press; the card stays to switch back
  await page.locator(".theme-opt").nth(1).click();
  await expect(page.locator('.theme-opt[aria-checked="true"]')).toHaveCount(1);
  await expect(frame.locator("body.custom")).toHaveCount(0);
  biz = await (await page.request.get(`/api/businesses/${id}`)).json();
  expect(biz.theme.custom_on).toBe(false);
  expect(biz.theme.custom.spec.hero).toBe("halfbleed");
  await expect(card.getByRole("button", { name: "Use this design" })).toBeVisible();
  // the shop made from it, at a phone and a laptop width
  expect((await api(page, "PUT", `/api/businesses/${id}/design/custom`)).status()).toBe(200);
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" }); // no reveal-on-scroll, so a full-page picture shows everything
    await page.goto(`/api/businesses/${id}/preview?inline=1`);
    await expect(page.locator("body.custom")).toHaveCount(1);
    await expect(page.locator("li.item").first()).toBeVisible(); // the menu is untouched and there
    await page.waitForLoadState("networkidle");
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(wide, "no sideways scrolling").toBeLessThanOrEqual(0);
    await shot(page, `shop-${width}`);
  }
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto(`/#/b/${id}`);
  await page.getByRole("region", { name: "Designed for you by Claude" }).scrollIntoViewIfNeeded();
  await shot(page, "review-card-390");
  expect(errors, errors.join("\n")).toEqual([]);
});
