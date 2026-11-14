import { test, expect, type Page, type Route } from "@playwright/test";
import type { Model, Plan, Scenario } from "../src/lib/types";

let plan: Plan;
let scenario: Scenario;
let candidateSet: Model<"CandidateSet">;

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Evaluation role").selectOption("manager");
  await page.getByRole("button", { name: "Enter evaluation workspace" }).click();
  await expect(page.getByLabel("Source snapshot JSON")).toBeVisible();
}

// Use the same real import/solve workflow as recover.spec.ts. Only the resources
// named by each test are intercepted; authentication and plan creation are real.
async function createRecoveryFixture(page: Page, coverage: "complete" | "pruned") {
  await page.getByRole("button", { name: "Load synthetic fixture" }).click();
  const source = page.getByLabel("Source snapshot JSON");
  await expect(source).not.toHaveValue("");
  const snapshot = JSON.parse(await source.inputValue());
  snapshot.cargo_units = snapshot.cargo_units.slice(0, 8);
  const unitIds = new Set(snapshot.cargo_units.map((unit: { id: string }) => unit.id));
  snapshot.route_permissions = snapshot.route_permissions.filter((permission: { cargo_unit_id: string }) => unitIds.has(permission.cargo_unit_id));
  if (coverage === "complete") {
    // One handling window leaves at most four direct flight/position paths per
    // unit, below the unchanged published-policy limit of 20. Fewer units alone
    // do not bound the handling alternatives generated for each flight.
    snapshot.handling_windows = snapshot.handling_windows.slice(0, 1);
  }
  await source.fill(JSON.stringify(snapshot));
  await page.getByRole("button", { name: "Validate input", exact: true }).click();
  await expect(page.getByRole("button", { name: "Commit validated source" })).toBeEnabled();
  await page.getByRole("button", { name: "Commit validated source" }).click();
  await expect(page.getByText("Source committed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /^Create scenario/ }).click();
  await expect(page).toHaveURL(/\/operations\/[a-f0-9-]+$/);
  await page.getByRole("button", { name: "Solve & compare" }).click();
  await page.getByRole("link", { name: /^Review proposal/ }).click({ timeout: 90_000 });
  await expect(page).toHaveURL(/\/plans\/[a-f0-9-]+$/);
  const id = new URL(page.url()).pathname.split("/").pop();
  const response = await page.request.get(`/api/v1/plans/${id}`);
  expect(response.status()).toBe(200);
  const plan: Plan = await response.json();
  const scenario: Scenario = await (await page.request.get(`/api/v1/scenarios/${plan.scenario_id}`)).json();
  const candidateSet: Model<"CandidateSet"> = await (await page.request.get(`/api/v1/scenarios/${plan.scenario_id}/candidates`)).json();
  expect(plan.plan.assignments.length).toBeGreaterThan(0);
  expect(candidateSet.paths.some((p) => p.id === plan.plan.assignments[0].path_id)).toBe(true);
  return { plan, scenario, candidateSet };
}

test.beforeAll(async ({ browser }) => {
  const page = await browser.newPage();
  await signIn(page);
  ({ plan, scenario, candidateSet } = await createRecoveryFixture(page, "complete"));
  expect(candidateSet.pruned_path_count).toBe(0);
  await page.close();
});

test.beforeEach(async ({ page }) => { await signIn(page); });

test("Protect remains a labelled, versioned synthetic load-selection sandbox", async ({ page }) => {
  await page.goto("/protect/sandbox");
  await expect(page.getByText("Synthetic sandbox", { exact: true })).toBeVisible();
  await expect(page.getByText(/synthetic-awb-selection-v1/)).toBeVisible();
  await expect(page.getByText("Outcome by policy", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Nothing is stored or sent to any airline system/)).toBeVisible();
});
const urgencyUrl = "**/api/v1/scenarios/*/urgency?evidence=hold";
const candidateUrl = "**/api/v1/scenarios/*/candidates";
const explanation = (page: Page) => page.getByTestId("dispatch-explanation");
async function openConsole(page: Page, planId = plan.id) {
  await page.goto(`/plans/${planId}/console`);
  await expect(page.getByTestId("held-evidence-notice")).toContainText("Hypothetical held-evidence replay");
  await expect(page.getByRole("columnheader", { name: "What-if R-VaR", exact: true })).toBeVisible();
}
async function selectAssignment(page: Page, selectedPlan = plan, selectedScenario = scenario) {
  const unit = selectedScenario.snapshot.cargo_units.find((u) => u.id === selectedPlan.plan.assignments[0].cargo_unit_id)!;
  const button = page.getByRole("button", { name: `${unit.uld_code} · ${unit.uld_type}`, exact: true });
  await button.click();
  return page.getByRole("row").filter({ has: button });
}

test("real pruned candidates cannot establish a complete current comparison", async ({ page }) => {
  const fixture = await createRecoveryFixture(page, "pruned");
  expect(fixture.candidateSet.pruned_path_count).toBeGreaterThan(0);
  expect(fixture.candidateSet.quality_issues.some((issue) => issue.code === "PATHS_PRUNED")).toBe(true);
  expect(fixture.candidateSet.snapshot_hash).toBe(fixture.scenario.snapshot_hash);
  await openConsole(page, fixture.plan.id);
  await selectAssignment(page, fixture.plan, fixture.scenario);
  await expect(explanation(page)).toContainText("Current comparison unavailable");
  await expect(explanation(page)).toContainText("pruned");
  await expect(explanation(page)).toContainText("Assigned-path cutoff unverified");
  await expect(explanation(page)).not.toContainText("Current candidate path cutoff");
  await expect(explanation(page)).not.toContainText("On its best available flight");
  await expect(explanation(page)).not.toContainText("this is the last option");
});

for (const mode of ["loading", "forbidden", "timeout", "missing-samples"] as const) {
  test(`held urgency ${mode}: unknown is never permission to wait or zero risk`, async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => { release = resolve; });
    await page.route(urgencyUrl, async (route) => {
      if (mode === "loading") { await gate; await route.abort("failed"); }
      else if (mode === "forbidden") await route.fulfill({ status: 403, json: { detail: "Urgency denied", code: "FORBIDDEN" } });
      else if (mode === "timeout") await route.abort("timedout");
      else await route.fulfill({ json: [] });
    });
    try {
      await openConsole(page);
      const row = await selectAssignment(page);
      await expect(row.locator("td").nth(3)).toHaveText("Unknown");
      await expect(row.locator("td").nth(4)).toHaveText(mode === "loading" ? "What-if loading" : mode === "missing-samples" ? "What-if unknown" : "What-if unavailable");
      await expect(page.getByText("Can wait", { exact: true })).toHaveCount(0);
      const regret = page.getByTestId("hypothetical-regret");
      await expect(regret.locator("strong")).toHaveCount(0);
      if (mode === "forbidden" || mode === "timeout") {
        const warning = mode === "forbidden" ? "Urgency denied" : "The service could not be reached";
        await expect(page.getByRole("alert").filter({ hasText: warning })).toBeVisible();
      }
    } finally { release(); }
  });
}

for (const mode of ["loading", "forbidden", "empty", "pruned", "mismatched-source", "missing-chosen", "stale"] as const) {
  test(`current candidates ${mode}: historical assignment has no unsupported comparison`, async ({ page }) => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => { release = resolve; });
    await page.route(candidateUrl, async (route) => {
      if (mode === "loading") { await gate; await route.abort("failed"); return; }
      if (mode === "forbidden") { await route.fulfill({ status: 403, json: { detail: "Candidates denied" } }); return; }
      const data = structuredClone(candidateSet);
      if (mode === "empty") data.paths = [];
      if (mode === "pruned") data.pruned_path_count = 1;
      if (mode === "mismatched-source") data.snapshot_hash = "f".repeat(64);
      if (mode === "missing-chosen") data.paths = data.paths.filter((p) => p.id !== plan.plan.assignments[0].path_id);
      await route.fulfill({ json: data });
    });
    if (mode === "stale") await page.route(`**/api/v1/plans/${plan.id}`, (route) => route.fulfill({ json: { ...plan, state: "STALE" } }));
    try {
      await openConsole(page);
      await selectAssignment(page);
      await expect(explanation(page)).toContainText("comparison");
      await expect(explanation(page)).toContainText("Assigned-path cutoff unverified");
      await expect(explanation(page)).not.toContainText("Current candidate path cutoff");
      await expect(explanation(page)).not.toContainText("On its best available flight");
      await expect(explanation(page)).not.toContainText("this is the last option");
      await expect(explanation(page)).not.toContainText("shared capacity was given");
      await expect(explanation(page)).not.toContainText("other first-flight option(s)");
      if (mode === "forbidden") await expect(page.getByRole("alert").filter({ hasText: "Candidates denied" })).toBeVisible();
    } finally { release(); }
  });
}

test("canonical path cutoff and immediate microsecond sample support only a hypothetical delta", async ({ page }) => {
  const assignment = plan.plan.assignments[0];
  const chosen = candidateSet.paths.find((p) => p.id === assignment.path_id)!;
  const after = new Date(chosen.cutoff_at).toISOString().slice(0, -1) + "001Z";
  await page.route(candidateUrl, (route: Route) => route.fulfill({ json: candidateSet }));
  await page.route(urgencyUrl, (route: Route) => route.fulfill({ json: [{
    cargo_unit_id: assignment.cargo_unit_id, decision_at: after,
    delta_weighted_hours: 0, status: "COMPLIANT_PATH", last_cutoff_at: chosen.cutoff_at,
  }] }));
  await openConsole(page);
  const row = await selectAssignment(page);
  await expect(explanation(page)).toContainText("Current candidate path cutoff");
  await expect(explanation(page).locator("time")).toHaveAttribute("datetime", chosen.cutoff_at);
  await expect(row.locator("td").nth(3)).toHaveText("+0");
  await expect(row.locator("td").nth(4)).toHaveText("What-if: no added delay");
  // One explicit row sample cannot establish a complete aggregate regret.
  await expect(page.getByTestId("hypothetical-regret").locator("strong")).toHaveCount(0);
  await page.getByRole("button", { name: "繁體中文", exact: true }).click();
  await expect(row.locator("td").nth(4)).toHaveText("假設：無額外延誤");
});

test("shared-resource unassignment does not claim no individually compliant flight", async ({ page }) => {
  const assignment = plan.plan.assignments[0];
  const changed = structuredClone(plan);
  changed.plan.assignments = changed.plan.assignments.filter((a) => a.cargo_unit_id !== assignment.cargo_unit_id);
  changed.plan.unassigned.push({ cargo_unit_id: assignment.cargo_unit_id, reason_codes: ["SHARED_RESOURCE_TRADEOFF"], action: "ESCALATE" });
  await page.route(`**/api/v1/plans/${plan.id}`, (route) => route.fulfill({ json: changed }));
  await openConsole(page);
  await selectAssignment(page);
  await expect(explanation(page)).toContainText("shared-resource trade-off");
  await expect(explanation(page)).toContainText("does not mean no individually compliant path exists");
  await expect(explanation(page)).not.toContainText("No compliant flight within the horizon");
});
