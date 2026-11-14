"use client";
import { useId, useRef, useState } from "react";
import { useLocale } from "./locale";
import { useTip } from "./charts";

export type StoredChartPoint = { id: string; x: number; y: number; label: string; compliant?: boolean };
/** Discrete stored results only. Drag selects a point; it never synthesizes a plan. */
export function AnalysisChart({ points, selected, onSelect, xLabel, yLabel, step = false }: {
  points: StoredChartPoint[]; selected: string; onSelect: (id: string) => void;
  xLabel: string; yLabel: string; step?: boolean;
}) {
  const { t } = useLocale();
  const tip = useTip();
  const uid = useId().replaceAll(":", "");
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState(0);
  const drag = useRef(false);
  const ordered = points.toSorted((a, b) => a.x - b.x || a.y - b.y);
  const low = Math.min(0, ...points.map(p => p.x));
  const high = Math.max(1, ...points.map(p => p.x));
  const span = (high - low || 1) / zoom;
  const start = low + offset * ((high - low) - span);
  const maxY = Math.max(1, ...points.map(p => p.y));
  const x = (n: number) => 76 + (n - start) / span * 824;
  const y = (n: number) => 288 - n / maxY * 240;
  const shown = ordered.filter(p => p.x >= start && p.x <= start + span);
  const path = ordered.map((p, i) => `${i ? step ? `H${x(p.x)}V${y(p.y)}` : `L${x(p.x)},${y(p.y)}` : `M${x(p.x)},${y(p.y)}`}`).join(" ");
  function selectAt(e: React.PointerEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const target = start + (((e.clientX - box.left) / box.width * 960) - 76) / 824 * span;
    const nearest = shown.reduce<StoredChartPoint | undefined>((best, p) => !best || Math.abs(p.x - target) < Math.abs(best.x - target) ? p : best, undefined);
    if (nearest) onSelect(nearest.id);
  }
  return <div className="viz analysis-chart">
    <div className="analysis-chart-tools">
      <button className="button" onClick={() => setZoom(v => Math.min(8, v * 2))} disabled={zoom >= 8}>{t("Zoom in", "放大")}</button>
      <button className="button" onClick={() => setZoom(v => Math.max(1, v / 2))} disabled={zoom <= 1}>{t("Zoom out", "縮小")}</button>
      <label>{t("Pan range", "平移範圍")}<input aria-label={t("Pan chart", "平移圖表")} type="range" min={0} max={100} value={offset * 100} disabled={zoom === 1} onChange={e => setOffset(Number(e.target.value) / 100)} /></label>
      <button className="quiet" onClick={() => { setZoom(1); setOffset(0); }}>{t("Reset view", "重設視圖")}</button>
    </div>
    <p className="fine">{t("Drag to select a stored point. Focus a point and use arrow keys. The table below contains the exact values.", "拖曳以選擇已儲存結果點。聚焦結果點後可用方向鍵。下表提供精確數值。")}</p>
    <svg viewBox="0 0 960 350" role="group" aria-label={`${yLabel} / ${xLabel}`} style={{ touchAction: "pan-y" }}
      onPointerDown={e => { drag.current = true; e.currentTarget.setPointerCapture(e.pointerId); selectAt(e); }}
      onPointerMove={e => { if (drag.current) selectAt(e); }} onPointerUp={() => { drag.current = false; }} onPointerCancel={() => { drag.current = false; }}>
      <defs><clipPath id={uid}><rect x="70" y="20" width="840" height="280" /></clipPath></defs>
      {[0, .25, .5, .75, 1].map(f => <g key={f}><line x1="76" x2="900" y1={y(f * maxY)} y2={y(f * maxY)} stroke="var(--hairline)" /><text x="66" y={y(f * maxY) + 4} textAnchor="end">{Number((f * maxY).toFixed(2))}</text></g>)}
      <g clipPath={`url(#${uid})`}>
        {step ? <path d={path} fill="none" stroke="var(--jade)" strokeWidth="2" /> : null}
        {shown.map(p => <circle key={p.id} cx={x(p.x)} cy={y(p.y)} r={selected === p.id ? 8 : 5} fill={p.compliant === false ? "var(--verify-ink)" : "var(--jade)"} stroke="var(--paper)" strokeWidth="2"
          data-point-id={p.id} role="button" tabIndex={0} aria-label={p.label} aria-pressed={selected === p.id}
          onClick={() => onSelect(p.id)} onMouseEnter={e => tip.show(e, [p.label, p.id])} onMouseLeave={tip.hide}
          onFocus={e => tip.show(e, [p.label, p.id])} onBlur={tip.hide}
          onKeyDown={e => { if (e.key === "Escape") { tip.hide(); return; } const i = ordered.findIndex(q => q.id === selected); let next = i;
            if (["ArrowRight", "ArrowUp"].includes(e.key)) next = Math.min(ordered.length - 1, i + 1);
            else if (["ArrowLeft", "ArrowDown"].includes(e.key)) next = Math.max(0, i - 1);
            else if (e.key === "Home") next = 0; else if (e.key === "End") next = ordered.length - 1;
            else if (["Enter", " "].includes(e.key)) { e.preventDefault(); onSelect(p.id); return; } else return;
            e.preventDefault(); onSelect(ordered[next].id);
          }}><title>{p.label}</title></circle>)}
      </g>
      {[0, .25, .5, .75, 1].map(f => <text key={f} x={76 + f * 824} y="310" textAnchor="middle">{Number((start + f * span).toFixed(3))}</text>)}
      <text x="488" y="342" textAnchor="middle">{xLabel}</text><text x="76" y="18">{yLabel}</text>
    </svg>{tip.view}
  </div>;
}
