"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { sessionFetch } from "@/lib/session-boundary";
import type { Model, Scenario } from "@/lib/types";
import { useLocale } from "./locale";
import { Badge, Empty, ErrorNotice, Hash, JsonDetails, PageHeader, Section, Table, Time, useResource } from "./ui";
import { AnalysisChart } from "./analysis-chart";
import { HubChart, type HubRoute } from "./chart/hub-chart";

type Run = Model<"AnalysisRecord">;
type ProtectResult = Model<"ProtectAnalysisResult">;
type RecoverResult = Model<"RecoverAnalysisResult">;
const terminal = (run: Run) => ["COMPLETED", "FAILED", "CANCELLED"].includes(run.status);
const profiles: Model<"ProtectScenario">["profile"][] = ["BALANCED_FEASIBLE", "CAPACITY_PRESSURE", "CONNECTION_SHOCK", "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES"];
const coverageLabel = (value: Model<"CoverageCount">) => value.status === "UNDEFINED" ? `UNDEFINED (n=${value.denominator})` : `${value.numerator}/${value.denominator}`;
const percent = (value: string | null) => {
  if (value === null) return "UNDEFINED";
  const rounded = Number((Number(value) * 100).toFixed(4));
  // A display rounding must never turn a non-complete decimal into 100%.
  if (rounded === 100 && !/^1(?:\.0+)?$/.test(value)) return "<100%";
  return `${rounded}%`;
};

function useAnalysisRun() {
  const [run, setRun] = useState<Run>();
  const [error, setError] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const command = useRef<AbortController | null>(null);
  useEffect(() => () => command.current?.abort(), []);
  const id = run?.id;
  const active = run ? !terminal(run) : false;
  useEffect(() => {
    if (!id || !active) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next = await api<Run>(`/analysis/${id}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setRun(previous => previous?.id === next.id && terminal(previous) ? previous : next); setError(undefined);
        if (!terminal(next)) timer = setTimeout(poll, 1200);
      } catch (e) {
        if (!controller.signal.aborted) { setError(e); timer = setTimeout(poll, 5000); }
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, active, retry]);
  async function submit(path: string, body: Model<"ProtectAnalysisRequest"> | Model<"RecoverAnalysisRequest">) {
    command.current?.abort(); const controller = new AbortController(); command.current = controller;
    setBusy(true); setError(undefined);
    try {
      const next = await api<Run>(path, { method: "POST", body, signal: controller.signal });
      if (!controller.signal.aborted) { setRun(next); return next; }
    } catch (e) { if (!controller.signal.aborted) setError(e); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  async function cancel() {
    if (!run) return;
    command.current?.abort(); const controller = new AbortController(); command.current = controller;
    setBusy(true);
    try {
      setError(undefined); const next = await api<Run>(`/analysis/${run.id}/cancel`, { method: "POST", signal: controller.signal });
      if (!controller.signal.aborted) setRun(next);
    } catch (e) { if (!controller.signal.aborted) setError(e); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return { run, setRun, error, busy, active, submit, cancel, retry: () => setRetry(v => v + 1) };
}
function RunState({ state }: { state: ReturnType<typeof useAnalysisRun> }) {
  const { t } = useLocale();
  return <div className="analysis-run-state" aria-live="polite"><ErrorNotice error={state.error} />
    {state.error ? <button className="button" onClick={state.retry}>{t("Retry status check", "重試狀態查詢")}</button> : null}
    {state.run ? <><div className="actions"><Badge value={state.run.status} /><code>{state.run.id}</code>
      {state.active ? <button className="button" disabled={state.busy} onClick={state.cancel}>{t("Cancel analysis", "取消分析")}</button> : null}</div>
      <progress max={100} value={state.run.progress} aria-label={t("Analysis progress", "分析進度")} />
      {state.run.error_code ? <p role="alert">{state.run.error_code}</p> : null}
      {state.run.status === "CANCELLED" ? <p>{t("Cancelled. No complete result is claimed. Submit a new run to retry.", "已取消。不宣稱已有完整結果；可提交新分析以重試。")}</p> : null}
      {state.run.status === "FAILED" ? <p>{t("Analysis failed. Review the error and submit a new bounded run.", "分析失敗。請核對錯誤後提交新的受限分析。")}</p> : null}
    </> : <p>{t("No analysis submitted. Results will come from the solver.", "尚未提交分析；結果將由求解器計算。")}</p>}
  </div>;
}
function AnalysisExport({ run }: { run: Run }) {
  const { t } = useLocale(); const [error, setError] = useState<unknown>(); const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function download(format: "json" | "csv") {
    controller.current?.abort(); const abort = new AbortController(); controller.current = abort;
    setBusy(true); setError(undefined);
    try {
      const response = await sessionFetch(`/api/v1/analysis/${run.id}/export?format=${format}`, { credentials: "same-origin", cache: "no-store", signal: abort.signal });
      if (!response.ok) throw new ApiError(response.status, await response.json().catch(() => ({})));
      const url = URL.createObjectURL(await response.blob()); const link = document.createElement("a");
      link.href = url; link.download = `cargopulse-synthetic-analysis-${run.id}.${format}`; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { if (!abort.signal.aborted) setError(e); }
    finally { if (!abort.signal.aborted) setBusy(false); }
  }
  return <><div className="actions"><button className="button" disabled={busy} onClick={() => download("json")}>{t("Export analysis JSON", "匯出分析 JSON")}</button><button className="button" disabled={busy} onClick={() => download("csv")}>{t("Export analysis CSV", "匯出分析 CSV")}</button></div><ErrorNotice error={error} /></>;
}
function Provenance({ run, result }: { run: Run; result: ProtectResult | RecoverResult }) {
  const { t } = useLocale();
  return <Section title={t("Immutable analysis evidence", "不可變更的分析證據")}><dl className="analysis-provenance">
    <dt>{t("Scenario hash", "情境雜湊")}</dt><dd><Hash value={result.scenario_hash} /></dd>
    <dt>{t("Policy hash", "政策雜湊")}</dt><dd><Hash value={result.policy_hash} /></dd>
    <dt>{t("Generator / solver", "產生器 / 求解器")}</dt><dd>{result.generator_version} / {result.solver_version}</dd>
    <dt>{t("Created / UTC", "建立時間 / UTC")}</dt><dd><Time value={run.created_at} /></dd>
    <dt>{t("Evidence tier", "證據層級")}</dt><dd>{run.evidence_tier}</dd>
  </dl><ul>{result.limitations.map(item => <li key={item}>{item}</li>)}</ul><AnalysisExport run={run} /><JsonDetails value={run.request} label={t("Exact submitted parameters", "精確提交參數")} /></Section>;
}

export function ProtectAnalysis() {
  const { t } = useLocale();
  const state = useAnalysisRun();
  const me = useResource<Model<"Principal">>("/me");
  const permitted = me.data?.roles.some(role => ["controller", "load_analyst", "manager"].includes(role));
  const [profile, setProfile] = useState(profiles[0]); const [seed, setSeed] = useState(109); const [count, setCount] = useState(60);
  const [capacity, setCapacity] = useState("1"); const [cap, setCap] = useState("0.05"); const [budget, setBudget] = useState(30);
  const [submitted, setSubmitted] = useState(""); const [selected, setSelected] = useState(""); const [mode, setMode] = useState("minimum");
  const [onlyChanges, setOnlyChanges] = useState(false); const [error, setError] = useState<unknown>(); const [preparing, setPreparing] = useState(false);
  const fixtureAbort = useRef<AbortController | null>(null);
  useEffect(() => () => fixtureAbort.current?.abort(), []);
  const parameters = JSON.stringify({ profile, seed, count, capacity, cap, budget });
  const stale = !!state.run && submitted !== parameters;
  const result = state.run?.result?.kind === "PROTECT" ? state.run.result : undefined;
  const selectedId = selected || (mode === "cap" ? result?.under_cap_point_id ?? result?.minimum_point_id : result?.minimum_point_id) || result?.points[0]?.id || "";
  const point = result?.points.find(p => p.id === selectedId);
  const pointEvidence = useResource<Model<"ProtectPoint">>(state.run && point ? `/analysis/${state.run.id}/points/${encodeURIComponent(point.id)}` : null);
  async function solve(e: React.FormEvent) {
    e.preventDefault(); fixtureAbort.current?.abort(); const controller = new AbortController(); fixtureAbort.current = controller;
    setPreparing(true); setError(undefined);
    try {
      if (!/^(?:0\.\d{1,8}|1(?:\.0{1,8})?)$/.test(cap) || Number(cap) <= 0 || Number(cap) > 1) throw new Error(t("Enter a decimal ratio, for example 0.05. The ceiling is strict.", "請輸入小數比率，例如 0.05；此上限為嚴格小於。"));
      const scenario = await api<Model<"ProtectScenario">>(`/analysis/protect/fixture?profile=${profile}&seed=${seed}&count=${count}&capacity_factor=${encodeURIComponent(capacity)}`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      const accepted = await state.submit("/analysis/protect/frontiers", { kind: "PROTECT", scenario, offload_cap: cap, max_points: 12, max_solver_seconds: budget });
      if (accepted) { setSubmitted(parameters); setSelected(""); }
    } catch (e) { if (!controller.signal.aborted) setError(e); }
    finally { if (!controller.signal.aborted) setPreparing(false); }
  }
  return <>
    <PageHeader eyebrow={t("PROTECT / BEFORE DEPARTURE", "PROTECT / 起飛前")} title={t("Protect the load", "保護貨載")} description={t("Minimise distinct AWB offloads, then explore carried chargeable weight using stored, independently checked solutions.", "先盡量減少不同 AWB 的卸載，再以已儲存並經獨立檢查的方案比較計費重量。")} action={<Link className="button" href="/analysis">{t("Analysis history", "分析紀錄")}</Link>} />
    <div className="notice"><strong>AGGREGATE_SYNTHETIC_ONLY</strong><p>{t("AWBs are not ULDs. This model constrains mass and volume; aircraft positions, balance and DG segregation are not modelled. Strict <0.05 means 5.00% does not qualify.", "AWB 並非 ULD。模型限制重量及容積，未模擬機艙位置、配載平衡或危險品隔離。嚴格 <0.05 表示 5.00% 不符合。")}</p></div>
    <Section title={t("Reproducible synthetic input", "可重現的合成輸入")}><form className="toolbar analysis-controls" onSubmit={solve}>
      <label>{t("Synthetic profile", "合成設定")}<select value={profile} onChange={e => setProfile(e.target.value as typeof profile)}>{profiles.map(p => <option key={p}>{p}</option>)}</select></label>
      <label>{t("Scenario seed", "情境種子")}<input type="number" min={1} max={1000000} value={seed} onChange={e => setSeed(Number(e.target.value))} required /></label>
      <label>{t("Booked AWBs", "已訂艙 AWB")}<input type="number" min={0} max={1200} value={count} onChange={e => setCount(Number(e.target.value))} required /></label>
      <label>{t("Capacity factor", "運力倍數")}<input type="number" min="0" max="3" step="0.05" value={capacity} onChange={e => setCapacity(e.target.value)} required /></label>
      <label>{t("Strict offload ceiling (ratio)", "嚴格卸載上限（比率）")}<input inputMode="decimal" value={cap} onChange={e => setCap(e.target.value)} required /></label>
      <label>{t("Solver budget / seconds", "求解預算 / 秒")}<input type="number" min={1} max={60} value={budget} onChange={e => setBudget(Number(e.target.value))} required /></label>
      <button className="button primary" disabled={!permitted || state.busy || state.active || preparing}>{preparing || state.busy ? t("Submitting…", "正在提交……") : t("Run Protect analysis", "執行 Protect 分析")}</button>
    </form><ErrorNotice error={error} />{me.data && !permitted ? <p>{t("Controller, Load analyst or Manager role required.", "需要 Controller、Load analyst 或 Manager 角色。")}</p> : null}<RunState state={state} /></Section>
    {stale ? <div className="notice" role="status">{t("Parameters changed. The stored results below use the previous submitted input; run again to analyse the new input.", "參數已變更。下方儲存結果仍採用上次提交的輸入；請重新執行以分析新輸入。")}</div> : null}
    {result && state.run ? <><Section title={t("Offloads × chargeable carriage", "卸載 × 計費運載重量")} aside={<Badge value={result.status} />}>
      <div className="actions"><label>{t("Decision mode", "決策模式")}<select value={mode} onChange={e => { setMode(e.target.value); setSelected(""); }}><option value="minimum">{t("Minimum offloads", "最少卸載")}</option><option value="cap">{t("Maximum chargeable under cap", "上限內最高計費重量")}</option><option value="frontier">{t("Explore stored frontier", "探索已儲存前緣")}</option></select></label></div>
      {mode === "cap" && !result.under_cap_point_id ? <p role="status">{t("No compliant under-cap solution is available. The minimum-offload result remains visible.", "沒有符合上限的方案；繼續顯示最少卸載結果。")}</p> : null}
      <p>{t("Lowest offload count found", "找到的最低卸載數目")}: <strong>{result.minimum_possible_offloaded ?? "UNDEFINED"}</strong> · {t("Proven", "已證明")}: {String(result.minimum_offload_proven)} · {result.frontier_scope}</p>
      {result.points.length ? <AnalysisChart points={result.points.filter(p => result.frontier_point_ids.includes(p.id)).map(p => ({ id: p.id, x: p.metrics.offloaded_awb_count, y: Number(p.metrics.carried_chargeable_kg), compliant: p.cap_compliant, label: `${p.metrics.offloaded_awb_count}/${p.metrics.booked_awb_count} AWBs · ${p.metrics.carried_chargeable_kg} kg · ${p.solve.status} · cap ${p.cap_compliant}` }))} selected={selectedId} onSelect={setSelected} xLabel={t("Offloaded distinct AWBs (count)", "卸載不同 AWB（數目）")} yLabel={t("Carried chargeable kg", "運載計費公斤")} /> : <Empty>{t("No feasible stored point.", "沒有可行的儲存結果點。")}</Empty>}
      <Table caption={t("Exact stored Protect solutions", "精確的已儲存 Protect 方案")} headers={[t("Select / point", "選擇 / 結果點"), "AWBs", t("Offload rate", "卸載率"), t("Chargeable kg", "計費公斤"), t("Actual mass kg", "實際重量公斤"), t("Cap / validator / solver", "上限 / 驗證 / 求解")]}>{result.points.map(p => <tr key={p.id} aria-selected={p.id === selectedId}><td><button className="quiet" onClick={() => setSelected(p.id)} aria-pressed={p.id === selectedId}>{p.id}</button></td><td>{p.metrics.offloaded_awb_count}/{p.metrics.booked_awb_count}</td><td title={p.metrics.offload_awb_rate ?? "UNDEFINED"}>{percent(p.metrics.offload_awb_rate)}</td><td>{p.metrics.carried_chargeable_kg}</td><td>{p.metrics.actual_loaded_mass_kg}</td><td>{String(p.cap_compliant)} (&lt;{result.offload_cap}) / {p.independent_validation} / {p.solve.status}</td></tr>)}</Table>
    </Section>
    {point ? <ProtectSelection result={result} point={point} onlyChanges={onlyChanges} onChanges={setOnlyChanges} /> : null}
    <ErrorNotice error={pointEvidence.error} />{pointEvidence.data && pointEvidence.data.id === point?.id ? <JsonDetails value={pointEvidence.data} label={t("Stored point API evidence", "結果點 API 儲存證據")} /> : null}
    <Provenance run={state.run} result={result} /></> : null}
  </>;
}
function ProtectSelection({ result, point, onlyChanges, onChanges }: { result: ProtectResult; point: Model<"ProtectPoint">; onlyChanges: boolean; onChanges: (v: boolean) => void }) {
  const { t } = useLocale(); const selected = new Set(point.selected_awb_ids); const baseline = new Set(result.baseline?.selected_awb_ids ?? []);
  return <Section title={t("Selected load & assignment differences", "已選貨載及分配差異")} aside={<Badge value={point.independent_validation} />}>
    <p><code>{point.id}</code> · {point.objective}</p>
    <div className="summary-grid"><div><span>{t("Offloaded / booked AWBs", "卸載 / 已訂艙 AWB")}</span><strong>{point.metrics.offloaded_awb_count}/{point.metrics.booked_awb_count}</strong></div><div><span>{t("Carried chargeable kg", "運載計費公斤")}</span><strong>{point.metrics.carried_chargeable_kg}</strong></div><div><span>{t("Actual loaded mass / kg", "實際裝載重量 / 公斤")}</span><strong>{point.metrics.actual_loaded_mass_kg}</strong></div><div><span>{t("Position capacity / ULD count", "位置運力 / ULD 數目")}</span><strong>{point.metrics.position_capacity ?? t("Not modelled", "未模擬")} / {point.metrics.uld_count ?? t("Not modelled", "未模擬")}</strong></div></div>
    {result.baseline ? <p>{t("Matched priority-fill baseline", "相同輸入的優先級基準")}: {result.baseline.metrics.offloaded_awb_count}/{result.baseline.metrics.booked_awb_count} AWBs · {result.baseline.metrics.carried_chargeable_kg} chargeable kg · {result.baseline.metrics.actual_loaded_mass_kg} actual kg · {result.baseline.metrics.volume_m3} m³ · {result.baseline.independent_validation} · {result.baseline.solve.wall_time_ms} ms · {result.baseline.metrics.guaranteed_service_breach_count} {t("guaranteed breaches", "保證義務違反")}</p> : null}
    <label className="checkbox"><input type="checkbox" checked={onlyChanges} onChange={e => onChanges(e.target.checked)} />{t("Show changes against matched baseline only", "只顯示相對相同輸入基準的變更")}</label>
    <Table caption={t("AWB selection and omission reasons", "AWB 選載及未載原因")} headers={["AWB", t("Selected / baseline", "已選 / 基準"), t("Mass + packaging / kg", "重量 + 包裝 / 公斤"), "m³", t("Reason", "原因")]}>{result.scenario.awbs.filter(a => !onlyChanges || selected.has(a.id) !== baseline.has(a.id)).map(a => <tr key={a.id}><td>{a.id}</td><td>{selected.has(a.id) ? t("Carried", "運載") : t("Offloaded", "卸載")} / {baseline.has(a.id) ? t("Carried", "運載") : t("Offloaded", "卸載")}</td><td>{a.actual_mass_kg} + {a.packaging_mass_kg}</td><td>{a.volume_m3}</td><td>{point.omitted_reasons[a.id]?.join(" · ") || (a.guaranteed ? t("Guaranteed obligation", "保證義務") : "—")}</td></tr>)}</Table>
    <h3>{t("Constraints & solve evidence", "限制及求解證據")}</h3><p>{point.constraint_findings.join(" · ") || t("No additional findings returned.", "未返回額外結果。")}</p><p>{t("Guaranteed breaches", "保證義務違反")}: {point.metrics.guaranteed_service_breach_count} · {point.metrics.volume_m3}/{result.scenario.volume_m3} m³ · {point.metrics.actual_loaded_mass_kg}/{result.scenario.payload_kg} kg · {point.solve.wall_time_ms} ms · gap {point.solve.gap ?? "UNKNOWN"}</p><JsonDetails value={point.solve} label={t("Solve scope and bounds", "求解範圍及界限")} />
  </Section>;
}

export function RecoverAnalysis({ scenario, canRun }: { scenario: Scenario; canRun: boolean }) {
  const { t } = useLocale(); const state = useAnalysisRun();
  const [milestone, setMilestone] = useState<Model<"RecoverAnalysisRequest">["milestone"]>("PROPOSED_LAST_ARRIVAL");
  const [denominator, setDenominator] = useState<Model<"RecoverAnalysisRequest">["denominator_scope"]>("ALL_AFFECTED_ULD");
  const [horizon, setHorizon] = useState("48"); const [deadlines, setDeadlines] = useState("0,2,4,6,8,12,16,20,24,36,48"); const [budget, setBudget] = useState(30);
  const [submitted, setSubmitted] = useState(""); const [selected, setSelected] = useState(""); const [curve, setCurve] = useState("frontier"); const [fixedIndex, setFixedIndex] = useState(0);
  const [error, setError] = useState<unknown>();
  const parameters = JSON.stringify({ milestone, denominator, horizon, deadlines, budget, hash: scenario.snapshot_hash });
  const result = state.run?.result?.kind === "RECOVER" ? state.run.result : undefined;
  const selectedId = curve === "fixed" ? result?.fixed_plan_point_id || "" : selected || result?.earliest_point_id || result?.points.at(-1)?.id || "";
  const point = result?.points.find(p => p.id === selectedId);
  const fixed = result?.fixed_plan_curve[fixedIndex];
  const evidence = useResource<Model<"RecoverDeadlinePoint">>(state.run && point ? `/analysis/${state.run.id}/points/${encodeURIComponent(point.id)}` : null);
  async function solve(e: React.FormEvent) {
    e.preventDefault(); setError(undefined);
    try {
      const grid = deadlines.split(",").map(x => x.trim());
      if (!grid.length || grid.some(x => !/^\d+(\.\d+)?$/.test(x) || Number(x) > Number(horizon))) throw new Error(t("Use comma-separated nonnegative deadline hours inside the horizon.", "請輸入以逗號分隔、且位於時間範圍內的非負期限小時。"));
      const accepted = await state.submit("/analysis/recover/deadline-sweeps", { kind: "RECOVER", scenario_id: scenario.id, milestone, denominator_scope: denominator, deadlines_hours: grid, horizon_hours: horizon, max_solver_seconds: budget });
      if (accepted) { setSubmitted(parameters); setSelected(""); setFixedIndex(0); }
    } catch (e) { setError(e); }
  }
  return <div className="analysis-explorer">
    <Section title={t("Recovery deadline explorer", "復原期限探索器")} aside={<Link href="/analysis">{t("Analysis history", "分析紀錄")}</Link>}>
      <p>{t("Each deadline is independently optimised on this immutable scenario. Coverage means a proposed assignment at the chosen milestone; it is not verified departure, arrival or delivery.", "每個期限均於此不可變更情境獨立最佳化。覆蓋率指所選里程碑的建議分配，並非已驗證起飛、抵達或交付。")}</p>
      <form className="toolbar analysis-controls" onSubmit={solve}>
        <label>{t("Proposed milestone", "建議里程碑")}<select value={milestone} onChange={e => setMilestone(e.target.value as typeof milestone)}><option value="PROPOSED_FIRST_DEPARTURE">{t("First proposed departure", "建議首段起飛")}</option><option value="PROPOSED_LAST_ARRIVAL">{t("Last proposed arrival", "建議末段抵達")}</option></select></label>
        <label>{t("Fixed cohort denominator", "固定群組分母")}<select value={denominator} onChange={e => setDenominator(e.target.value as typeof denominator)}><option value="ALL_AFFECTED_ULD">{t("All affected ULDs", "全部受影響 ULD")}</option><option value="INITIAL_ELIGIBLE_ULD">{t("Initially eligible ULDs", "初始符合條件 ULD")}</option></select></label>
        <label>{t("Horizon / hours", "時間範圍 / 小時")}<input type="number" min={1} max={168} value={horizon} onChange={e => setHorizon(e.target.value)} required /></label>
        <label className="analysis-grid-input">{t("Deadline grid / hours", "期限網格 / 小時")}<input value={deadlines} onChange={e => setDeadlines(e.target.value)} required /></label>
        <label>{t("Solver budget / seconds", "求解預算 / 秒")}<input type="number" min={1} max={60} value={budget} onChange={e => setBudget(Number(e.target.value))} required /></label>
        <button className="button primary" disabled={!canRun || !scenario.current || state.busy || state.active}>{state.busy ? t("Submitting…", "正在提交……") : t("Run deadline sweep", "執行期限掃描")}</button>
      </form>
      {!canRun ? <p>{t("A Controller or Manager role is required to submit analysis.", "提交分析需要 Controller 或 Manager 角色。")}</p> : null}
      <ErrorNotice error={error} /><RunState state={state} />
    </Section>
    {state.run && submitted !== parameters ? <div className="notice" role="status">{t("Parameters changed. Results below retain the previous submitted milestone, denominator and horizon.", "參數已變更。下方結果仍保留上次提交的里程碑、分母及時間範圍。")}</div> : null}
    {result && state.run ? <><Section title={t("Proposed coverage over time", "建議覆蓋率隨時間變化")} aside={<Badge value={result.status} />}>
      <div className="actions"><label>{t("Curve interpretation", "曲線涵義")}<select value={curve} onChange={e => setCurve(e.target.value)}><option value="frontier">{t("Per-deadline solutions", "各期限求解結果")}</option><option value="fixed">{t("Fixed-plan cumulative coverage", "固定方案累積覆蓋率")}</option></select></label></div>
      <p>{result.milestone} · {result.denominator_scope} · UTC · {t("Cutoff: proposed event ≤ deadline", "截止規則：建議事件 ≤ 期限")}</p>
      <p>{curve === "fixed" ? t("One stored plan held constant. Each step counts its events; the linked assignments remain that exact plan.", "固定同一個已儲存方案；每階梯計算該方案事件，連結分配維持該精確方案。") : t("Stored deadline solutions may use different plans. A step joins only computed coverage levels; no intermediate plan is interpolated.", "已儲存的期限結果可能採用不同方案。階梯僅連結計算覆蓋數，不會插值產生中間方案。")}</p>
      <div className="summary-grid"><div><span>{t("Full proposal coverage / hours", "完整提案覆蓋 / 小時")}</span><strong>{result.earliest_complete_hours ?? (result.status === "NOT_FEASIBLE_WITHIN_HORIZON" ? t("Not feasible within horizon", "時間範圍內不可行") : t("Not established", "尚未證明"))}</strong><small>{t("Proven", "已證明")}: {String(result.earliest_complete_proven)}</small></div><div><span>{t("All affected cohort", "全部受影響群組")}</span><strong>{scenario.snapshot.cargo_units.length} ULD</strong></div><div><span>{t("Initially eligible", "初始符合條件")}</span><strong>{result.initially_eligible_ids.length} ULD</strong></div><div><span>{t("Pruned candidate paths", "已剪枝候選路徑")}</span><strong>{result.pruned_paths}</strong><small>{t("Scope limits global optimality claims", "範圍限制整體最優宣稱")}</small></div></div>
      {curve === "frontier" ? <AnalysisChart key={`${state.run.id}-frontier`} points={result.points.filter(p => p.plan && p.independent_validation === "PASS").map(p => ({ id: p.id, x: Number(p.deadline_hours), y: p.selected_cohort.numerator, label: `${p.deadline_hours} h · ${p.selected_cohort.numerator}/${p.selected_cohort.denominator} ULD · ${p.solve.status}` }))} selected={selectedId} onSelect={setSelected} xLabel={t("Deadline after snapshot / hours", "快照後期限 / 小時")} yLabel={t("Proposed covered ULDs", "建議覆蓋 ULD")} step /> : <AnalysisChart key={`${state.run.id}-fixed`} points={result.fixed_plan_curve.map((p, i) => ({ id: String(i), x: Number(p.deadline_hours), y: p.numerator, label: `${p.deadline_hours} h · ${p.numerator}/${p.denominator} ULD · ${result.fixed_plan_point_id}` }))} selected={String(fixedIndex)} onSelect={id => setFixedIndex(Number(id))} xLabel={t("Deadline after snapshot / hours", "快照後期限 / 小時")} yLabel={t("Fixed-plan proposed ULDs", "固定方案建議 ULD")} step />}
      {curve === "fixed" && fixed ? <p role="status">{t("Fixed plan at selected deadline", "所選期限的固定方案")}: {fixed.deadline_hours} h · {fixed.numerator}/{fixed.denominator} ULD · <code>{result.fixed_plan_point_id}</code></p> : null}
      <Table caption={curve === "fixed" ? t("Exact fixed-plan cumulative events", "固定方案精確累積事件") : t("Exact independent deadline results", "精確的各期限獨立結果")} headers={curve === "fixed" ? [t("Deadline / h", "期限 / 小時"), t("Covered / denominator", "覆蓋 / 分母"), t("Stored plan point", "儲存方案結果點")] : [t("Select / deadline", "選擇 / 期限"), t("All affected", "全部受影響"), t("Initially eligible", "初始符合條件"), t("Chosen cohort", "所選群組"), t("Validation / solver", "驗證 / 求解")]}>
        {curve === "fixed" ? result.fixed_plan_curve.map((p, i) => <tr key={i} aria-selected={fixedIndex === i}><td><button className="quiet" onClick={() => setFixedIndex(i)}>{p.deadline_hours} h</button></td><td>{p.numerator}/{p.denominator}</td><td>{result.fixed_plan_point_id}</td></tr>) : result.points.map(p => <tr key={p.id} aria-selected={p.id === selectedId}><td><button className="quiet" aria-pressed={p.id === selectedId} onClick={() => setSelected(p.id)}>{p.deadline_hours} h</button><small><code>{p.id}</code></small></td><td>{coverageLabel(p.all_affected)}</td><td>{coverageLabel(p.initially_eligible)}</td><td>{coverageLabel(p.selected_cohort)} · {percent(p.selected_cohort.rate)}</td><td>{p.independent_validation} / {p.solve.status}</td></tr>)}
      </Table>
    </Section>
    {point ? <RecoverSelection key={point.id} point={point} scenario={scenario} /> : null}
    <ErrorNotice error={evidence.error} />{evidence.data && evidence.data.id === point?.id ? <JsonDetails value={evidence.data} label={t("Stored deadline point API evidence", "期限結果點 API 儲存證據")} /> : null}
    <Provenance run={state.run} result={result} /></> : null}
  </div>;
}
function RecoverSelection({ point, scenario }: { point: Model<"RecoverDeadlinePoint">; scenario: Scenario }) {
  const { t } = useLocale(); const [unit, setUnit] = useState("");
  const assignments = point.plan?.assignments ?? []; const selected = assignments.find(a => a.cargo_unit_id === unit) || assignments[0];
  const flights = new Map(scenario.snapshot.flights.map(f => [f.id, f]));
  const routes: HubRoute[] = [];
  for (const a of assignments) for (const leg of a.legs) {
    const f = flights.get(leg.flight_id); if (!f) continue;
    const id = `${f.origin}-${f.destination}`; const existing = routes.find(r => r.id === id);
    if (existing) { if (!existing.ulds?.includes(a.cargo_unit_id)) existing.ulds?.push(a.cargo_unit_id); if (!existing.flights?.includes(f.flight_number)) existing.flights?.push(f.flight_number); if (selected?.cargo_unit_id === a.cargo_unit_id) existing.selected = true; }
    else routes.push({ id, origin: f.origin, destination: f.destination, title: `${f.origin} → ${f.destination}`, status: point.independent_validation === "PASS" ? "passed" : "blocked", flights: [f.flight_number], ulds: [a.cargo_unit_id], selected: !!selected && selected.legs.some(l => l.flight_id === f.id) });
  }
  const selectedLegs = selected?.legs.map(leg => ({ leg, flight: flights.get(leg.flight_id) })) ?? [];
  const origin = Date.parse(scenario.snapshot.as_of);
  const events = selectedLegs.flatMap(({ flight }) => flight ? [Date.parse(flight.departure_at), Date.parse(flight.arrival_at)] : []);
  const range = Math.max(1, ...events.map(at => (at - origin) / 3600000));
  const tx = (at: string) => 160 + Math.max(0, (Date.parse(at) - origin) / 3600000) / range * 660;
  return <Section title={t("Linked route, timeline & constraint inspector", "連動航線、時間軸及限制檢視器")} aside={<Badge value={point.independent_validation} />}>
    <p><code>{point.id}</code> · {point.deadline_hours} h · <Time value={point.deadline_at} /> · {point.selected_cohort.numerator}/{point.selected_cohort.denominator} ULD</p>
    <p>{point.plan ? t("This is an independently checked proposal, not an approved booking or verified movement.", "此為經獨立檢查的建議，並非已核准訂艙或已驗證運送。") : t("No validated incumbent is available. Coverage is unknown at this point.", "沒有經驗證的可行方案；此結果點的覆蓋數未知。")}</p>
    {routes.length ? <HubChart routes={routes} onRouteSelect={route => { if (route.ulds?.[0]) setUnit(route.ulds[0]); }} focusKey={`${point.id}-${selected?.cargo_unit_id}`} intro={false} emptyHint={t("No mapped route in this proposal.", "此建議沒有可繪製的航線。")} /> : null}
    <label>{t("Inspect proposed ULD", "檢視建議 ULD")}<select value={selected?.cargo_unit_id ?? ""} onChange={e => setUnit(e.target.value)}>{assignments.map(a => <option key={a.cargo_unit_id}>{a.cargo_unit_id}</option>)}</select></label>
    {selected ? <><h3>{selected.cargo_unit_id} · {selected.path_id}</h3><p>{selected.reason_codes.join(" · ")} · {selected.weighted_delay_hours} {t("weighted delay hours", "加權延誤小時")}</p>
      <svg className="analysis-timeline" viewBox={`0 0 880 ${Math.max(80, selectedLegs.length * 52 + 40)}`} role="img" aria-label={t("Selected ULD proposed flight timeline; exact details follow.", "所選 ULD 建議航班時間軸；下方提供精確資料。")}>{selectedLegs.map(({ leg, flight }, i) => flight ? <g key={`${leg.flight_id}-${i}`}><text x="8" y={36 + i * 52}>{flight.origin} → {flight.destination}</text><line x1={tx(flight.cutoff_at)} x2={tx(flight.cutoff_at)} y1={12 + i * 52} y2={43 + i * 52} stroke="var(--verify-ink)" strokeDasharray="4 3"><title>{t("Cutoff", "截止")}: {flight.cutoff_at}</title></line><line x1={tx(flight.departure_at)} x2={tx(flight.arrival_at)} y1={30 + i * 52} y2={30 + i * 52} stroke="var(--jade)" strokeWidth="8" /><text x={tx(flight.departure_at)} y={50 + i * 52}>{Number(((Date.parse(flight.departure_at) - origin) / 3600000).toFixed(2))} h</text><text x={tx(flight.arrival_at)} y={20 + i * 52} textAnchor="end">{Number(((Date.parse(flight.arrival_at) - origin) / 3600000).toFixed(2))} h</text></g> : null)}</svg>
      <Table caption={t("Selected ULD proposed legs and hard resources", "所選 ULD 建議航段及硬性資源")} headers={[t("Flight / route", "航班 / 航線"), t("Proposed departure / UTC", "建議起飛 / UTC"), t("Proposed arrival / UTC", "建議抵達 / UTC"), t("Cutoff / resources", "截止 / 資源")]}>{selectedLegs.map(({ leg, flight }, i) => <tr key={`${leg.flight_id}-${i}`}><td>{flight ? `${flight.flight_number} · ${flight.origin} → ${flight.destination}` : leg.flight_id}</td><td><Time value={flight?.departure_at} /></td><td><Time value={flight?.arrival_at} /></td><td>{flight ? <Time value={flight.cutoff_at} /> : "UNKNOWN"}<br />{leg.position_id} · {leg.handling_window_id}</td></tr>)}</Table>
    </> : <Empty>{t("No proposed assignment at this deadline.", "此期限沒有建議分配。")}</Empty>}
    <Table caption={t("Linked proposed cargo assignments", "連動建議貨物分配")} headers={["ULD", t("Path", "路徑"), t("Proposed final arrival / UTC", "建議最終抵達 / UTC"), t("Rationale", "原因")]}>{assignments.map(a => <tr key={a.cargo_unit_id} aria-selected={selected?.cargo_unit_id === a.cargo_unit_id}><td><button className="quiet" aria-pressed={selected?.cargo_unit_id === a.cargo_unit_id} onClick={() => setUnit(a.cargo_unit_id)}>{a.cargo_unit_id}</button></td><td>{a.path_id}</td><td><Time value={a.arrival_at} /></td><td>{a.reason_codes.join(" · ")}</td></tr>)}</Table>
    <h3>{t("Remaining ULDs & constraint reasons", "剩餘 ULD 及限制原因")}</h3>
    {Object.keys(point.remaining_reasons).length ? <ul>{Object.entries(point.remaining_reasons).map(([id, reasons]) => <li key={id}><strong>{id}</strong>: {reasons.join(" · ")}</li>)}</ul> : <p>{t("No remaining reasons returned at this point.", "此結果點沒有返回剩餘原因。")}</p>}
    <p>{point.solve.scope} · {point.solve.status} · {point.solve.wall_time_ms} ms · gap {point.solve.gap ?? "UNKNOWN"} · {t("Pruned paths", "已剪枝路徑")}: {point.pruned_paths}</p><JsonDetails value={point.plan?.independent_validation} label={t("Independent validation findings", "獨立驗證結果")} />
  </Section>;
}
export function AnalysisHistory() {
  const { t } = useLocale(); const resource = useResource<Model<"AnalysisPage">>("/analysis"); const [id, setId] = useState("");
  const detail = useResource<Run>(id ? `/analysis/${id}` : null);
  return <><PageHeader eyebrow={t("COMPUTED EVIDENCE", "計算證據")} title={t("Analysis history", "分析紀錄")} description={t("Tenant-scoped stored synthetic runs. Compare only identical input and policy scopes.", "按租戶分隔的合成分析紀錄。只可比較相同輸入及政策範圍。") } action={<button className="button" onClick={resource.reload}>{t("Refresh history", "重新整理紀錄")}</button>} /><ErrorNotice error={resource.error} />
    <Section title={t("Stored runs", "已儲存分析")}><Table caption={t("Computed analysis runs", "已計算分析紀錄")} headers={[t("Analysis", "分析"), t("Status", "狀態"), t("Created / UTC", "建立時間 / UTC"), t("Scenario hash", "情境雜湊")]}>{resource.data?.items.map(run => <tr key={run.id}><td><button className="quiet" onClick={() => setId(run.id)}>{run.kind} · {run.id}</button></td><td><Badge value={run.status} /> {run.progress}%</td><td><Time value={run.created_at} /></td><td><Hash value={run.scenario_hash} /></td></tr>)}</Table>{resource.data?.items.length === 0 ? <Empty>{t("No computed analysis yet.", "尚無計算分析。")}</Empty> : null}</Section>
    <ErrorNotice error={detail.error} />{detail.data ? <Section title={`${detail.data.kind} / ${detail.data.id}`}><Badge value={detail.data.status} />{detail.data.result ? <><AnalysisExport run={detail.data} /><JsonDetails value={detail.data.result} label={t("Stored result and all point evidence", "已儲存結果及所有結果點證據")} /></> : <p>{t("No completed result is available.", "尚無完整結果。")}</p>}<JsonDetails value={detail.data.request} label={t("Exact submitted parameters", "精確提交參數")} /></Section> : null}
  </>;
}
