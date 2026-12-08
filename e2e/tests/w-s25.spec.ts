import { test, expect, type Page } from "@playwright/test";
import * as fs from "fs";
import * as path from "path";
import { ADMIN_EMAIL, api, describe, signIn } from "./helpers";

// S25: "Design a whole new page for me". Needs the app with SITE_DESIGNER_ENABLED=true (fixture mode: the sample
// sellers' saved designs). Make -> preview -> use -> back to a template, then each fixture's page at 390 and 1440 px:
// every slot with content is on screen, the basket adds up, no sideways scrolling, no console errors, and every
// visible word passes 4.5:1 against what is behind it (a second check on the palette proof).
// LW_SHOTS=<dir> saves screenshots (e.g. docs/screenshots/s25).
const SHOTS = process.env.LW_SHOTS || "";
const SELLERS = path.join(__dirname, "..", "..", "backend", "tests", "fixtures", "sellers");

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

/** A shop from a sample seller's words, made by the page's own fetch (so the fixture name matches the seller). */
async function shopFrom(page: Page, seller: string): Promise<number> {
  const s = JSON.parse(fs.readFileSync(path.join(SELLERS, `${seller}.json`), "utf-8"));
  if (!page.url().startsWith("http")) await page.goto("/");
  const [code, body] = await page.evaluate(async ([description, price_list]) => {
    const m = await (await fetch("/api/auth/me", { credentials: "same-origin" })).json();
    const f = new FormData();
    f.set("description", description);
    f.set("price_list", price_list);
    const r = await fetch("/api/businesses", {
      method: "POST", body: f, credentials: "same-origin", headers: m.csrf ? { "X-CSRF-Token": m.csrf } : {},
    });
    return [r.status, await r.text()] as [number, string];
  }, [s.description, s.price_list]);
  expect(code, body).toBe(201);
  return JSON.parse(body).id;
}

/** What a designed page must keep, measured in the browser. */
async function checkPage(page: Page) {
  await expect(page.locator(".lw-site")).toHaveCount(1);
  await expect(page.locator("form#order-form.lw-site")).toHaveCount(1); // one form (ours) is the whole designed area
  await expect(page.locator("form")).toHaveCount(1);
  const slots = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>(".lw-site .slot")].map((el) => {
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      return { name: el.className, filled: el.innerText.trim().length > 0 || el.querySelector("img,svg") !== null,
               w: r.width, h: r.height, shown: cs.visibility !== "hidden" && cs.display !== "none" && Number(cs.opacity) > 0 };
    }),
  );
  expect(slots.length, "all eleven slots").toBe(11);
  for (const s of slots.filter((s) => s.filled)) {
    expect(s.w * s.h, `${s.name} has a box`).toBeGreaterThan(0);
    expect(s.shown, `${s.name} is shown`).toBe(true);
  }
  for (const must of ["menu", "order", "hero-text"]) {
    expect(slots.find((s) => s.name.includes(`slot-${must}`))!.filled, `${must} has content`).toBe(true);
  }
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(wide, "no sideways scrolling").toBeLessThanOrEqual(0);
  // contrast of every visible text node in the designed area against the nearest solid background behind it
  const { low, measured } = await page.evaluate(() => {
    const rgb = (s: string) => (s.match(/[\d.]+/g) || []).map(Number);
    const lum = ([r, g, b]: number[]) => {
      const f = (c: number) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const bgOf = (el: Element | null): number[] | null => {
      for (; el; el = el.parentElement) {
        const cs = getComputedStyle(el);
        if (cs.backgroundImage !== "none") return null; // a picture or gradient behind: not measurable here
        const c = rgb(cs.backgroundColor);
        if (c.length >= 3 && (c.length === 3 || c[3] === 1)) return c.slice(0, 3);
      }
      return [255, 255, 255];
    };
    const out: string[] = [];
    let measured = 0;
    const walk = document.createTreeWalker(document.querySelector(".lw-site")!, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const el = n.parentElement!;
      if (!n.textContent!.trim() || el.closest("[hidden],.hp,.sr-only,svg,option")) continue;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      if (!r.width || !r.height || cs.visibility === "hidden") continue;
      const bg = bgOf(el);
      const fg = rgb(cs.color);
      if (!bg || (fg.length > 3 && fg[3] < 1)) continue;
      const [a, b] = [lum(fg.slice(0, 3)), lum(bg)].sort((x, y) => y - x);
      const ratio = (a + 0.05) / (b + 0.05);
      measured++;
      if (ratio < 4.5) out.push(`${n.textContent!.trim().slice(0, 30)} (${ratio.toFixed(2)})`);
    }
    return { low: out, measured };
  });
  expect(measured, "the contrast check measured the page's words").toBeGreaterThan(40);
  expect(low, "every visible word is easy to read").toEqual([]);
}

/** The basket adds up on a designed page: two adds and a plus, and the total is what the prices say. */
async function checkBasket(page: Page) {
  const adds = page.locator(".item .add");
  await adds.nth(0).click();
  await adds.nth(1).click();
  await page.locator(".item.chosen .plus").first().click();
  const prices = await page.locator(".item.chosen input").evaluateAll((els) =>
    els.map((e) => [Number((e as HTMLInputElement).value), Number((e as HTMLInputElement).dataset.price)]));
  const expected = prices.reduce((s, [q, p]) => s + q * p, 0);
  expect(expected).toBeGreaterThan(0);
  const shown = (await page.locator("#total").innerText()).replace(/[^\d]/g, "");
  expect(Number(shown)).toBe(expected);
}

async function openDesigned(page: Page, id: number, look: "" | "site", width: number) {
  await page.setViewportSize({ width, height: 900 });
  await page.emulateMedia({ reducedMotion: "reduce" }); // no reveal-on-scroll, so a full-page picture shows everything
  await page.goto(`/api/businesses/${id}/preview?inline=1${look ? `&look=${look}` : ""}`);
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
}

test("A whole new page: make, preview, use, switch back (meera_cakes)", async ({ page }) => {
  const errors = watchConsole(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await signIn(page, ADMIN_EMAIL);
  const id = await describe(page);
  const offered = (await (await page.request.get(`/api/businesses/${id}`)).json()).theme.site_designer;
  test.skip(!offered, "the app runs without SITE_DESIGNER_ENABLED=true");
  await page.goto(`/#/b/${id}`);
  await page.getByRole("button", { name: "Design a whole new page for me" }).click();
  const card = page.getByRole("region", { name: "A new page made for your shop by Claude" });
  await expect(card).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("2 more new pages today.")).toBeVisible();
  // the other two ways stay right there
  await expect(page.getByRole("button", { name: "Just change colours and fonts" })).toBeVisible();
  const frame = page.frameLocator("iframe.theme-preview");
  await expect(frame.locator(".lw-site")).toHaveCount(1);
  await expect(card.getByRole("button", { name: "Show my shop as it is" })).toBeVisible();
  await card.scrollIntoViewIfNeeded();
  await shot(page, "review-card-1440");
  // nothing has changed on her shop yet
  let biz = await (await page.request.get(`/api/businesses/${id}`)).json();
  expect(biz.theme.site_on).toBe(false);
  await card.getByRole("button", { name: "Use this page" }).click();
  await expect(page.getByText("Done: your shop now uses the page made for you.", { exact: false })).toBeVisible();
  await expect(card.getByText("Your shop uses this page now.")).toBeVisible();
  await expect(frame.locator(".lw-site")).toHaveCount(1);
  await expect(page.locator('.theme-opt[aria-checked="true"]')).toHaveCount(0);
  biz = await (await page.request.get(`/api/businesses/${id}`)).json();
  expect(biz.theme.site_on).toBe(true);
  // the page as customers see it, at a phone and a laptop width
  for (const width of [390, 1440]) {
    await openDesigned(page, id, "", width);
    await checkPage(page);
    await shot(page, `shop-meera_cakes-${width}`);
    await checkBasket(page);
  }
  // back to any template in one press; the card stays to switch back
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/#/b/${id}`);
  await page.locator(".theme-opt").nth(1).click();
  await expect(page.locator('.theme-opt[aria-checked="true"]')).toHaveCount(1);
  await expect(page.frameLocator("iframe.theme-preview").locator(".lw-site")).toHaveCount(0);
  biz = await (await page.request.get(`/api/businesses/${id}`)).json();
  expect(biz.theme.site_on).toBe(false);
  await expect(page.getByRole("region", { name: "A new page made for your shop by Claude" })
    .getByRole("button", { name: "Use this page" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 900 });
  await page.getByRole("region", { name: "A new page made for your shop by Claude" }).scrollIntoViewIfNeeded();
  await shot(page, "review-card-390");
  expect(errors, errors.join("\n")).toEqual([]);
});

for (const seller of ["tailor", "tiffin_service"]) {
  test(`A whole new page for ${seller}: slots, no sideways scroll, readable, no console errors`, async ({ page }) => {
    const errors = watchConsole(page);
    await signIn(page, ADMIN_EMAIL);
    const id = await shopFrom(page, seller);
    const offered = (await (await page.request.get(`/api/businesses/${id}`)).json()).theme.site_designer;
    test.skip(!offered, "the app runs without SITE_DESIGNER_ENABLED=true");
    const made = await api(page, "POST", `/api/businesses/${id}/design/site`);
    expect(made.status(), await made.text()).toBe(200);
    expect((await made.json()).ok, "the saved design passes every check").toBe(true);
    for (const width of [390, 1440]) {
      await openDesigned(page, id, "site", width);
      await checkPage(page);
      await shot(page, `shop-${seller}-${width}`);
    }
    expect(errors, errors.join("\n")).toEqual([]);
  });
}
