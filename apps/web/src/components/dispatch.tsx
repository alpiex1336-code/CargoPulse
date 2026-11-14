"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { Model, Plan, Scenario } from "@/lib/types";
import { FlightTimeline, PolicyComparison, policyLabel } from "./charts";
import { useLocale } from "./locale";
import { ErrorNotice, Loading, Time, useResource } from "./ui";

type Row = {
  id: string;
  unit: Model<"CargoUnit">;
  assignment?: Model<"Assignment">;
  unassigned?: Model<"Unassigned">;
  flight?: Model<"FlightCapacity">;
  path?: Model<"CandidatePath">;
  rvar: number | null | undefined; // undefined = unknown; null = no path in the held-evidence what-if
  status: "ESCALATE" | "LOADING" | "ERROR" | "UNKNOWN" | "PATHS_LOST" | "DELAY_RISES" | "ZERO_DELTA";
};

const fmt = (n: number, digits = 1) =>
  n.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: 0 });

// Preserve the backend's microsecond boundary probes; Date.parse alone truncates them.
const micros = (iso: string) => Date.parse(iso) * 1000 + Number((iso.match(/\.(\d+)/)?.[1] || "").padEnd(6, "0").slice(3, 6));

export function DispatchConsole({ id }: { id: string }) {
  const { t } = useLocale();
  const plan = useResource<Plan>(`/plans/${encodeURIComponent(id)}`);
  const alternatives = useResource<Model<"PlanList">>(`/plans/${encodeURIComponent(id)}/alternatives`);
  const sid = plan.data?.scenario_id;
  const scenario = useResource<Scenario>(sid ? `/scenarios/${sid}` : null);
  // Held-evidence replay is hypothetical, never evidence of current operational validity.
  const urgency = useResource<Model<"UrgencyPoint">[]>(sid ? `/scenarios/${sid}/urgency?evidence=hold` : null);
  const candidates = useResource<Model<"CandidateSet">>(sid ? `/scenarios/${sid}/candidates` : null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    // Revoke comparisons when source/path validity expires while this view stays open.
    const boundaries = [scenario.data?.snapshot.valid_until, ...(candidates.data?.paths.map((p) => p.cutoff_at) || [])]
      .filter((value): value is string => !!value).map(Date.parse);
    let timer: ReturnType<typeof setTimeout>;
    const update = () => {
      const currentTime = Date.now();
      setNow(currentTime);
      const next = Math.min(...boundaries.filter((time) => time > currentTime));
      if (Number.isFinite(next)) timer = setTimeout(update, Math.min(next - currentTime + 1, 2_147_483_647));
    };
    update();
    return () => clearTimeout(timer);
  }, [scenario.data, candidates.data]);
  const [selected, setSelected] = useState<string>();
  const [all, setAll] = useState(false);

  if (plan.loading || (sid && scenario.loading)) return <Loading />;
  if (!plan.data || !scenario.data)
    return <ErrorNotice error={plan.error || scenario.error} />;
  const record = plan.data;
  const snap = scenario.data.snapshot;
  const asOf = Date.parse(snap.as_of);
  const flights = new Map(snap.flights.map((f) => [f.id, f]));
  const units = new Map(snap.cargo_units.map((u) => [u.id, u]));
  const sameSource = scenario.data.snapshot_hash === record.plan.snapshot_hash
    && scenario.data.policy_hash === record.plan.policy_hash
    && scenario.data.version === record.scenario_version;
  const candidatesMatch = sameSource && candidates.data?.snapshot_hash === record.plan.snapshot_hash
    && candidates.data?.policy_hash === record.plan.policy_hash;
  const candidatePaths = candidatesMatch ? candidates.data!.paths : [];
  const currentCandidates = candidatesMatch && !candidates.loading && !candidates.error
    && scenario.data.current && Date.parse(snap.valid_until) > now && record.state !== "STALE" && record.state !== "QUARANTINED"
    && candidates.data!.pruned_path_count === 0
    && !candidates.data!.quality_issues.some((issue) => issue.blocking);
  const points = sameSource && !urgency.error && !urgency.loading ? urgency.data || [] : [];
  const pointsByUnit = new Map<string, Model<"UrgencyPoint">[]>();
  for (const p of points) pointsByUnit.set(p.cargo_unit_id, [...(pointsByUnit.get(p.cargo_unit_id) || []), p]);
  const h = (iso: string) => (Date.parse(iso) - asOf) / 3_600_000;

  // Only an explicit sample immediately after the canonical path cutoff supports a delta.
  // A missing sample must not become zero or borrow a later, unrelated cutoff cliff.
  const rvarAfter = (unitId: string, cutoff: string) => {
    const boundary = micros(cutoff);
    const after = (pointsByUnit.get(unitId) || []).find((p) => {
      const elapsed = micros(p.decision_at) - boundary;
      return elapsed > 0 && elapsed <= 1000;
    });
    if (!after) return undefined;
    if (after.status === "NO_COMPLIANT_PATH" && after.delta_weighted_hours === null) return null;
    const delta = Number(after.delta_weighted_hours);
    return after.status === "COMPLIANT_PATH" && after.delta_weighted_hours !== null
      && Number.isFinite(delta) && delta >= 0 ? delta : undefined;
  };
  const rows: Row[] = [
    ...record.plan.assignments.map((a) => {
      const unit = units.get(a.cargo_unit_id)!;
      const flight = flights.get(a.legs[0]?.flight_id ?? "");
      const path = currentCandidates ? candidatePaths.find((p) => p.id === a.path_id
        && p.cargo_unit_id === a.cargo_unit_id && JSON.stringify(p.legs) === JSON.stringify(a.legs)
        && Date.parse(p.cutoff_at) > now) : undefined;
      const rvar = path ? rvarAfter(a.cargo_unit_id, path.cutoff_at) : undefined;
      const status: Row["status"] = urgency.error ? "ERROR" : urgency.loading ? "LOADING"
        : rvar === undefined ? "UNKNOWN" : rvar === null ? "PATHS_LOST"
        : rvar > 0 ? "DELAY_RISES" : "ZERO_DELTA";
      return { id: a.cargo_unit_id, unit, assignment: a, flight, path, rvar, status };
    }),
    ...record.plan.unassigned.map((u) => ({
      id: u.cargo_unit_id,
      unit: units.get(u.cargo_unit_id)!,
      unassigned: u,
      rvar: undefined,
      status: "ESCALATE" as const,
    })),
  ].filter((r) => r.unit);
  const rank = (r: Row) => (r.rvar === null ? 1e9 : r.status === "ESCALATE" ? 5e8 : (r.rvar ?? -1));
  const cut = (r: Row) => (r.path ? Date.parse(r.path.cutoff_at) : Infinity);
  rows.sort((a, b) => rank(b) - rank(a) || cut(a) - cut(b) || a.id.localeCompare(b.id));
  const changed = record.plan.assignments.filter((a) => a.changed_from_previous).length;
  const visible = all ? rows : rows.slice(0, 12);
  const current = rows.find((r) => r.id === selected) || rows[0];

  const nextTime = [...new Set(points.map((p) => p.decision_at))]
    .filter((iso) => micros(iso) > micros(snap.as_of))
    .toSorted((a, b) => micros(a) - micros(b))[0];
  const atNext = points.filter((p) => p.decision_at === nextTime);
  const completeNext = !!nextTime && rows.length > 0 && rows.every((r) =>
    atNext.filter((p) => p.cargo_unit_id === r.id).length === 1)
    && atNext.every((p) => p.delta_weighted_hours === null
      ? p.status === "NO_COMPLIANT_PATH"
      : p.status === "COMPLIANT_PATH" && Number.isFinite(Number(p.delta_weighted_hours))
        && Number(p.delta_weighted_hours) >= 0);
  const regret = atNext.reduce((s, p) => s + Number(p.delta_weighted_hours ?? 0), 0);
  const lostAtNext = atNext.filter((p) => p.delta_weighted_hours === null).length;
  const hub = snap.flights.map((f) => f.origin).toSorted((a, b) =>
    snap.flights.filter((f) => f.origin === b).length - snap.flights.filter((f) => f.origin === a).length,
  )[0];
  const cancelled = snap.flights.filter((f) => f.status === "CANCELLED");
  const solver = record.plan.solver;
  const statusLabel: Record<Row["status"], string> = {
    LOADING: t("What-if loading", "假設分析載入中"),
    ERROR: t("What-if unavailable", "假設分析無法取得"),
    UNKNOWN: t("What-if unknown", "假設結果未知"),
    PATHS_LOST: t("What-if: all paths lost", "假設：失去所有路徑"),
    DELAY_RISES: t("What-if: delay increases", "假設：延誤增加"),
    ZERO_DELTA: t("What-if: no added delay", "假設：無額外延誤"),
    ESCALATE: t("Unassigned: review", "未分配：待審閱"),
  };

  return (
    <div className="console">
      <Link className="breadcrumb" href={`/plans/${id}`}>
        ← {t("Decision sheet & evidence", "決策表及證據")}
      </Link>
      <header className="console-bar">
        <div>
          <strong>CargoPulse</strong>
          <span>
            {t("Recovery console", "恢復控制台")} · {hub} · {snap.title}
          </span>
        </div>
        <div className="console-bar-meta">
          <span>
            {t("Data as of", "數據更新")} <Time value={snap.as_of} />
          </span>
          <span className={`console-chip ${record.plan.independent_validation.status === "PASS" ? "ok" : "bad"}`}>
            {solver.status.replaceAll("_", " ")} · {fmt(Number(solver.wall_time_ms) / 1000, 2)} s ·{" "}
            {record.plan.independent_validation.status === "PASS"
              ? t("selected plan validated", "所選方案已驗證")
              : t("validation failed", "驗證失敗")}
          </span>
        </div>
      </header>
      <div className="notice" data-testid="held-evidence-notice">
        {t("Hypothetical held-evidence replay of the selected plan's snapshot. Evidence is assumed to stay valid; this is not verified current risk or permission to wait. Refresh and verify operational evidence before acting.", "所選方案快照的證據維持有效假設重播。這並非已核實的當前風險，亦不代表可以等待。行動前須更新並核實作業證據。")}
      </div>
      <ErrorNotice error={urgency.error} />
      <ErrorNotice error={candidates.error} />
      <div className="console-grid">
        <aside className="console-col" aria-label={t("Events", "事件")}>
          <h2>{t("Events", "即時事件")}</h2>
          <div className="event-card warn">
            <strong>{t("Disruption", "中斷事件")}</strong>
            <span>{snap.title}</span>
            <small>
              {rows.length} {t("ULDs affected", "個受影響 ULD")} · <Time value={snap.as_of} />
            </small>
          </div>
          {cancelled.slice(0, 4).map((f) => (
            <div key={f.id} className="event-card danger">
              <strong>{t("Flight cancelled", "航班取消")}</strong>
              <span>
                {f.flight_number} {f.origin}→{f.destination}
              </span>
              <small>
                {t("was due", "原定")} +{fmt(h(f.departure_at))}h
              </small>
            </div>
          ))}
          {scenario.data.quality_issues.length ? (
            <div className="event-card warn">
              <strong>{t("Data quality", "數據品質")}</strong>
              <span>
                {scenario.data.quality_issues.length} {t("issues need review", "項問題待檢視")}
              </span>
            </div>
          ) : null}
          <div className="event-card ok">
            <strong>{t("Escalations", "上報")}</strong>
            <span>
              {record.plan.unassigned.length} {t("ULDs unassigned in the selected plan", "個 ULD 在所選方案中未獲分配")}
            </span>
          </div>
          <div className="regret" data-testid="hypothetical-regret">
            <span>{t("Hypothetical recovery regret", "假設恢復遺憾值")}</span>
            {completeNext ? (
              <>
                <strong>{lostAtNext ? t("Undefined: paths lost", "未定義：路徑失去") : `+${fmt(regret)}`}</strong>
                <small>
                  {t("held-evidence weighted hours at the next sampled decision time", "證據維持有效假設下，下一個取樣決策時間的加權小時")} (+
                  {fmt(h(nextTime))}h)
                  {lostAtNext ? ` · ${lostAtNext} ${t("ULDs would lose every path", "個 ULD 會失去所有路徑")}` : ""}
                </small>
              </>
            ) : (
              <small>{urgency.error ? t("What-if unavailable; no risk value confirmed.", "假設分析無法取得；尚未確認風險值。") : urgency.loading ? t("What-if loading; risk is unknown.", "假設分析載入中；風險未知。") : t("Unknown: matching, complete urgency samples are unavailable.", "未知：未能取得來源相符且完整的緊急度取樣。")}</small>
            )}
          </div>
        </aside>

        <section className="console-col console-main" aria-label={t("Proposed plan", "建議方案")}>
          <h2>
            {t("Proposed plan", "建議方案")} · {rows.length} {t("affected ULDs", "個受影響 ULD")} · {changed}{" "}
            {t("changes vs current", "項較現行變更")}
          </h2>
          <div className="table-wrap console-table" tabIndex={0} role="region" aria-label={t("Proposed plan", "建議方案")}>
            <table>
              <thead>
                <tr>
                  <th scope="col">ULD</th>
                  <th scope="col">{t("Cargo", "貨類")}</th>
                  <th scope="col">{t("Assigned to", "分配至")}</th>
                  <th scope="col" title={t("Hypothetical added weighted delay after the canonical candidate path cutoff", "在標準候選路徑截載後的假設額外加權延誤")}>
                    {t("What-if R-VaR", "假設 R-VaR")}
                  </th>
                  <th scope="col">{t("Status", "狀態")}</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => (
                  <tr key={r.id} className={r.id === current?.id ? "selected" : undefined}>
                    <td>
                      <button type="button" className="row-button" onClick={() => setSelected(r.id)} aria-pressed={r.id === current?.id}>
                        {r.unit.uld_code} · {r.unit.uld_type}
                      </button>
                    </td>
                    <td>{r.unit.service_class.toLowerCase()}</td>
                    <td>
                      {r.flight ? (
                        <>
                          {r.flight.origin}→{r.unit.destination} · {r.flight.flight_number}{" "}
                          <span className="muted">+{fmt(h(r.flight.departure_at))}h</span>
                          {r.assignment && r.assignment.legs.length > 1 ? (
                            <span className="muted"> · {r.assignment.legs.length} {t("legs", "航段")}</span>
                          ) : null}
                        </>
                      ) : (
                        <span className="muted">— {t("unassigned in selected plan", "所選方案未分配")}</span>
                      )}
                    </td>
                    <td className={`numeric ${r.rvar === null || (r.rvar ?? 0) >= 10 ? "danger-text" : ""}`}>
                      {r.rvar === undefined ? t("Unknown", "未知") : r.rvar === null ? t("LOST", "失去") : `+${fmt(r.rvar)}`}
                    </td>
                    <td>
                      <span className={`status-chip ${r.status.toLowerCase()}`}>{statusLabel[r.status]}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="console-foot">
            {rows.length > 12 ? (
              <button type="button" className="button quiet" onClick={() => setAll((v) => !v)}>
                {all ? t("Show top 12", "只顯示前 12 項") : t(`+ ${rows.length - 12} more`, `+ 另外 ${rows.length - 12} 項`)}
              </button>
            ) : null}
            <span className="muted">
              {t(
                "Sorted by hypothetical R-VaR where known; unknown values remain explicit. Selected-plan assignments are historical; current candidates are a separate check.",
                "已知項目按假設 R-VaR 排序；未知值明確保留。所選方案分配屬歷史紀錄；當前候選路徑另行核對。",
              )}
            </span>
          </div>
        </section>

        <aside className="console-col" aria-label={t("Explanation", "解釋")}>
          {current ? (
            <Why row={current} candidates={candidates.data} candidatesLoading={candidates.loading} candidatesError={!!candidates.error} currentCandidates={!!currentCandidates} planId={id} h={h} fmt={fmt} flights={flights} />
          ) : null}
        </aside>
      </div>

      <section className="panel">
        <div className="section-heading">
          <h2>{t("CargoPulse vs simple rules on the same snapshot", "相同快照下 CargoPulse 對比簡單規則")}</h2>
          <span>{policyLabel("HiGHS", t)}</span>
        </div>
        {alternatives.loading ? <Loading /> : <PolicyComparison plan={record} alternatives={alternatives.data?.items || []} />}
      </section>
      <section className="panel">
        <div className="section-heading">
          <h2>{t("Flight timeline", "航班時間軸")}</h2>
        </div>
        <FlightTimeline snapshot={snap} assignments={record.plan.assignments} />
      </section>
    </div>
  );
}

function Why({ row, candidates, candidatesLoading, candidatesError, currentCandidates, planId, h, fmt, flights }: {
  row: Row;
  candidates?: Model<"CandidateSet">;
  candidatesLoading: boolean;
  candidatesError: boolean;
  currentCandidates: boolean;
  planId: string;
  h: (iso: string) => number;
  fmt: (n: number, d?: number) => string;
  flights: Map<string, Model<"FlightCapacity">>;
}) {
  const { t } = useLocale();
  const comparable = currentCandidates && !!row.path;
  const paths = comparable ? candidates!.paths.filter((p) => p.cargo_unit_id === row.id) : [];
  const excluded = currentCandidates ? candidates!.excluded.filter((e) => e.cargo_unit_id === row.id) : [];
  const reasons = new Map<string, number>();
  for (const e of excluded) for (const r of e.reason_codes) reasons.set(`${e.gate} · ${r}`, (reasons.get(`${e.gate} · ${r}`) || 0) + 1);
  const chosenCost = Number(row.path?.weighted_delay_hours);
  const chosenFlight = row.assignment?.legs[0]?.flight_id;
  const otherFlights = new Map<string, number>();
  for (const p of paths) {
    const f = p.legs[0]?.flight_id;
    if (!f || f === chosenFlight) continue;
    otherFlights.set(f, Math.min(otherFlights.get(f) ?? Infinity, Number(p.weighted_delay_hours)));
  }
  const bestOther = [...otherFlights.entries()].toSorted((a, b) => a[1] - b[1])[0];
  const best = paths.length ? Math.min(...paths.map((p) => Number(p.weighted_delay_hours))) : null;
  const target = row.flight ? row.flight.flight_number : t("unassigned", "未分配");
  const unavailable = candidatesError ? t("Current candidate request failed; comparison is unknown.", "當前候選請求失敗；比較結果未知。")
    : candidatesLoading ? t("Current candidates are loading; comparison is unknown.", "當前候選載入中；比較結果未知。")
    : t("Current comparison unavailable: the selected path must be present in a complete, matching, current candidate set. Empty, pruned, stale or mismatched results do not establish a last or best option.", "無法提供當前比較：所選路徑須存在於完整、來源相符且有效的當前候選集合。空白、經裁剪、過時或來源不符的結果，均不能證明這是最後或最佳選項。");
  return (
    <div className="why" data-testid="dispatch-explanation">
      <h2>{t("Selected plan", "所選方案")}: {row.unit.uld_code} → {target}</h2>
      <p className="fine">{t("Historical assignment and validation describe the selected plan, not current operational clearance.", "歷史分配及驗證只描述所選方案，並非當前作業許可。")}</p>
      {row.assignment ? (
        <ul>
          <li>
            {row.path ? <strong>{t("Current candidate path cutoff", "當前候選路徑截載")}: <Time value={row.path.cutoff_at} /> (+{fmt(h(row.path.cutoff_at))}h)</strong>
              : <span>{t("Assigned-path cutoff unverified.", "已分配路徑截載尚未核實。")}{row.flight ? <> {t("Historical first-flight cutoff only", "僅供參考的歷史首班航班截載")}: <Time value={row.flight.cutoff_at} /></> : null}</span>}
          </li>
          <li>{t("Selected-plan gate evidence", "所選方案關卡證據")}: <code>{row.assignment.reason_codes.join(" · ")}</code></li>
          {comparable ? <>
            <li>{bestOther
              ? `${otherFlights.size} ${t("other first-flight option(s) in the current candidate set; lowest weighted delay is", "個當前候選集合中的其他首班航班選項；最低加權延誤為")} ${flights.get(bestOther[0])?.flight_number ?? bestOther[0]} (${fmt(bestOther[1])} ${t("weighted h", "加權小時")}).`
              : t("No other first-flight option appears in this complete candidate set; this does not guarantee an operational last option.", "此完整候選集合中沒有其他首班航班選項；這不保證它是作業上的最後選項。")}</li>
            <li>{best !== null && chosenCost > best + 1e-9
              ? t(`This path has +${fmt(chosenCost - best)} weighted h versus the lowest-cost individual candidate. The solver's allocation cause is not established by this comparison.`, `此路徑較最低成本的個別候選增加 ${fmt(chosenCost - best)} 加權小時。這項比較不能確定求解器分配的原因。`)
              : t("This path ties the lowest weighted delay among the returned individual candidates; shared-resource feasibility still requires plan-level validation.", "此路徑與回傳的個別候選中最低加權延誤相同；共用資源可行性仍須按整體方案驗證。")}</li>
          </> : <li role="status">{unavailable}</li>}
          <li>{t("Selected-plan delay vs commitment", "所選方案較承諾延誤")}: {fmt(Number(row.assignment.delay_hours))} h · {t("weighted", "加權")} {fmt(Number(row.assignment.weighted_delay_hours))}</li>
        </ul>
      ) : (
        <ul>
          <li>{row.unassigned?.reason_codes.includes("SHARED_RESOURCE_TRADEOFF")
            ? t("Unassigned by the selected plan's shared-resource trade-off. This does not mean no individually compliant path exists.", "所選方案因共用資源取捨而未分配。這不代表沒有個別合規路徑。")
            : t("Unassigned in the selected plan. Review its recorded reasons; this alone does not establish the absence of a current compliant path.", "所選方案中未獲分配。請審閱記錄原因；單憑未分配不足以證明當前沒有合規路徑。")}</li>
          <li>{t("Selected-plan reasons", "所選方案原因")}: <code>{row.unassigned?.reason_codes.join(" · ")}</code></li>
          {!currentCandidates ? <li role="status">{unavailable}</li> : null}
        </ul>
      )}
      {excluded.length ? (
        <div className="why-excluded">
          <strong>{excluded.length} {t("current candidate exclusions", "項當前候選剔除紀錄")}</strong>
          <ul>{[...reasons.entries()].toSorted((a, b) => b[1] - a[1]).slice(0, 4).map(([r, n]) => <li key={r}><code>{r}</code> ×{n}</li>)}</ul>
        </div>
      ) : null}
      <div className="why-actions"><Link className="button primary" href={`/plans/${planId}#human-decision`}>{t("Review & record decision", "檢視並記錄決策")}</Link></div>
      <p className="fine">{t("Approve, reject or escalate is recorded on the decision sheet with exact-hash confirmation. Nothing is sent to an airline system.", "批准、拒絕或上報須在決策表以完整雜湊確認後記錄。不會傳送至任何航空公司系統。")}</p>
    </div>
  );
}
