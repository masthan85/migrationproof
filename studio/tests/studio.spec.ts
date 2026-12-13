import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  page.on("pageerror", (err) => {
    throw err;
  });
  await page.goto("/#" + process.env.STUDIO_TEST_SESSION);
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
});
test("overview, guided demo, both outcomes, Monaco and analytics", async ({
  page,
}) => {
  await expect(page.getByText("Checking").first()).not.toBeVisible();
  await page.screenshot({
    path: "../docs/studio/overview.png",
    fullPage: true,
  });
  await page.getByText("Guided demo").click();
  await expect(page.locator(".monaco-diff-editor")).toBeVisible();
  await expect(page.getByText(/_scalar_max_min_sql/).first()).toBeVisible();
  await page.screenshot({ path: "../docs/studio/diff.png", fullPage: true });
  const next = () => page.getByText("Next", { exact: true }).click();
  await next();
  await expect(page.getByText(/58\/58/).first()).toBeVisible();
  await next();
  await expect(page.getByText(/Relay decisions · 5/)).toBeVisible();
  await next();
  await expect(page.getByText(/51\/51/).first()).toBeVisible();
  await next();
  await expect(page.getByText("Mismatch").first()).toBeVisible();
  await expect(page.getByText(/Allowed exception/)).toHaveCount(2);
  await page.getByLabel("Toggle theme").click();
  await page.screenshot({
    path: "../docs/studio/rejection.png",
    fullPage: true,
  });
  await next();
  await expect(page.getByText(/Approve, re-verify/)).toBeDisabled();
  await next();
  await expect(page.getByText("Historical measurements")).toBeVisible();
});
test("paid gates and offline replay", async ({ page }) => {
  await page.getByText("New run").click();
  for (const mode of ["Live engineering", "Live SIE demonstration"]) {
    await page.getByText(mode, { exact: true }).click();
    await page.getByText("Review paid run").click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByText("Cancel").click();
  }
  await page.getByText("Evidence replay", { exact: true }).click();
  await page.getByText("Open replay").click();
  await expect(page.getByText(/Full audit evidence/)).toBeVisible();
});
test("refused unapproved apply survives reload", async ({ page }) => {
  await page.getByText("Approvals", { exact: true }).click();
  await page.getByText("Try without approval").click();
  await expect(
    page.getByText("Running", { exact: true }).first(),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("explicit_approval_proposal_and_target_required", {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByText("History", { exact: true }).click();
  await expect(page.getByText("Blocked").first()).toBeVisible();
});
test("mobile navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("Checking").first()).not.toBeVisible();
  expect(
    await page
      .locator(".tableCard .badge")
      .first()
      .evaluate((el) => el.getBoundingClientRect().right),
  ).toBeLessThan(390);
  await page.screenshot({ path: "../docs/studio/mobile.png", fullPage: true });
  await page.getByLabel("Toggle navigation").click();
  await page.getByText("Workspace", { exact: true }).last().click();
  await expect(page.getByText("Open replay")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
});
