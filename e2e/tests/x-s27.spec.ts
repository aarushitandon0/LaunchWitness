import { expect, test, type Page } from "@playwright/test";
import { ADMIN_EMAIL, api, describe, launch, setAddress, signIn, unique } from "./helpers";

// S27: "Ask about your shop" is a Q&A thread. A question is answered at once; a chip runs its own checks and
// the answer is written afterwards. In fixture mode every shop replays ONE saved reply (the same convention as
// the Reader and the mystery shopper), so these assertions are about the THREAD, not about the words in it.

async function practiceShop(page: Page): Promise<number> {
  const id = await describe(page);
  await setAddress(page, id, unique("s27"));
  await launch(page, id, false);
  return id;
}

const askBox = (page: Page) => page.locator("section.ask-box");

test("a question is answered in the thread, with one button", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await practiceShop(page);
  await page.goto(`/#/b/${id}/report`);

  const box = askBox(page);
  await expect(box.getByRole("heading", { name: "Ask about your shop" })).toBeVisible();
  await expect(box.getByPlaceholder(/Ask anything, like/)).toBeVisible();
  const left = Number((await box.getByText(/questions left today/).innerText()).match(/\d+/)![0]);

  await box.getByLabel("Your question").fill("where can I see my orders?");
  await box.getByRole("button", { name: "Ask", exact: true }).click();

  const turn = box.locator(".ask-turn").first();
  await expect(turn).toContainText("where can I see my orders?", { timeout: 30_000 });
  await expect(turn.locator(".ask-reply")).not.toBeEmpty();
  await expect(turn.locator(".btn")).toBeVisible(); // the one action button, built by code
  await expect(box.getByText(`${left - 1} questions left today`)).toBeVisible();
});

test("a chip runs its own checks and the answer lands in the thread", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await practiceShop(page);
  const before = (await (await api(page, "GET", `/api/businesses/${id}/report`)).json()).run.id;
  await page.goto(`/#/b/${id}/report`);

  const box = askBox(page);
  await box.getByRole("button", { name: "My shop doesn't open" }).click();
  await expect(box.getByLabel("Your question")).toHaveValue("My shop doesn't open");
  await box.getByRole("button", { name: "Ask", exact: true }).click();

  // The thread stays on screen while the checks run, and the answer replaces the live steps by itself
  // (no reload: the page polls, as the mystery card does).
  const turn = box.locator(".ask-turn").first();
  await expect(turn).toContainText("My shop doesn't open", { timeout: 30_000 });
  await expect
    .poll(
      async () => {
        const r = await (await api(page, "GET", `/api/businesses/${id}/report`)).json();
        return r.run.id > before && r.ask_turns[0].status;
      },
      { timeout: 90_000 },
    )
    .toBe("answered");
  await expect(turn.locator(".ask-checking")).toHaveCount(0);
  await expect(turn.locator(".ask-reply")).not.toBeEmpty();

  // only the address and the padlock were checked (the chip's own area), as in S26
  const rep = await (await api(page, "GET", `/api/businesses/${id}/report`)).json();
  expect(rep.run.checks.map((c: { check: string }) => c.check).sort()).toEqual(["https", "site_points"]);
});

test("the thread keeps the newest questions and works on a phone", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await practiceShop(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/#/b/${id}/report`);
  const box = askBox(page);
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));

  for (const q of ["what are my opening hours?", "how do customers pay me?"]) {
    await box.getByLabel("Your question").fill(q);
    await box.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(box.locator(".ask-turn").first()).toContainText(q, { timeout: 30_000 });
  }
  await expect(box.locator(".ask-turn")).toHaveCount(2);
  await expect(box.locator(".ask-turn").first()).toContainText("how do customers pay me?"); // newest on top

  const wide = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(wide, "no sideways scrolling at 390 px").toBe(false);
  expect(errors).toEqual([]);
});

test("the “Yes, I got it” item tells her where to look if it isn't there", async ({ page }) => {
  await signIn(page, ADMIN_EMAIL);
  const id = await practiceShop(page);
  await page.goto(`/#/b/${id}/report`);
  await expect(page.locator(".confirmed-list")).toContainText("Check your Spam folder");
  await expect(page.locator(".confirmed-list")).toContainText("mark it “Not spam”");
});
