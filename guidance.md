# CargoPulse — Implementation Guidance for the Next Coding AI

> **Document:** `guidance.md`  
> **Project:** CargoPulse — Captain Fable (E275), Cathay Hackathon final-stage application  
> **Canonical codebase:** https://github.com/alpiex1336-code/CargoPulse  
> **Purpose:** Implement the agreed **Protect + Recover optimisation upgrades and interactive analytics**, using the **already-selected CargoPulse UI design** with **minimal visual alteration**.  
> **Development standard:** A secure, maintainable, genuinely functioning web application for **reproducible synthetic decision-support evaluation**. Not a Streamlit demo, not static mock-ups, and not a claim of airline deployment or operational clearance.  
> **Status at drafting (2026-11-14):** Previously inspected `main` at `5a8b523e644cc85a4eb15a639860676bc283acb3`; its completed GitHub Actions run `43586623772` passed. **Treat this as historical context, not proof of the branch's status when you start.** Re-fetch `main`, record its exact SHA and run the baseline checks before editing.

---

## 0. START HERE — YOUR ROLE AND NON-NEGOTIABLE INSTRUCTIONS

You are the **lead senior engineer, optimisation researcher, UI integration engineer and verification owner** for the CargoPulse upgrade. Read this document completely, inspect the *current* repository, examine the approved UI reference and then implement the changes. Do not stop after writing another plan. Make actual code modifications, add tests, run the application and document verifiable results. Work incrementally, maintaining a buildable repository throughout.

### Highest-priority user requirements

1. **Keep the selected UI/UX design.** This is not a visual-redesign assignment. The reference image supplied alongside this file, `references/approved_ui_reference.png`, is the **authoritative visual direction**, and any additional previously approved page screenshots are secondary references. Retain the **dark espresso sidebar, ivory/cream backgrounds, restrained copper/brown accents, aviation photography and iconography where licensed, card treatments, typography hierarchy, layouts, page identity, existing navigation concepts and overall polished tone**. Changes are allowed only when necessary to replace static figures with real interactive visualisations, clarify data, improve accessibility/responsiveness or integrate genuine functionality. Do not replace the chosen appearance with generic blue/teal cards, a new design system, glassmorphism, neon gradients or an AI-dashboard aesthetic.
2. **Protect:** minimise avoidable offloads **as far as mathematically feasible**, rather than treating **5%** as the desired result. Support a *strictly below 5%* **configurable policy ceiling** when feasible, alongside maximisation of carried **chargeable cargo weight**. Let operators explore legitimate Pareto-efficient trade-offs: a small offload increase *may* allow higher chargeable carriage, but only show that relationship if the solver and synthetic input produce it. Never force the curve or return a forbidden point as compliant.
3. **Recover:** maximise the amount recoverable by each selected deadline and find the **earliest achievable completion time for 100% of the chosen cohort, when feasible**. Recovery rates must be indexed by time; earlier deadlines should not claim equal or greater coverage unless that is genuinely possible under the same snapshot and constraints. Preserve the distinction between proposed assignment, re-protection, scheduled departure and actual arrival. An assigned route is **not** real-world completed recovery.
4. **Advanced interactive graphs:** charts must be data-driven and moveable/inspectable (hover, zoom, pan/brush where appropriate, keyboard selection, accessible data tables), with linked highlighting of ULD/AWB/flight, route, cutoff and constraint explanations. The sophistication must come from meaningful engineering information, not decorative animation.
5. **Reproducible simulation, never invented outputs:** no real Cathay data or test is required. Engineering performance can be demonstrated on **clearly identified synthetic scenarios**, and those scenarios may be deliberately designed to be feasible or stress-constrained. However **never hardcode metrics, fabricate solver outcomes, silently alter denominators or claim that a target is reached when it is not**. The exact numerical results must be computed and repeatable, with source seed, policy and solver version recorded.
6. **Better technical alternatives are welcome, but conditional.** You are authorised to replace a component, algorithm, library or architecture *only when you can explain a concrete superiority, prove behavioural compatibility, verify security/data integrity and pass full regression tests.* Preserve stable code by default. Avoid speculative rewrites and unnecessary dependencies. See Section 15 for the replacement protocol.
7. **Preserve all working repository features.** Do not weaken role-based authorisation, OIDC/session boundaries, audit logging, immutable snapshots, independent plan validation, fail-closed route constraints, solver budgets, source/provenance contracts or CI/release requirements. Do not enable airline write-back. Do not silently open Protect's development-only endpoint in a production environment.

### Meaning of “complete”

Completion is **working implementation + passing automated tests + responsive screenshots that match the approved visual language + independently validated solver output + clear release evidence**. A visually compelling homepage alone, or a fabricated 3%/100% graph, is a failed task.

---

## 1. REPOSITORY AND SOURCE-OF-TRUTH RULES

### 1.1 Repositories

- **Only primary repository:** `https://github.com/alpiex1336-code/CargoPulse`.
- The other historical repository, `jophyyung/cargopulse-2`, was checked against a previous feature revision and contained no unique Protect/Recover files. **Do not merge it wholesale or revert the primary repo to that older snapshot.**
- Inspect all recent changes and the current CI status before editing. The historical failing `pruned_path_count` Playwright assertion was addressed by the later commit mentioned above; don't assume it is still broken. Preserve regression coverage around candidate pruning.
- Create a focused working branch, for example `feature/protect-recover-interactive-v2`. Do not force-push, delete branches, reset other users' commits, rewrite deployment secrets or merge unreviewed changes.
- If development is already in progress, reconcile against the current branch and avoid overwriting teammates' work.

### 1.2 Read these existing repository files before implementation

The exact current paths may evolve; locate replacements if renamed.

| Concern | Source to inspect | Why |
|---|---|---|
| Existing UX and theme | `apps/web/src/app/globals.css`; `apps/web/src/components/shell.tsx` | Preserve navigation, existing design tokens, session-sensitive rendering and responsiveness. |
| Protect UI | `apps/web/src/components/protect.tsx`; `apps/web/src/app/(console)/protect/page.tsx` | Currently a development-only aggregate synthetic sandbox. |
| Recover UI | `apps/web/src/components/operations.tsx`, `scenario.tsx`, `plan.tsx`, `dispatch.tsx`, `charts.tsx`, `urgency.tsx` | Preserve actual Recover workflow and explanation safeguards. |
| Protect optimisation | `services/worker/cargopulse_protect/planner.py` | Currently seeded, aggregate-weight/volume, two-stage HiGHS AWB selection. |
| Recover optimisation | `services/worker/cargopulse_optimizer/solver.py`, `candidates.py`, `benchmark.py` | Existing feasibility-first whole-ULD MILP, candidate enumeration, 48h metrics and urgency what-if. |
| Independent safety checks | `services/worker/cargopulse_validation/` | Not to be bypassed or replaced with UI checks. |
| API and workers | `services/api/cargopulse_api/main.py`, `worker.py`, `domain.py`, `security.py` | Existing jobs, scenario ingestion, access control, audit and resource budgets. |
| Contracts | `packages/contracts/python/cargopulse_contracts/models.py`, `packages/contracts/openapi.json`, `packages/contracts/generated/api.ts` | Ensure compatibility and generated type synchronisation. |
| Synthetic data | `packages/domain_fixtures/generator.py`; `tests/optimizer/` | Deterministic fixtures, limitations and comparable baselines. |
| Product scope | `specs/07_RECOVER_ENGINE.md`, `specs/08_PROTECT_ENGINE.md`, `specs/10_UX_AND_DESIGN.md`, `specs/16_METRIC_SPEC_AND_REPORTING.md` | Existing domain and metrics principles. |
| Release and operations | `RELEASE_REPORT.md`, `TEST_REPORT.md`, `SECURITY_REVIEW.md`, `docs/RUNNING.md`, `ops/02_RELEASE_GATES.md`, `.github/workflows/verify.yml` | Preserve engineering/evidence requirements. |

### 1.3 Visual-source hierarchy — VERY IMPORTANT

1. `references/approved_ui_reference.png` in the supplied handoff package: **fixed visual direction**. It shows the nine-screen CargoPulse style selected by the product owner (Dashboard, Module Selection, Protect Input, Recover Input, Solution Details, Analytics and Operations). Treat it as **design intent**, not as a product-data truth or a ready-to-deploy screenshot.
2. Any additional page-level mock-ups *explicitly approved by the product owner*, if available.
3. Existing functioning application's workflows, route structure, accessibility and role-specific elements. Where the image and source disagree, **preserve functional/security semantics while matching the approved visual treatment**.
4. This guidance document for new interaction requirements.

**Do not copy literal placeholder records, operating percentages, aircraft data, sign-in addresses or approval claims from generated pictures into the product.** Replace all illustration-only facts with actual results from the solver or clearly labelled synthetic seed cases. Do not imply official Cathay endorsement or use protected brand photography without a suitable licence.

### 1.4 Baseline first

At startup:

```bash
git status --short
git branch --show-current
git rev-parse HEAD
git log -8 --oneline
# Inspect .github/workflows/verify.yml and docs/RUNNING.md first.
```

Use the project's **locked versions**, proper local PostgreSQL/Redis and existing container/migration workflow. Do not run destructive cleanup on user data or unowned Docker volumes. The historical verification commands are:

```bash
uv run pytest
uv run ruff check services packages scripts tests
npm run typecheck
npm run build
make contracts
npm run e2e
```

Confirm exact current scripts and environment prerequisites first. Capture baseline results; explicitly identify any *pre-existing* failure, and do not mask it by skipping tests.

---

## 2. PRODUCT VISION AND ALLOWED SCOPE

CargoPulse is a two-part decision-support tool built around safe air-cargo allocation under limited capacity.

**Protect — PREVENT:** Optimise outbound acceptance/load assignment **before departure**, reducing avoidable AWB offloading while carrying high-value cargo within genuine hard constraints.

**Recover — RESPOND:** For affected whole ULDs after cancellation, offload or connection loss, evaluate verified network alternatives, minimise time to re-protect or complete the selected recovery milestone and explain every unsolved or risky shipment.

**Shared platform:** Versioned input snapshots, policy-controlled solver execution, source provenance, scenario comparison, visual analytics, account/role boundaries, review/approval records and immutable audit evidence.

### In scope

- Redesign the *behaviour* of the chosen UI, without visually redesigning the chosen UI.
- Add configurable optimisation modes, deterministic synthetic scenario generation, Pareto/deadline sweeps, computed KPIs, per-point verification and highly interactive visualisations.
- Extend backend APIs, contracts, cache/job orchestration, persistence/evidence as required.
- Expand Protect from its current aggregate proof of functionality toward a deeper, independently tested synthetic load-planning engine **without pretending to certify aircraft loading**.
- Preserve and advance Recover's existing verified path enumeration and MILP workflow.
- High-quality accessibility, integration/security/performance tests and public synthetic-evaluation readiness where supported by the existing release gates.

### Not required or allowed without separate authorisation

- Real Cathay datasets, proprietary airline configuration, airline credentials or production connectivity.
- Actual flight loading clearance, booking modification, dispatch orders or any external operational writes.
- Replacing all pages, colours or navigation with a new UI aesthetic.
- Making up an under-5% rate or guaranteed 100% outcome for an infeasible scenario.
- Claiming synthetic `PASS` means IATA/airline safety certification.
- Deleting older benchmark evidence because newer synthetic numbers are more impressive.

---

## 3. METRICS AND OPERATIONAL SEMANTICS — FREEZE THESE BEFORE CODING

These metrics must be consistent across optimiser, API, UI, tests, exports and audit.

### 3.1 Protect metrics

- `booked_awb_count`: **distinct booked AWBs in the explicitly fixed scenario cohort**. Do not substitute ULD counts or shipped pieces.
- `offloaded_awb_count`: distinct AWBs not carried under the scenario's declared *full vs partial AWB handling rule*; show partial offload separately if splits are supported.
- `offload_awb_rate = offloaded_awb_count / booked_awb_count`. If denominator is zero, show `UNDEFINED`, not `0%`.
- `carried_chargeable_kg`: sum of authorised tariff/mode chargeable weights for carried AWBs/pieces. The current 167 kg/m³ conversion is a synthetic tariff assumption, **not aircraft mass** and must be versioned/configured.
- `actual_loaded_mass_kg`, `volume_m3`, `position_capacity`, `ULD_count`, `guaranteed_service_breach_count`, `constraint_violations`, `solver_status` and `scenario_hash` must also be available.
- **Strict under-5%** means `offloaded_awb_count / booked_awb_count < 0.05` with exact integer/rational arithmetic. **5.00% is not below 5%.** For 1,000 booked AWBs, at most 49 offloaded qualifies. A target below 5% is not automatically achievable.
- Original 11.28%, 6.2%, +1.2% and 5% figures remain separately labelled *historical team-simulation reference claims*. They are not measured outcomes from this new engine.

### 3.2 Recover metrics and milestone definitions

Use a fixed, clearly identified affected cohort and report **both all-affected and initially eligible denominators**, never mixing them.

- `affected_uld_count`: all distinct physically affected ULDs in the scenario.
- `eligible_uld_count`: ULDs with at least one compliant path under the *declared initial snapshot and scope*. Eligibility may change as source/capacity changes; freeze cohort for cross-deadline comparisons.
- `proposed_departure_coverage_by_deadline(H)`: number of affected/eligible ULDs assigned to compliant flight paths whose **first proposed departure** occurs by deadline `H`, divided by the declared denominator. This is not actual carriage or delivery.
- `proposed_arrival_coverage_by_deadline(H)`: ULDs whose proposed **last-leg arrival** is by deadline `H` divided by the declared denominator; useful as a separate completion measure.
- `reprotected` means a **proposed/approved** protection milestone only when its exact approval semantics are met; without airline confirmation, use wording such as **"proposed protected capacity"** instead of "actually recovered".
- `earliest_100_percent_deadline`: minimum deadline with an independently validated plan covering **100% of the declared cohort** for the chosen milestone. Return `NOT_FEASIBLE_WITHIN_HORIZON` when unavailable; don't invent a completion time.
- `weighted_delay_hours`: time-weighted lateness with versioned policy weights and stated aggregation method. Keep unassigned/escalated counts visible.
- Recover's historic **87.3% by 48h** is a historical scoped synthetic reference; do not turn it into a fixed UI default or replace the legacy benchmark without a separate experiment.

### 3.3 Why both recovery curves are needed

Two curves can look similar but have different meanings:

1. **Fixed-plan cumulative curve:** hold one selected validated plan constant; count its proposed departures/arrivals by time. Must be non-decreasing, and at each time it describes **that exact plan**.
2. **Deadline-optimised potential frontier:** independently re-optimise each deadline `H` under identical scenario/policy/evidence and report the **best achievable** coverage by that deadline. These points may represent **different plans**. Label explicitly; don't present as one physically executed schedule.

Offer tabs or a toggle for these interpretations. Display the cohort, denominator, policy, provenance, sample size, time zone, cutoff rule, model version, feasibility scope and date/time of the snapshot alongside every metric/chart.

### 3.4 Display principles

- **No false precision.** The UI may round for readability, but the API/export must preserve exact counts and ratios; a rounded `99.9%` is not 100%.
- **No arbitrary benchmark uplift.** Compute both CargoPulse and transparent rule-based baselines on **identical input, eligibility and hard constraints**.
- **No synthetic-to-real conflation.** Persistent label: `SYNTHETIC EVALUATION · NOT CONNECTED · NO EXTERNAL WRITES`.
- **No overstated solver guarantee.** Pruned candidate paths, time limits and nonzero MIP gaps constrain what "optimal" means; show those limits.
- **No impossible claims.** If required capacity/route evidence is absent, report blocked/unknown or no compliant path; never turn unknown into success or zero risk.

---

## 4. PROTECT: OPTIMISATION SPECIFICATION

### 4.1 Current state to preserve

Existing `cargopulse_protect/planner.py` implements a deterministic synthetic flight with booked AWBs, an aggregate aircraft payload/volume capacity, guaranteed-booking handling, priority-fill baseline and a two-stage HiGHS binary MILP. The API `GET /api/v1/protect/sandbox` is currently **development-only** and stateless. Retain it or migrate it with backwards compatibility; do not advertise it as aircraft-load-control certification.

### 4.2 Required new modes

**Mode A — Minimum offloads:**

1. Apply all *verified hard constraints*; never trade away safety, DG, guaranteed booking obligations or legally required capacity constraints for a better percentage.
2. Minimise **count of offloaded distinct AWBs** in the declared cohort. Keep unavoidable offloads explicit.
3. Among solutions with the minimum count, prioritise signed service classes / obligations as configured, then maximise carried chargeable weight or approved revenue proxy, then minimise churn/handling within declared weights. Choose and document **lexicographic priority** so weights cannot accidentally override safety or commitments.

**Mode B — Maximum chargeable weight under offload ceiling:**

1. Apply the same hard constraints.
2. Add the policy cap `offload_awb_rate < cap` (default **strict <5%**, user-configurable for *synthetic scenario experiments*).
3. Maximise chargeable weight; return explicit status if no plan can meet the cap.
4. Report both `minimum_possible_offload_rate` and `maximum_carried_chargeable_kg_under_cap`. Distinguish a percentage policy threshold from physical feasibility.

**Mode C — Pareto frontier:**

1. Enumerate distinct offload-count budgets / epsilon-constraints and maximise chargeable weight at each limit. Compute **nondominated, independently validated** points and retain plan IDs/assignment diffs for inspection.
2. Show the lowest-offload point, the best weight point under the cap and optional additional trade-off points including **infeasible/not-compliant** ones, clearly marked.
3. Explain if two objectives align and there is **no material trade-off**. Do not fabricate an upward curve. Sometimes carrying *fewer* AWBs improves chargeable weight because denser/more valuable shipments replace lighter ones; sometimes it does not.
4. A user dragging a frontier point changes the selected **stored solver result**, the assignment table and the constraints inspector. It must not merely interpolate KPI labels between discrete feasible solutions.

### 4.3 Extend constraints safely

- Continue respecting independent mass and volume envelopes, guaranteed shipments and priority policies.
- Where supported by **explicit synthetic input**, extend to ULD compatibility, approved position/slot envelopes, contour, count/stack limits, handling windows, hazardous-goods eligibility, cold-chain and declared required services. Ensure physical mass includes packaging/tare and that chargeable kg is not structural mass.
- Do **not** claim weight and balance, DG segregation or certified packing if only aggregate kg/m³ constraints are known. Mark that planning mode `AGGREGATE_SYNTHETIC_ONLY` or another accurate scope. Missing mandatory compatibility data must fail closed or force a narrower scope with visible restrictions.
- Handle zero capacity, excessive demand, oversized items, guaranteed-item conflicts, partial AWBs, frozen commitments, stale data and unbounded scenario requests with explicit statuses.
- Keep a **separate independent validator** that checks the chosen assignment without trusting the optimisation model's own constraint builder.

### 4.4 Protect user interaction

Visual page: **approved Protect input-and-aircraft-load-view design**. Preserve its sidebar, step sequence, aircraft/load area, summary cards, tables, inputs and action button appearance.

Enhancements must be fitted **inside those existing areas**:

- Adjustable demand pressure / residual cargo space / synthetic aircraft envelope / priority mix / optional policy ceiling.
- `Run optimisation` performs a real bounded computation (sync if small, async job if necessary), with progress/solve status and cancellation.
- Show real **Offload vs Carried Chargeable Weight** frontier with hover, pan/zoom/reset and click/keyboard point selection.
- Interactive load/ULD schematic highlights exactly which AWBs or units move between strategies; no invented aircraft position visual when the physical layout isn't represented in the model.
- Baseline comparison is matched and includes exact offloaded AWBs, carried chargeable kg, real kg, volume, guaranteed-item breaches, independent validation result and solver time.
- Show binding constraints, omitted/unfit shipments, reasons and alternatives. User can switch between minimum-offload and maximum-chargeable-under-cap solutions.
- Affected cargo exported to Recover must be **a new declared scenario/snapshot**, not an unrecorded live transfer or automatic external booking change.

### 4.5 Protect acceptance conditions

- In a deliberately feasible synthetic scenario with a rate under 5%, computed results remain under the cap and independent validation passes.
- In a deliberately infeasible under-5% scenario, the API/UI states `CAP_INFEASIBLE` (or equivalent) with the minimum achievable rate; no fake pass.
- The default recommendation has the smallest offload count within its declared feasible search scope.
- Every frontier point is a real recomputable solver result and exactly matches its visible AWB/ULD selection; no duplicate, dominated or unvalidated point is presented as an optimum.
- No safety/obligation/permission is bypassed to maximise chargeable weight.
- Re-running the same synthetic seed/policy/solver version is deterministic within defined tolerances; all outputs record provenance.

---

## 5. RECOVER: TIME-TO-COMPLETION SPECIFICATION

### 5.1 Current state to preserve

Existing recovery engine has verified whole-ULD route candidates, hard-gate A–H checks, resource capacities, handling windows, a two-stage HiGHS MILP, matched rule-based alternatives, independent validation, approved-plan review, audit and time-risk illustrations. Its 48-hour metrics are **plan proposals on eligible/all affected cohorts**; it is not an airline operational execution engine. Keep these features functioning.

### 5.2 Required new modes

**Mode A — Earliest complete feasible recovery:**

- Choose exact milestone: **proposed first departure** or **proposed last-leg arrival**. Do not silently equate these.
- For a declared fixed cohort, compute the earliest time `T*` such that **all cohort ULDs** have compliant assignments satisfying shared flight/position/handling capacity, source validity and hard restrictions. This can be done through feasibility-at-deadline search over actual departure/arrival events (or a mathematically equivalent bounded makespan MILP).
- Once 100% feasibility is proven, optimise secondary total weighted delay, handling costs and plan stability *without sacrificing earliest completion or hard obligations*.
- If no all-cohort solution exists within the configured horizon, return **maximum reachable coverage**, remaining ULDs with exact reason codes, a feasible upper bound on completion and `100% not achievable within horizon` rather than guessing a time.

**Mode B — Coverage by chosen deadline:**

- For a given `H`, maximise independently validated covered ULD count (or a separately selectable policy-weighted coverage metric, **not silently substituted for the count**).
- With coverage fixed, minimise weighted delay/handling/replanning churn and disclose unassigned/escalated ULDs.
- Solve the deadline across **actual flight events** and generate a visible step curve, not a cosmetically smoothed graph. A shorter deadline may have only slightly lower coverage in a well-designed synthetic case, but that shape must emerge from modelled capacity/timetables.

**Mode C — Deadline sweep / scenario comparison:**

- Evaluate an approved finite grid of deadlines: e.g. `0, 2, 4, 6, 8, 12, 16, 20, 24, 36, 48` hours, plus relevant departure/cutoff events when bounded. Include an overall horizon longer than 48h when the user chooses it.
- For each deadline, record chosen plan (or validated best incumbent), covered count, completion type, fallback count, weighted delay, solver status/gap/time, candidate-pruning count and independent validator outcome.
- For an unchanged snapshot/policy and nested deadline scopes, optimal **maximum possible coverage** cannot decrease as the deadline increases. A **fixed plan's cumulative coverage** likewise cannot decrease. Tests must enforce this whenever preconditions genuinely hold.
- If the selected synthetic scenario reaches 100%, clearly mark the **first** deadline at which 100% becomes feasible (not merely 48h by tradition).

### 5.3 Important distinction: "100% recovered"

- The original system optimises **compliant proposed assignments**, not proof that aircraft departed, arrival occurred or cargo was delivered. Therefore a 100% *proposal coverage* label must say exactly that.
- Include distinct statuses and counts: `NO_COMPLIANT_PATH`, `PROPOSED_ASSIGNMENT`, `VALIDATED_PLAN`, `IN_APP_APPROVED`, `CONFIRMED_BOOKING` (only with separate authorised evidence), `DEPARTED` and `ARRIVED` (only with actual verified event feeds). In the synthetic standalone app, never fabricate later operational milestones as live facts.
- Show the all-affected rate and the eligible-only rate side by side when useful. If the affected cohort contains blocked ULDs, show that 100% affected is impossible without changing assumptions, adding capacity or explicit permissions.
- Source expiry, route prune limitations, flight cutoff, DG, cold chain, customs, ULD fit and handling cannot be ignored for the sake of a 100% chart.

### 5.4 Recover UI interaction

Visual page: **approved Recover workflow and Solution Details design**. Keep the existing flight/cargo forms, page sequence, dark sidebar, cream surfaces, brown buttons and KPI grid.

Enhance with:

- A selectable **time-to-coverage step chart**; drag along time and display exact covered/remaining ULDs, eligibility definition, deadline and confidence/feasibility status.
- Toggle **fixed-plan cumulative coverage** vs **per-deadline best feasible**. This must change the data source/semantics, not just the legend.
- Map/network view of actual synthetic route nodes and transfer possibilities with linked selection; only show routes the model knows. No invented airline route endorsement.
- ULD timeline (Gantt-like) for proposed movement, departure and arrival with cutoff marks and remaining unassigned cargo.
- Advanced candidate inspector showing selected cargo, rationale, compliant alternatives, bottleneck constraints, urgency cliffs and why another ULD was displaced.
- Clear status differentiation for unknown/stale/blocked candidates and **hypothetical** held-evidence risk replay.
- Distinct plan states, human review and explicit evidence/approval. No "100% delivered" badge from an unapproved optimiser proposal.

### 5.5 Recover acceptance conditions

- An intentionally feasible synthetic network can reach **100% of the declared cohort** within a computed deadline; the earliest deadline is verified by finding the previous eligible event/time infeasible for full coverage.
- In a capacity-constrained network, a shorter deadline produces lower coverage when modelled constraints warrant it; the exact figures are computed, never plotted by formula alone.
- In a network with truly unrecoverable units, 100% is reported unattainable until assumptions or resources change.
- Every plan for every time point is independently validated against all original hard gates; equal capacity constraints and source provenance are used for policy comparisons.
- No plan is presented as globally optimal when path pruning, solver timeout or incompleteness invalidates that guarantee.
- Wrong/missing/expired route evidence never becomes approval or a zero-risk fallback.

---

## 6. SYNTHETIC SCENARIO LABORATORY

The user does **not** require actual airline data. This is a strength for safe evaluation, but only if examples are generated transparently and analysed honestly.

### 6.1 Reproducible scenario profiles

Implement named profiles under explicit versioning:

1. `BALANCED_FEASIBLE`: enough compliant capacity and routes to eventually cover every affected ULD; designed to expose a meaningful recovery-time frontier and Protect trade-offs.
2. `CAPACITY_PRESSURE`: near-saturation demand; offload ceiling may be tight or infeasible, recovery may be delayed.
3. `CONNECTION_SHOCK`: reduced transfer windows, missed cutoffs and limited alternate legs.
4. `DG_COLD_CHAIN_RESTRICTED`: eligibility limitations; hard gate blocks cannot be overridden.
5. `MISSING_EVIDENCE`: stale/unknown constraints; fail-closed outcomes.
6. `ADVERSARIAL_EDGE_CASES`: zero routes, oversized shipment, contradictory commitments, insufficient handling resources, duplicate identifiers and extreme parameter values.

For each profile, capture generator version, seed, input schema, physical capacity assumptions, initial booking size, route graph, service distribution and explicit explanation of why a profile is feasible or infeasible. Scenario edits must create a new immutable version or analysis run; do not mutate prior approved evidence.

### 6.2 How to demonstrate better-looking results legitimately

A synthetic generator may contain spare permitted capacity or a well-connected network so optimisation genuinely improves baseline allocation and reaches high coverage quickly. This is acceptable **when transparently documented** as an illustrative scenario, rather than evidence of live airline outcomes. Do not cherry-pick only favourable seeds; include balanced, stressed and infeasible profiles in tests and reports.

- Protect: You may construct a fixture where a baseline priority-fill rule offloads more AWBs than an optimiser, and where multiple nondominated weight/offload options lie below 5%. Prove these with solved assignments and counts.
- Recover: You may construct a feasible route network where 94%, 97%, then 100% coverage emerges at successive flight events. Those numbers are **examples of expected shape, not values to implement**. The solver may produce different values.
- If a proposed “dramatic” uplift requires relaxing hard safety restrictions, changing the baseline's constraints, conflating AWBs and ULDs or mislabelling proposed recovery as actual arrival, **reject it**.

### 6.3 Evidence requirements

Each completed simulation must be exportable with:

`analysis_id`, scenario ID/hash, profile/seed, baseline ID, policy ID/hash, solver name/version/settings, optimization objective, cohort/denominator, chosen metric/milestone, true numerator, exact percentage, objective/bound/gap, solve duration, validation results, pruned-candidate caveat, full selected assignment references and timestamps.

Store enough information to **recompute any chart point** and regenerate it later. Provide a CSV/JSON export and source table alongside interactive charts. For records containing sensitive data later, maintain existing access controls and privacy protections.

---

## 7. UI/UX DESIGN LOCK — NO RESTYLING

The owner already selected the visual design. Treat this work as **interactive enhancement of approved screens**, not exploration of fresh designs.

### 7.1 Visual checklist

- Retain **dark coffee/espresso sidebar**, restrained warm-brown active states and copper accents.
- Retain **warm ivory/cream main canvas**, white-to-warm-paper cards, gentle dividers, compact polished enterprise tables, existing corner radii and ample but efficient spacing.
- Retain original **CargoPulse branding and typography hierarchy**, page positions, tab style, icon style and screen identity as closely as responsive layout allows.
- Use **teal/green only for clearly labelled positive/verified semantics**, amber/orange for time pressure/review and red for blocking/safety/errors. Don't rely on colour alone; use readable labels and shapes.
- Use aviation imagery only in existing intended hero/module-selection places and only with rights to use it. **Do not place decorative full-width aircraft imagery behind dispatch tables or charts**, where it harms contrast or scan speed.
- Keep relevant names and content density: Dashboard, Protect, Recover, Scenarios, Analytics, Operations, Policies/Audit as conceptually shown, but don't delete existing Evidence, Integrations or Operator Guide features from the actual app.
- Don't copy the generated mockup's arbitrary flight numbers, dates, performance numbers or fictional logs as real data.
- Light UI motion is allowed (enter states, focus, chart point transitions) but honour `prefers-reduced-motion`, avoid gratuitous counters and never animate a false statistic.

### 7.2 Page-by-page implementation mapping

| Approved concept | Existing app / adaptation | Allowed dynamic enhancement |
|---|---|---|
| Dashboard / network overview | Existing shell and operations entry; add view only if meaningful computed data exists | Snapshot-filtered metrics and real-data trend; don't add a decorative KPI gallery. |
| Module selection | Existing navigation or a lightweight module landing view | Usability and discoverability; no route breakage. |
| Protect input + aircraft view | `protect.tsx`, `/protect` | Scenario controls, validated schematic, interactive frontier and selected-load diff. |
| Recover disruption input | `operations.tsx`, `scenario.tsx` | Validated input and time-horizon selection, bounded solve state, candidate routes. |
| Recover solution details | `plan.tsx`, `dispatch.tsx`, `charts.tsx`, `urgency.tsx` | Time-to-coverage step curve, linked ULD/flight inspection, explanation and risk. |
| Analytics / scenarios | Existing evidence, metrics, scenario pages; add clearly scoped views if needed | Cross-seed simulation study, matched baselines, scenario comparisons and tables. |
| Operations / audit history | Existing audit, evidence, policies | Search/filter/inspect, maintain full immutable audit meaning. |

When an approved visual concept does not correspond to a functional existing route, **do not create a fake functional screen**. Either implement the backed feature and new route safely, or keep the existing route structure and adapt the concept inside it. A future-only feature must be transparently labelled unavailable rather than silently rendered as a completed operation.

### 7.3 Interactive graph standards

- Prefer existing **React/Next.js + TypeScript** and existing chart infrastructure. Evaluate ECharts or an equivalent library if zoom/brush/linked exploration is clearly safer and more maintainable than extensive homegrown SVG. No library switch without the replacement protocol.
- Provide **real pointer/touch and keyboard interactions**: hover tooltip, click selection, draggable marker where supported, wheel/pinch or toolbar zoom, pan/brush range, reset view, accessible table fallback.
- Chart selection must update KPI cards, ULD/AWB table, plan ID, constraint panel and relevant flight/path highlight from **one shared state**. No disconnected labels or stale calculation.
- Use **step functions** for event-based recoveries; scatter/line with actual discrete non-dominated points for Protect. Include clear axes, units, baselines, target/constraint lines and exact counts. Avoid meaningless 3D charts or smooth interpolation that fabricates feasible states.
- Tooltips and exports must show original exact data, not merely rounded hover labels.
- Use virtualization/data aggregation where necessary for 1,200+ ULD scenarios; preserve full exports and accessibility.
- Test at mobile, tablet and desktop widths; responsive charts cannot hide critical operational status or approval requirements.
- The same design system must support **English and Traditional Chinese** without overflow, missing translations or inconsistent units.

### 7.4 Visual change-control checklist

Before and after each screen change, capture screenshot comparisons for the approved-reference regions: sidebar, topbar, page heading, cards, tables, buttons, charts and responsive behaviour. Explain every intentional difference. A new visual component is acceptable only if it fits the chosen design (e.g. a Pareto chart replacing a static graph). Do not introduce alternate themes or redesign the app from scratch.

---

## 8. ARCHITECTURE AND API PLAN

### 8.1 Preserve the current stack unless a proved replacement improves it

Continue Next.js/React/TypeScript frontend, Python/FastAPI backend, HiGHS optimisation, versioned contracts, PostgreSQL, Redis, background workers, Docker and existing security/integration patterns.

Proposed modular separation:

- `protect/`: base model, epsilon-constraint frontier, validation and baseline comparison.
- `recover/`: deadline feasibility, earliest complete milestone, coverage sweep and validated per-point plans.
- `analysis/`: bounded job execution, scenario/run metadata, historical comparisons, cache keys and evidence export.
- `contracts/`: discriminated request/result DTOs and typed statuses.
- `web/`: familiar pages and new linked interactive chart components.

Do not split into extra microservices unless proven necessary. Keep shared units, source version, error status and validation semantics consistent.

### 8.2 Suggested typed contracts (adapt to existing conventions)

**`SyntheticAnalysisRequest`**

```typescript
type SyntheticAnalysisRequest = {
  scenario_id: string;              // immutable scenario version
  mode: 'PROTECT_FRONTIER' | 'PROTECT_MIN_OFFLOAD'
      | 'PROTECT_MAX_WEIGHT_UNDER_CAP'
      | 'RECOVER_EARLIEST_COMPLETE' | 'RECOVER_DEADLINE_SWEEP';
  policy_version: string;
  seed?: number;                    // required for newly generated synthetic profiles
  profile_id?: string;
  recovery_milestone?: 'PROPOSED_FIRST_DEPARTURE' | 'PROPOSED_LAST_ARRIVAL';
  denominator_scope?: 'ALL_AFFECTED_ULD' | 'INITIAL_ELIGIBLE_ULD';
  recovery_deadlines_hours?: number[];
  offload_cap?: string;             // decimal string; strict upper bound, e.g. "0.05"
  max_solver_seconds?: number;      // server-enforced bound, not client-trusted
};
```

**`AnalysisResult`** (illustrative shape; generate real API types from canonical Python contracts):

```typescript
type AnalysisResult = {
  id: string;
  scenario_hash: string;
  policy_hash: string;
  generator_version: string;
  solver_version: string;
  evidence_tier: 'TEAM_SYNTHETIC_UNVERIFIED';
  objective: string;
  cohort: { kind: string; numerator: number; denominator: number };
  status: 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'INFEASIBLE' | 'FAILED';
  points: Array<{
    independent_validation: 'PASS' | 'FAIL';
    feasible: boolean;
    solver_status: string;
    optimality_scope: string;
    objective_value: string | null;
    assignment_ref: string | null;
    exact_metrics: Record<string, string | number | null>;
    constraint_findings: string[];
    pruned_paths: number;
  }>;
};
```

**Important:** Do not merely paste these example types into a second source of truth. Integrate with `cargopulse_contracts/models.py`, regenerate OpenAPI and TypeScript types using existing generators and use source-specific request/response objects if that is more robust.

### 8.3 API endpoints: proposals, not mandatory names

- `POST /api/v1/analysis/protect/frontiers` — request bounded frontier computation for an immutable synthetic scenario.
- `POST /api/v1/analysis/recover/deadline-sweeps` — request coverage/makespan computation.
- `GET /api/v1/analysis/{id}` — retrieve job/run status and metadata.
- `GET /api/v1/analysis/{id}/points` — typed validated solution points with pagination/filters.
- `GET /api/v1/analysis/{id}/points/{pointId}` — complete assignment evidence, reasons and policy/constraint references.
- `GET /api/v1/analysis/{id}/export` — versioned CSV/JSON evidence (PDF only if existing export remains safe).

Use existing authentication, tenant isolation, idempotency keys, CSRF protections and current job machinery; don't add conflicting endpoints merely to match this naming. Protect's historical sandbox remains development-only unless the published synthetic analysis boundary is explicitly threat-modelled, reviewed and tested independently. If a public viewer mode is added later, it must expose **no private operations**.

### 8.4 Safety and compute controls

- Enforce hard size limits on uploaded data, request dimensions, frontier points and deadlines.
- Enforce server-side solve time/memory/worker-concurrency budgets. Avoid blocking the web request on a sweep of many full MILP jobs.
- Cancel/expire stale jobs safely, retain immutable completed evidence, and report partial results with their proper statuses.
- Cache only when scenario hash, candidate set, policy version, solver version, milestone/denominator, profile seed and constraint options match. Never return cached results for a changed snapshot.
- Rerun independent validation before a result is eligible for user review; unresolved status remains an explicit error/escalation.
- Do not treat best-found incumbents as proven optimal. Capture model scope, MIP bound/gap and candidate-prune caveat accurately.

---

## 9. DEVELOPMENT ORDER AND INCREMENTAL EXECUTION PLAN

Work in vertical slices with buildable commits and evidence. One lead AI can own everything; parallel agents are optional only after contracts and tests are frozen.

### Phase 0 — Audit and freeze baseline

**Deliver:** repository SHA, baseline test report, current-route map, current screenshots, approved design comparison, contract inventory and a short engineering decision memo.

1. Inspect current main and any unmerged branches/PRs that affect these files.
2. Record current CI and reproduce tests, or describe environment-limited checks precisely.
3. Identify exact Protect/Recover limitations and reusable components.
4. Freeze visual reference: **no theme replacement**.
5. Create the feature branch and fix obviously pre-existing correctness blockers only if necessary to build upon them.

**Gate:** baseline is understood; untouched functionality can be smoke-tested.

### Phase 1 — Metrics and API contracts first

**Deliver:** canonical objective/denominator specification, versioned Python DTOs, generated OpenAPI/TS types, acceptance fixtures, contract tests and migration plan if persistence changes.

1. Define Protect strict cap, AWB count, actual mass/chargeable distinction, baseline matching.
2. Define Recover two milestones, fixed-plan versus deadline-optimal curves, all/eligible denominators, true 100% proof requirement.
3. Add explicit statuses for infeasibility, unproven optimality, pruning and missing evidence.
4. Decide bounded solver request/response APIs and cache/job behavior.
5. Preserve backward compatibility for existing scenario/plan/decision APIs.

**Gate:** contracts and tests agree before changing the UI. Existing client still builds.

### Phase 2 — Protect solver and evidence

**Deliver:** implemented lexicographic modes, nondominated frontier, genuine synthetic fixtures, persisted point references, independent validation, tests and performance measurements.

1. Implement minimum-offload solution.
2. Implement under-cap max-chargeable solution and exact strict cap arithmetic.
3. Implement Pareto/epsilon sweep over a bounded number of feasible budgets.
4. Expand verified synthetic constraints only where trustworthy inputs exist.
5. Add adversarial/infeasible and matched-baseline cases.
6. Profile and optimise if necessary; use changes justified by measurements.

**Gate:** all returned points pass independent checks, and impossible cap cases never get marked successful.

### Phase 3 — Recover time/coverage engine

**Deliver:** earliest-completion solving, deadline sweep, fixed-plan cumulative curve, clear unassigned reasons, matched baseline comparisons and tests.

1. Extend candidate/solver interfaces without changing route safety rules.
2. Build event-aligned deadlines and earliest-all-covered search with validated feasibility checks.
3. Implement deadline-scoped maximum-covered/count and declared secondary objectives.
4. Produce all-affected and eligible-only coverage and distinguish arrival from first departure.
5. Retain existing weighted delay/R-VaR visualisation and unknown/stale handling.
6. Check monotonicity, determinism, complete-proof and graceful timeout.

**Gate:** attainable 100% is proven, unattainable 100% remains explicitly impossible, and prior Recover scenarios still pass.

### Phase 4 — Existing UI dynamic integration

**Deliver:** screens visually consistent with the approved reference, live-from-solver interactive charts, keyboard and touch interactions, linked selection, accessible tables and responsive evidence screenshots.

1. Preserve sidebar, topbar, colours, spacing, page identity and visual components.
2. Convert existing **Protect** static/summary chart area into real frontier and detailed selection view.
3. Convert **Recover** timeline/recovery comparison into genuine completion-coverage views and maintain existing route/urgency analysis.
4. Implement shared selection and versioned drill-down into assignments/constraints.
5. Add loading, stale, infeasible, cancellation and unknown states; no fake KPI transitions.
6. If Analytics/Dashboard is extended, back it with persisted simulation results rather than placeholder monthly trends.
7. Test English/Traditional Chinese and accessibility.

**Gate:** screenshots match the selected aesthetic, charts are interactive and all displayed values reproduce API results.

### Phase 5 — Integration, hardening and acceptance

**Deliver:** green CI, release evidence, screenshots, browser traces, test manifests, synthetic benchmark data, performance/security reports and explicit remaining limitations.

1. Run complete test suite and deployment configuration checks.
2. Verify browser tests, independent validation, auth/tenant/CSRF/session, audit, migrations, backup/restore as applicable.
3. Run capacity stress, scenario/adversarial, solver-timeout, frontend responsiveness and large-cohort tests.
4. Verify all links, translations, charts, exports and old routes; don't strand existing integrations.
5. Update `README`, architecture notes, release reports and feature limitations; note synthetic-only scope.

**Gate:** no regression/critical security issue; any intentionally deferred requirement is clearly labelled incomplete. Never claim production acceptance without the actual release gate.

---

## 10. REQUIRED TEST MATRIX

### 10.1 Protect mathematical tests

- Offload count and rate use distinct booked AWBs; AWB ≠ ULD; partial AWBs handled explicitly.
- Offload strict `<5%` integer boundary: 49/1000 passes, 50/1000 fails.
- Lowest possible offloads under a verified small exact enumeration fixture equals reference optimum.
- Under-cap maximum chargeable weight matches brute-force optimum on small fixtures.
- Selected frontier solutions are feasible, nondominated and have persisted exact assignments.
- No curve-point KPI without matching solution evidence; unknown returns null/status, not zero.
- Guaranteed shipments/physical mass/ULD handling/safety and time windows retain correct constraints.
- Infeasible guaranteed obligation cannot be silently downgraded; fail/escalate explicitly.
- Capacity contraction triggers re-solve and stale previous outputs.
- Repeat run with same seed/policy is reproducible; baseline uses same input/gates.

### 10.2 Recover mathematical tests

- A fully feasible 3-ULD small network reaches 100% at a known **minimum** event deadline.
- At the previous eligible deadline, 100% is proven infeasible (or bounded with a clear inability to prove if time-limited).
- An insufficient-capacity network cannot report 100% all-affected.
- Denominators remain fixed in per-deadline comparisons; eligible-only and all-affected rates differ when appropriate.
- By-deadline maximum coverage is non-decreasing for same snapshot and nested deadline model; fixed-plan cumulative coverage non-decreasing.
- Earlier deadline can return lower coverage; no fake smooth line drawn through unavailable flight times.
- `PROPOSED_FIRST_DEPARTURE` and `PROPOSED_LAST_ARRIVAL` counts differ when flight duration crosses deadline.
- Solver timeout, candidate pruning, absent DG/customs evidence, stale approvals, frozen assignments and missed handling/cutoff all handled explicitly.
- New objectives do not break existing urgency delta, risk unknown states or independently verified plan review.
- All selected per-deadline plans pass independent solution validation.

### 10.3 UI and integration tests

- UI chart values exactly match API counts/denominators, including 100% exactness.
- Dragging/selecting a frontier point updates shipment table, KPI tiles, constraint panel and plan reference.
- Dragging/restricting a time horizon updates the correct metric mode; selected-plan view is not confused with re-optimised frontier.
- Zoom, pan, reset, keyboard focus, tooltip dismiss and table fallback function with reduced-motion preference.
- Screen layouts visually match the approved reference; nav and old workflows remain accessible at 375/768/1280/1440/1920px.
- English and Traditional Chinese translations fit without truncating hard-constraint status.
- Viewers cannot approve, retrieve other-tenant data or trigger unauthorised writes.
- Session expiry/offline/logout keeps private workspace hidden; no stale data flash.
- CSV/JSON/PDF exports contain scope, source, actual counts and validation status.
- Protect development-only endpoint remains unavailable in production unless a separately approved synthetic-visibility feature is added.
- E2E user flows for Protect and Recover are exercised against **running API + worker + database**, not mocked business logic.

### 10.4 Benchmark and performance tests

Report cold/warm compute time, median/p95/max, memory, candidate counts, feasible/optimal percentages, pruning fraction and failures for explicit scenario sizes and seeds (e.g. 50, 140, 400, 800 and 1,200 ULDs where the contract and hardware support them). These are **measurements to collect**, not performance promises. Bound very dense graphs to avoid runaway combinatorial enumeration. Screens should stay responsive while jobs run; use worker jobs, progress and cancellation where appropriate.

### 10.5 Security and release tests

Retain repository CI action, dependency scans, secrets/lint checks, types, API contract generation, actual database migration tests, threat-model review and boundary controls. All legacy security and acceptance tests must continue passing. Do not change policy thresholds, CI failure behavior or test fixture assertions merely to make a failed workflow green; fix actual assumptions or implementation and demonstrate the correction.

---

## 11. DESIGN-TO-CODE DELIVERY EXPECTATIONS

For each modified page, supply:

- Route URL and source component(s).
- Current screenshot and updated screenshot, clearly labelled with scenario/seed.
- A short explanation of what changed and why it remains faithful to the approved design.
- Available states: loading, success, partial/infeasible, blocked/unknown, failed, stale/expired and empty.
- Interactions tested: click/drag/keyboard/touch, language switch, zoom/pan, export and navigation.
- Backend/solver contract used for every KPI/chart field; no synthetic front-end-only curves.
- Accessible alternative table for each key chart; chart colour contrast and focus tested.
- Explicit UI text distinguishing `proposed`, `in-app-approved`, `actual` and `simulation-only`.

Keep approved design assets under the appropriate legal/licensing rules. Avoid using fake Cathay staff accounts, official logos, proprietary route approvals or identifiable real customers as default UI data.

---

## 12. MULTI-AGENT COLLABORATION — OPTIONAL, NOT MANDATORY

**Preferred execution:** a single competent lead coding AI, responsible for every integration decision. Use parallel agents *only* when they can operate with isolated worktrees, agreed DTOs, independent tests and unambiguous ownership.

If real collaboration provides an advantage:

- **Lead/integration owner:** baseline, contracts, branch management, code review, release evidence and final CI. Owns API contract/version changes.
- **Optimisation specialist:** Protect frontier and Recover deadline MILP with independent tests; no frontend styling changes.
- **UI interaction engineer:** integrates approved design with chart library, linked state, accessible data tables, English/TC; must not invent data or change API payloads unilaterally.
- **Independent QA reviewer:** challenges metrics/constraints, traces endpoints and UI values, runs regression/security/performance and rejects unsupported claims.

**Integration protocol:** Lead freezes API contracts first, agents work in non-overlapping files/branches or Git worktrees, changes pass their own focused tests, Lead merges one at a time, runs full suite and confirms both UI fidelity and solver evidence. Do not enable agents to overwrite the same `globals.css`, generated OpenAPI or database migration at once. No unreviewed force merges.

If collaboration overhead or tool support is weak, **one agent must implement phases sequentially**.

---

## 13. STATUS REPORTING AND DOCUMENTATION

At the beginning, report:

1. Exact current commit SHA, CI status and existing working features.
2. Files/modules to change, modules to preserve, locked UI reference.
3. Objective/metric definitions and initial chosen strategy.
4. Risks/ambiguities and mitigations (do not stall for routine design decisions).

At the end of each phase, report:

- Commits and file paths changed.
- Exact tests/commands run, pass/fail/skip counts and environment.
- Real sample outputs: seeded scenario, exact Protect numerator/denominator and weight; exact Recover per-deadline covered/affected counts, earliest complete deadline if proven, constraints/validation and solver timings.
- Before/after screenshots that demonstrate **style preservation**.
- Any regression or limitation, not hidden by narrative.
- Next workstream and remaining explicit blockers.

At final handoff, provide a concise `CHANGELOG`, technical `README`, versioned model assumptions/metrics, test and simulation reports, screenshots, deployment instructions and a truthful release status. Never say finished without evidence.

---

## 14. HIGH-RISK PITFALLS — DO NOT DO THESE

1. Repaint or rebuild the entire UI because the engineer prefers a different aesthetic.
2. Replace the selected layout with generic dashboard tiles or heavy decorative charts.
3. Display an invented `2.1% Protect` or `100% in 12h Recover` from static arrays while calling it a solver result.
4. Clamp offload KPI below 5% or round 99.9% up to 100%.
5. Silently use an eligible-only denominator to imply 100% of all affected ULDs.
6. Equate **chargeable weight** with actual structural mass, or **AWBs** with whole ULDs.
7. Use AI-generated aircraft/load geometry as proof of safe physical positions.
8. Remove or weaken DG/cold chain/ULD/position, source freshness, policy scope, session/audit or independent-validation checks.
9. Compare CargoPulse against a baseline with fewer permissions or more restrictions to inflate improvement.
10. Smooth a discrete recovery step curve into a fictional continuous operating result.
11. Treat `FEASIBLE`, `TIME_LIMIT`, `PRUNED` or `UNKNOWN` as proven `OPTIMAL`.
12. Send data or actions to an airline connector; this project is synthetic standalone unless separately authorised.
13. Change a shared contract without regenerating schemas/types and running the full suite.
14. Dismiss failing tests by deleting assertions, blanket mocking or raising thresholds without technical justification.
15. Assume a separate green historical fork is newer than the canonical repository.

---

## 15. AUTHORISED BETTER-ALTERNATIVE PROTOCOL

The user explicitly allows **completely replacing an individual component** with a demonstrably better option, **provided the new alternative does not destabilise the application or cause new errors**. Follow the mandatory sequence for any substantive replacement:

1. **Identify the weakness** of the original module with concrete evidence: poor runtime, incorrect objective, missing feature, inaccessible chart, brittle state handling or maintenance problem.
2. **Propose a specific alternative** and explain why it is materially better, and why simply extending current code would not be preferable.
3. **Inventory compatibility surface:** existing API routes/DTOs, authentication/session, audit, DB schema, cache, chart data contracts, CI scripts, locale text, accessibility and UI design tokens.
4. **Write equivalence and new-feature tests first**; record baseline outputs and benchmarks for representative cases. For solver replacement, compare feasible assignments/objective values on shared small exact fixtures and stress cases.
5. **Implement behind an adapter or feature flag** when practical; keep rollback path. Do not introduce silent data migrations or remove old capability until verified.
6. **Run focused, integration, full regression, security and performance tests**. Validate screenshots against the approved UI and inspect generated JS bundle/runtime impact for chart libraries.
7. **Check backward compatibility and rollback**, including existing persisted scenarios, previous plan evidence and immutable audit records.
8. **Record ADR**: before/after, superiority, risks, tests, observed performance, migration/rollback and reviewer conclusion. If it fails any critical check, revert or fix before continuing.

**Decision policy:** Do not rewrite a stable component merely because a different technology is fashionable. Replacing React, FastAPI, Postgres or HiGHS requires extraordinary and proven benefit, not preference. UI design replacement is **not authorised**; only small, approved visual adaptations needed for interactivity are in scope.

---

## 16. EXPLICIT ACCEPTANCE / DEFINITION OF DONE

The task is complete only when **all** the following conditions have verifiable evidence:

- [ ] Existing `main` was inspected and a safe baseline established; no team work overwritten.
- [ ] **Approved UI style preserved** across updated routes, with before/after screenshots and accessibility checks.
- [ ] Protect minimum-offload, under-cap max-chargeable and frontier modes implemented as genuine independently checked solver runs.
- [ ] Strict below-5% threshold is treated as a feasible policy constraint; impossible cases show failure, not a fake result.
- [ ] Protect decisions/physical assumptions and AWB vs ULD, actual vs chargeable weight boundaries are explicit and correctly validated.
- [ ] Recover earliest feasible full-coverage deadline and coverage-vs-time sweep implemented with separate departure/arrival milestone semantics.
- [ ] 100% is claimed **only when exact fixed-cohort numerator equals denominator and all assignments independently validate**; no impossible scenario hidden.
- [ ] Every frontier/curve point is reproducible, uniquely identified, properly scoped and links to real solution/constraint evidence.
- [ ] Advanced charts respond to zoom/pan/drag/keyboard and update linked tables/plan explanations accurately.
- [ ] Existing Recover, Protect sandbox, authentication, policies, audit, validation, safety boundaries and exports do not regress.
- [ ] All applicable Python, TypeScript, browser, integration, migration, security and solver tests pass without invented skips.
- [ ] Synthetic feasible, stressed, infeasible and missing-evidence profiles are covered; results export with provenance.
- [ ] UI remains accessible and usable in Traditional Chinese, English, desktop and mobile/tablet widths.
- [ ] Build/deployment instructions, ADRs, truthful release report, screenshot evidence and measured benchmark outputs are delivered.

### Final operator-facing message

CargoPulse should visibly demonstrate how its algorithms **reduce avoidable offloads while balancing carried cargo** and **recover affected cargo as quickly and completely as feasible**, using a polished aviation-specific UI, sophisticated linked graphs and repeatable synthetic evidence. It must remain honest about safety, computational limits, source assumptions and operational authority.

---

## 17. COPY-PASTE INITIAL PROMPT FOR THE WORKING AI

> You are the lead engineer for CargoPulse in `https://github.com/alpiex1336-code/CargoPulse`. Follow `guidance.md` fully. Inspect the current repository, check its exact HEAD/CI and run baseline tests before making changes. The visual design in `references/approved_ui_reference.png` is already selected and **must not be redesigned**: preserve its espresso sidebar, ivory canvas, copper accents, typography, cards, layout and page flow; change only what is needed to make approved figures dynamic, interactive and correct. Implement genuine solver-backed Protect minimum-offload + maximum-chargeable-weight frontier with strict below-5% policy evaluation, and Recover earliest-feasible-100%-coverage + deadline sweep using explicit milestone/cohort definitions. Preserve all hard feasibility gates, independent validation, auth/session, audit and read-only/no airline-write boundaries. Every result must be computed from reproducible synthetic scenarios, not fixed marketing statistics. You may replace an individual technical component only after demonstrating a better alternative, compatibility, green regression tests and a rollback route; do not replace the approved design. Implement in phased buildable commits, run all relevant tests and deliver screenshots, exact metrics/denominators, evidence exports and truthful release status. Do not stop at planning or a mock-up.

**End of guidance.**
