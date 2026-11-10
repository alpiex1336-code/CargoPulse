import { test, expect } from "@playwright/test";

test("real service: import, solve, review and record an in-app decision", async ({
  page,
}) => {
  const consoleErrors: string[] = [];
  page.on("pageerror", (error) => consoleErrors.push(error.message));
  page.on("console", (message) => {
    if (/Content Security Policy|violates.*directive/i.test(message.text()))
      consoleErrors.push(message.text());
  });
  await page.goto("/login");
  await page.getByLabel("Evaluation role").selectOption("manager");
  await page
    .getByRole("button", { name: "Enter evaluation workspace" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Recovery desk", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Load synthetic fixture" }).click();
  await expect(page.getByLabel("Source snapshot JSON")).not.toHaveValue("");
  await page
    .getByRole("button", { name: "Validate input", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Commit validated source" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Commit validated source" }).click();
  await expect(
    page.getByText("Source committed", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByLabel("Committed source ID", { exact: true }),
  ).not.toHaveValue("");
  await page
    .getByLabel("Scenario title (optional)")
    .fill("Synthetic browser Recover acceptance");
  await page
    .getByRole("button", { name: /^Create scenario/ })
    .click();
  await expect(page).toHaveURL(/\/operations\/[a-f0-9-]+$/);
  await page.getByRole("tab", { name: "Candidate paths", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Eligible paths", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("tab", { name: "Routes & cutoffs", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Urgency / cost of waiting",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Solve & compare" }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Solve & compare" }).click();
  const review = page.getByRole("link", {
    name: /^Review proposal/,
  });
  await expect(review).toBeVisible({ timeout: 90_000 });
  await review.click();
  await expect(
    page.getByRole("heading", { name: "Recovery proposal", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Independent validation PASS", { exact: true }),
  ).toBeVisible();

  await page
    .getByLabel("Decision rationale")
    .fill(
      "Reviewed synthetic plan, independent validation, all affected denominator and exact snapshot hashes.",
    );
  await page
    .getByLabel("I verified the full snapshot and plan hashes shown above.")
    .check();
  await page
    .getByLabel("Type the exact action to confirm")
    .fill("APPROVE_IN_APP");
  await expect(
    page.getByRole("button", { name: "Record decision", exact: true }),
  ).toBeEnabled();
  await page
    .getByRole("button", { name: "Record decision", exact: true })
    .click();
  await expect(
    page.getByRole("heading", {
      name: "Immutable decision receipt",
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.getByText("External write performed: NO", { exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: /Audit trail$/ }).click();
  await expect(
    page.getByRole("heading", { name: "Audit trail", exact: true }),
  ).toBeVisible();
  await expect(consoleErrors).toEqual([]);
});

test("real service: unauthenticated access is redirected and production controls stay explicit", async ({
  page,
}) => {
  await page.goto("/operations");
  await expect(page).toHaveURL(/\/login$/);
  await expect(
    page.getByText("SYNTHETIC / NOT CONNECTED", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "繁體中文", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "登入 CargoPulse", exact: true }),
  ).toBeVisible();
});
