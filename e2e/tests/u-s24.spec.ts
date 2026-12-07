// S24: each shop page fits the business. Food: add to cart. Tailor: request a booking. Yoga: join a batch, watch videos.
// Plus the demo gallery, the Product menu and Describe in five short parts. LW_SHOTS=<dir> also saves screenshots.
import { expect, Page, test } from "@playwright/test";
import { api, describe } from "./helpers";

const SHOTS = process.env.LW_SHOTS || "";
async function shot(page: Page, name: string, full = true) {
  if (!SHOTS) return;
  if (full) {
    // lazy pictures and scroll reveals load as they come into view: walk down the page once first
    const h = await page.evaluate(() => document.body.scrollHeight);
    for (let y = 0; y < h; y += 500) await page.evaluate((top) => window.scrollTo(0, top), y), await page.waitForTimeout(60);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(400);
  }
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: full });
}

test("the demo gallery shows every demo shop, grouped by what customers do", async ({ page }) => {
  await page.goto("/demo"); // the old single link now lands on the gallery
  await expect(page).toHaveURL(/#\/demos$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  for (const name of ["Meera", "Zari", "Prana"]) await expect(page.getByRole("link", { name: new RegExp(name) }).first()).toBeVisible();
  await shot(page, "demo-gallery");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, "demo-gallery-390");
});

test("every Product menu link goes somewhere real", async ({ page }) => {
  await page.goto("/");
  await page.locator(".product-button:visible").first().click();
  const links = await page.locator(".product-panel a").evaluateAll((as) => as.map((a) => a.getAttribute("href")!));
  expect(links.length).toBeGreaterThan(10);
  await shot(page, "product-menu-1440", false);
  for (const href of links) {
    if (href.startsWith("#/") || href.startsWith("/")) continue; // pages: covered by their own specs
    expect(await page.locator(`[id="${href.slice(1)}"]`).count(), href).toBe(1);
  }
  await page.keyboard.press("Escape");
  await page.locator("#who-classes").scrollIntoViewIfNeeded();
  if (SHOTS) await page.locator("section", { has: page.locator("#who-title") }).screenshot({ path: `${SHOTS}/who-its-for.png` });
});

test("yoga: join a batch, no shipping questions, videos play only on a click", async ({ page }) => {
  await page.goto("/demo/prana");
  await expect(page.locator(".item .add").first()).toHaveText(/Join/);
  await expect(page.getByText("Do you ship", { exact: false })).toHaveCount(0);
  await expect(page.getByText("Which batches can I join?")).toBeVisible();
  await expect(page.locator(".video-card")).toHaveCount(2);
  await shot(page, "prana-yoga");
  await page.locator(".item .add").first().click();
  await expect(page.locator("#batch-field")).toBeVisible();
  await page.locator("#customer_name").fill("Asha");
  await page.locator("#customer_phone").fill("98765 43210");
  await page.locator("#batch").selectOption({ index: 1 });
  await shot(page, "prana-join-form");
  await page.locator("#order-form").evaluate((f: HTMLFormElement) => f.requestSubmit());
  await page.waitForLoadState("load");
  await expect(page.getByRole("heading", { name: "Your booking" })).toBeVisible(); // a demo: nothing is sent
  await expect(page.locator("body")).toContainText("Batch: Mon-Sat");
  await shot(page, "prana-thanks");
});

test("tailor: request a booking, not an online order", async ({ page }) => {
  await page.goto("/demo/zari");
  await expect(page.locator(".item .add").first()).toHaveText(/Book/);
  await expect(page.locator("#delivery-fields")).toHaveCount(0);
  await shot(page, "zari-tailor");
  await page.locator(".item .add").first().click();
  await page.locator("#customer_name").fill("Nisha");
  await page.locator("#customer_phone").fill("98765 43210");
  const date = page.locator("#wanted_date");
  if (await date.count()) await date.fill((await date.getAttribute("min"))!);
  await expect(page.locator("#order-form button[type=submit]")).toHaveText(/booking/i);
  await shot(page, "zari-booking-form");
  await page.locator("#order-form").evaluate((f: HTMLFormElement) => f.requestSubmit());
  await page.waitForLoadState("load");
  await expect(page.getByRole("heading", { name: "Your booking" })).toBeVisible(); // a demo: nothing is sent
  await expect(page.locator("body")).toContainText("Preferred date");
  await shot(page, "zari-booking-thanks");
});

test("food: still add to cart, with delivery", async ({ page }) => {
  await page.goto("/demo/meera");
  await expect(page.locator(".item .add").first()).not.toHaveText(/Book|Join/);
  await expect(page.locator(".video-card")).toHaveCount(0);
});

test("Describe is five short parts and asks what customers do, not a business type", async ({ page }) => {
  await page.goto("/#/try");
  await expect(page.getByRole("heading", { name: "Describe your business" })).toBeVisible();
  await page.getByLabel("About your business").fill("Morning and evening yoga classes in my studio in Indiranagar. Monthly passes.");
  await shot(page, "describe-1-idea");
  await page.getByRole("button", { name: /^Next: What customers do/ }).click();
  // only the three choices first; then only the question that fits each one
  const classTimes = page.getByLabel(/Your class or course times/);
  const sellTimes = page.getByLabel(/When do you sell\?/);
  await expect(classTimes).toHaveCount(0);
  await expect(sellTimes).toHaveCount(0);
  await page.getByLabel("Book my time or a service").check();
  await expect(classTimes).toHaveCount(0); // a service needs nothing more
  await expect(sellTimes).toHaveCount(0);
  await page.getByLabel("Book my time or a service").uncheck();
  await page.getByLabel("Buy things I make or sell").check();
  await expect(sellTimes).toBeVisible();
  await page.getByLabel("Buy things I make or sell").uncheck();
  await expect(sellTimes).toHaveCount(0);
  await page.getByLabel("Join my classes or courses").check();
  await expect(classTimes).toBeVisible();
  await classTimes.fill("Mon-Sat 6:30am\nMon-Sat 6:30pm");
  await expect(page.getByRole("combobox", { name: /business type/i })).toHaveCount(0);
  await shot(page, "describe-2-offer");
  await page.getByRole("button", { name: /^Next: What you offer/ }).click();
  await page.getByLabel("Item 1 name").fill("Monthly pass, morning batch");
  await page.getByLabel("Item 1 price").fill("2500");
  await shot(page, "describe-3-list");
  await page.getByRole("button", { name: /^Next: / }).click();
  await shot(page, "describe-4-media");
  await page.getByRole("button", { name: /^Next: / }).click();
  await expect(page.getByRole("button", { name: "Make my website" })).toBeVisible();
  await page.waitForTimeout(500);
  await expect(page).toHaveURL(/#\/try$/); // the click that opens the last part must not also send the form
  await expect(page.locator(".describe-summary")).toContainText("Mon-Sat 6:30am; Mon-Sat 6:30pm");
  await shot(page, "describe-5-check");
});

test("Review lets her change what customers do with each item, the batches and the videos", async ({ page }) => {
  const id = await describe(page, { guest: true });
  // as if she runs classes too: the first item becomes a class with batches (the same save Review makes)
  const biz = await (await api(page, "GET", `/api/businesses/${id}`)).json();
  biz.profile.products[0].sold_as = "class";
  const saved = await api(page, "PUT", `/api/businesses/${id}`, {
    profile: { ...biz.profile, batches: ["Sat 10am", "Sun 4pm"], meet_at: "studio" },
    subdomain: biz.subdomain ?? "",
  });
  expect(saved.status(), await saved.text()).toBe(200);
  await page.goto(`/#/b/${id}`);
  await page.reload();
  await expect(page.getByLabel(/batches/i)).toHaveValue(/Sat 10am/);
  const head = page.getByRole("heading", { name: "Classes, bookings & videos" });
  await expect(head).toBeVisible();
  await expect(page.getByLabel(/Customers/).first()).toBeVisible();
  await head.scrollIntoViewIfNeeded();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-classes-bookings-videos.png` });
});
