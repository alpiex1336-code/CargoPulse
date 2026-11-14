import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import type { Model } from "../src/lib/types";

test.use({ reducedMotion: "reduce" });

const evidence = path.resolve(process.cwd(), "apps/web/evidence/analysis-v2");
async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Evaluation role").selectOption("manager");
  await page.getByRole("button", { name: "Enter evaluation workspace" }).click();
  await expect(page.getByRole("heading", { name: "Recovery desk", exact: true })).toBeVisible();
}
async function assertAccessibility(page: Page) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
}
async function screenshots(page: Page, name: string) {
  await mkdir(evidence, { recursive: true });
  for (const width of [375, 768, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 1000 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: path.join(evidence, `${name}-${width}.png`), fullPage: true });
  }
}
async function waitForRun(page: Page, kind: "PROTECT" | "RECOVER") {
  await expect.poll(async () => {
    const list: Model<"AnalysisPage"> = await (await page.request.get("/api/v1/analysis")).json();
    return list.items.find(run => run.kind === kind)?.status;
  }, { timeout: 90_000 }).toBe("COMPLETED");
  const list: Model<"AnalysisPage"> = await (await page.request.get("/api/v1/analysis")).json();
  const run: Model<"AnalysisRecord"> = await (await page.request.get(`/api/v1/analysis/${list.items.find(run => run.kind === kind)!.id}`)).json();
  return run;
}

test("real Protect analysis links exact stored solutions, stale input, exports and responsive Jade UI", async ({ page }) => {
  const errors: string[] = []; page.on("pageerror", e => errors.push(e.message));
  await signIn(page); await page.goto("/protect");
  await page.getByLabel("Booked AWBs", { exact: true }).fill("60");
  await page.getByRole("button", { name: "Run Protect analysis", exact: true }).click();
  const run = await waitForRun(page, "PROTECT");
  expect(run.result?.kind).toBe("PROTECT"); if (run.result?.kind !== "PROTECT") throw new Error("Wrong result kind");
  const result = run.result;
  await expect(page.getByRole("heading", { name: "Offloads × chargeable carriage", exact: true })).toBeVisible();
  expect(result.points.length).toBeGreaterThan(0);
  const point = result.points.at(-1)!;
  await page.getByRole("button", { name: point.id, exact: true }).click();
  const inspector = page.locator("section").filter({ has: page.getByRole("heading", { name: "Selected load & assignment differences", exact: true }) });
  await expect(inspector).toContainText(point.id);
  await expect(inspector).toContainText(`${point.metrics.offloaded_awb_count}/${point.metrics.booked_awb_count}`);
  await expect(inspector).toContainText(point.metrics.carried_chargeable_kg);
  const chart = page.locator(".analysis-chart");
  await chart.getByRole("button", { name: "Zoom in", exact: true }).click();
  await expect(chart.getByRole("slider", { name: "Pan chart" })).toBeEnabled();
  await chart.getByRole("button", { name: "Reset view", exact: true }).click();
  const circle = chart.locator('circle[role="button"]').first(); await circle.focus(); await circle.press("End");
  const chartPoint = chart.locator('circle[aria-pressed="true"]');
  await expect(chartPoint).toHaveCount(1);
  await expect(inspector).toContainText((await chartPoint.getAttribute("data-point-id"))!);
  await page.getByLabel("Strict offload ceiling (ratio)").fill("0.01");
  await expect(page.getByText(/Parameters changed\. The stored results/)).toBeVisible();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export analysis JSON", exact: true }).click();
  await mkdir(evidence, { recursive: true }); await (await downloaded).saveAs(path.join(evidence, "protect-stored-evidence.json"));
  await assertAccessibility(page); await screenshots(page, "protect");
  const locale = page.getByRole("button", { name: "繁體中文" }); await locale.click();
  await expect(page.getByRole("heading", { name: "保護貨載", exact: true })).toBeVisible();
  await assertAccessibility(page); await page.screenshot({ path: path.join(evidence, "protect-zh-Hant-1920.png"), fullPage: true });
  expect(errors).toEqual([]);
});

test("real Recover deadline sweep preserves import workflow and separate fixed-plan state", async ({ page }) => {
  await signIn(page);
  await page.getByText("Deadline-analysis synthetic profiles", { exact: true }).click();
  await page.getByLabel("Affected ULD count", { exact: true }).fill("8");
  await page.getByRole("button", { name: "Load deadline profile", exact: true }).click();
  await expect(page.getByLabel("Source snapshot JSON")).not.toHaveValue("");
  await page.getByRole("button", { name: "Validate input", exact: true }).click();
  await expect(page.getByRole("button", { name: "Commit validated source" })).toBeEnabled();
  await page.getByRole("button", { name: "Commit validated source" }).click();
  await expect(page.getByText("Source committed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^Create scenario/ }).click();
  await expect(page).toHaveURL(/\/operations\/[a-f0-9-]+$/);
  await page.getByRole("button", { name: "Run deadline sweep", exact: true }).click();
  const run = await waitForRun(page, "RECOVER");
  expect(run.result?.kind).toBe("RECOVER"); if (run.result?.kind !== "RECOVER") throw new Error("Wrong result kind");
  const result = run.result; const point = result.points.at(-1)!;
  await expect(page.getByRole("heading", { name: "Proposed coverage over time", exact: true })).toBeVisible();
  const results = page.getByRole("region", { name: "Exact independent deadline results", exact: true });
  await results.getByRole("button", { name: `${point.deadline_hours} h`, exact: true }).click();
  const inspector = page.locator("section").filter({ has: page.getByRole("heading", { name: "Linked route, timeline & constraint inspector", exact: true }) });
  await expect(inspector).toContainText(point.id);
  await expect(inspector).toContainText(`${point.selected_cohort.numerator}/${point.selected_cohort.denominator}`);
  if (point.plan?.assignments.length) {
    await page.getByRole("combobox", { name: "Inspect proposed ULD", exact: true }).selectOption(point.plan.assignments[0].cargo_unit_id);
    await expect(inspector).toContainText(point.plan.assignments[0].path_id);
  }
  await page.getByRole("combobox", { name: "Curve interpretation", exact: true }).selectOption("fixed");
  await expect(page.getByRole("region", { name: "Exact fixed-plan cumulative events", exact: true })).toBeVisible();
  await expect(inspector).toContainText(result.fixed_plan_point_id!);
  await page.getByRole("combobox", { name: "Proposed milestone", exact: true }).selectOption("PROPOSED_FIRST_DEPARTURE");
  await expect(page.getByText(/Parameters changed\. Results below/)).toBeVisible();
  await assertAccessibility(page); await screenshots(page, "recover");
});
