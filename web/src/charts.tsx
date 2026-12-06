// Hand-rolled SVG charts following the data-viz method: thin marks, 2px lines,
// rounded data ends anchored to the baseline, recessive grid, a hover layer on
// every chart, and text in text inks (never in series colours).
import { useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from "react";

/** Round tick steps (0, 20, 40, 60 rather than 0, 18.8, 37.5, 56.3). */
function niceScale(max: number, count = 4): { top: number; ticks: number[] } {
  const steps = [1, 2, 2.5, 5, 10, 20, 25, 50];
  const step = steps.find((s) => max / s <= count) ?? Math.ceil(max / count / 10) * 10;
  const top = Math.max(step, Math.ceil(max / step - 1e-9) * step);
  const ticks: number[] = [];
  for (let v = 0; v <= top + 1e-9; v += step) ticks.push(v);
  return { top, ticks };
}

/** The container's width in CSS pixels, so charts draw at one unit per pixel and text keeps its size. */
function useWidth(ref: RefObject<HTMLDivElement | null>, fallback = 560): number {
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    setW(Math.max(240, Math.round(el.getBoundingClientRect().width)));
    const ro = new ResizeObserver(([entry]) => setW(Math.max(240, Math.round(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

function useHover() {
  const ref = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ x: number; y: number; content: ReactNode } | null>(null);
  const show = (e: React.MouseEvent, content: ReactNode) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const x = e.clientX - box.left;
    const y = e.clientY - box.top;
    setTip({ x: Math.min(x + 12, box.width - 180), y: Math.max(0, y - 40), content });
  };
  return { ref, tip, show, hide: () => setTip(null) };
}

function Tooltip({ tip }: { tip: { x: number; y: number; content: ReactNode } | null }) {
  if (!tip) return null;
  return (
    <div className="tooltip" style={{ left: tip.x, top: tip.y }} role="status">
      {tip.content}
    </div>
  );
}

/** Share of games that have reached something by each turn. bar draws a dashed reference line (null for none);
 * target marks the target turn, and targetFrom shades a range of target turns up to it. */
export function CumulativeChart({ byTurn, bar, target, targetFrom = null, label }: {
  byTurn: number[]; bar: number | null; target: number | null; targetFrom?: number | null; label: string;
}) {
  const hover = useHover();
  const W = useWidth(hover.ref);
  const H = 180;
  const m = { l: 38, r: 58, t: 18, b: 26 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const n = byTurn.length;
  const x = (t: number) => m.l + (n === 1 ? iw / 2 : ((t - 1) / (n - 1)) * iw);
  const y = (p: number) => m.t + ih - (p / 100) * ih;
  const [hi, setHi] = useState<number | null>(null);
  const path = byTurn.map((p, i) => `${i ? "L" : "M"}${x(i + 1).toFixed(1)},${y(p).toFixed(1)}`).join("");
  const onMove = (e: React.MouseEvent<SVGRectElement>) => {
    const svg = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
    const px = ((e.clientX - svg.left) / svg.width) * W;
    const t = Math.min(n, Math.max(1, Math.round(((px - m.l) / iw) * (n - 1)) + 1));
    setHi(t);
    hover.show(e, (
      <>
        <strong>Turn {t}</strong>
        <br />
        {byTurn[t - 1].toFixed(1)}% of games reached it by then
      </>
    ));
  };
  return (
    <div className="chart" ref={hover.ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}: share of games reaching it by each turn`}>
        {[0, 25, 50, 75, 100].map((p) => (
          <g key={p}>
            <line x1={m.l} x2={m.l + iw} y1={y(p)} y2={y(p)} stroke={p === 0 ? "var(--axis)" : "var(--grid)"} strokeWidth={1} />
            <text x={m.l - 6} y={y(p) + 4} textAnchor="end">{p}%</text>
          </g>
        ))}
        {byTurn.map((_, i) => (
          <text key={i} x={x(i + 1)} y={H - 8} textAnchor="middle">T{i + 1}</text>
        ))}
        {bar !== null && (
          <g>
            <line x1={m.l} x2={m.l + iw} y1={y(bar)} y2={y(bar)} stroke="var(--reference)" strokeWidth={1.5} strokeDasharray="5 4" />
            <text x={m.l + iw + 6} y={y(bar) + 4}>{bar}% bar</text>
          </g>
        )}
        {target && targetFrom && (
          <rect x={x(targetFrom)} y={m.t} width={x(target) - x(targetFrom)} height={ih} fill="var(--series-1)" opacity={0.08} />
        )}
        {target && (
          <g>
            <line x1={x(target)} x2={x(target)} y1={m.t - 4} y2={m.t + ih} stroke="var(--axis)" strokeWidth={1} strokeDasharray="3 3" />
            <text x={targetFrom ? (x(targetFrom) + x(target)) / 2 : x(target)} y={m.t - 6} textAnchor="middle" className="label-primary">
              {targetFrom ? `target T${targetFrom} to T${target}` : `target T${target}`}
            </text>
          </g>
        )}
        <path d={path} fill="none" stroke="var(--series-1)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {target && (
          <g>
            <circle cx={x(target)} cy={y(byTurn[target - 1])} r={4.5} fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth={2} />
            <text x={x(target) + 8} y={y(byTurn[target - 1]) + (byTurn[target - 1] > 85 ? 14 : -8)} className="label-primary">
              {byTurn[target - 1].toFixed(1)}%
            </text>
          </g>
        )}
        {hi !== null && (
          <g pointerEvents="none">
            <line x1={x(hi)} x2={x(hi)} y1={m.t} y2={m.t + ih} stroke="var(--axis)" strokeWidth={1} />
            <circle cx={x(hi)} cy={y(byTurn[hi - 1])} r={4.5} fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth={2} />
          </g>
        )}
        <rect x={m.l} y={m.t} width={iw} height={ih} fill="transparent" onMouseMove={onMove} onMouseLeave={() => { setHi(null); hover.hide(); }} />
      </svg>
      <Tooltip tip={hover.tip} />
    </div>
  );
}

export interface StackSeries {
  label: string;
  values: number[];
  color: string;
}

/** Stacked columns per turn (for example the reasons a turn passed with nothing cast). */
export function StackedColumns({ series, unit, label }: { series: StackSeries[]; unit: string; label: string }) {
  const hover = useHover();
  const W = useWidth(hover.ref);
  const H = 240;
  const m = { l: 40, r: 10, t: 10, b: 26 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const n = series[0]?.values.length ?? 0;
  const totals = Array.from({ length: n }, (_, i) => series.reduce((s, sr) => s + sr.values[i], 0));
  const { top, ticks } = niceScale(Math.max(1, ...totals));
  const band = iw / n;
  const colW = Math.min(24, band * 0.6);
  const y = (v: number) => m.t + ih - (v / top) * ih;
  const [hi, setHi] = useState<number | null>(null);
  return (
    <div className="chart" ref={hover.ref}>
      <div className="legend" aria-hidden="true">
        {series.map((s) => (
          <span key={s.label}><span className="swatch" style={{ background: s.color }} />{s.label}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={m.l} x2={m.l + iw} y1={y(v)} y2={y(v)} stroke={v === 0 ? "var(--axis)" : "var(--grid)"} strokeWidth={1} />
            <text x={m.l - 6} y={y(v) + 4} textAnchor="end">{Number.isInteger(v) ? v : v.toFixed(1)}{unit}</text>
          </g>
        ))}
        {Array.from({ length: n }, (_, i) => {
          const cx = m.l + band * i + band / 2;
          let acc = 0;
          const visible = series.map((s, k) => ({ k, v: s.values[i] })).filter((d) => d.v > 0);
          const last = visible.length ? visible[visible.length - 1].k : -1;
          return (
            <g key={i} opacity={hi === null || hi === i ? 1 : 0.55}>
              {series.map((s, k) => {
                const v = s.values[i];
                if (v <= 0) return null;
                const y0 = y(acc);
                acc += v;
                const y1 = y(acc);
                const h = Math.max(0, y0 - y1 - (k === last ? 0 : 2)); // 2px surface gap between segments
                const x0 = cx - colW / 2;
                if (k === last) {
                  const r = Math.min(4, h, colW / 2);
                  const d = `M${x0},${y0}V${y1 + r}Q${x0},${y1} ${x0 + r},${y1}H${x0 + colW - r}Q${x0 + colW},${y1} ${x0 + colW},${y1 + r}V${y0}Z`;
                  return <path key={k} d={d} fill={s.color} />;
                }
                return <rect key={k} x={x0} y={y0 - h} width={colW} height={h} fill={s.color} />;
              })}
              <text x={cx} y={H - 8} textAnchor="middle">T{i + 1}</text>
              <rect
                x={m.l + band * i}
                y={m.t}
                width={band}
                height={ih}
                fill="transparent"
                onMouseMove={(e) => {
                  setHi(i);
                  hover.show(e, (
                    <>
                      <strong>Turn {i + 1}: {totals[i].toFixed(1)}{unit} in total</strong>
                      {series.map((s) => (
                        <div key={s.label}>
                          <span className="swatch" style={{ background: s.color, display: "inline-block", width: 8, height: 8, marginRight: 6 }} />
                          {s.label}: {s.values[i].toFixed(1)}{unit}
                        </div>
                      ))}
                    </>
                  ));
                }}
                onMouseLeave={() => { setHi(null); hover.hide(); }}
              />
            </g>
          );
        })}
      </svg>
      <Tooltip tip={hover.tip} />
    </div>
  );
}

export interface SweepPoint {
  label: string;
  value: number;
  ci: number | null;
  base: boolean;
}

/** One milestone's on-track rate across land counts, with 95% intervals and the bar. */
export function SweepChart({ points, bar, label }: { points: SweepPoint[]; bar: number; label: string }) {
  const hover = useHover();
  const W = useWidth(hover.ref);
  const H = 150;
  const m = { l: 38, r: 58, t: 12, b: 28 };
  const iw = W - m.l - m.r;
  const ih = H - m.t - m.b;
  const vals = points.flatMap((p) => [p.value - (p.ci ?? 0), p.value + (p.ci ?? 0)]).concat([bar]);
  const lo = Math.max(0, Math.floor((Math.min(...vals) - 5) / 5) * 5);
  const hiV = Math.min(100, Math.ceil((Math.max(...vals) + 5) / 5) * 5);
  const n = points.length;
  const x = (i: number) => m.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw);
  const y = (v: number) => m.t + ih - ((v - lo) / (hiV - lo || 1)) * ih;
  const ticks = [lo, (lo + hiV) / 2, hiV];
  return (
    <div className="chart" ref={hover.ref}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={m.l} x2={m.l + iw} y1={y(v)} y2={y(v)} stroke="var(--grid)" strokeWidth={1} />
            <text x={m.l - 6} y={y(v) + 4} textAnchor="end">{v.toFixed(0)}%</text>
          </g>
        ))}
        <line x1={m.l} x2={m.l + iw} y1={y(bar)} y2={y(bar)} stroke="var(--reference)" strokeWidth={1.5} strokeDasharray="5 4" />
        <text x={m.l + iw + 6} y={y(bar) + 4}>{bar}% bar</text>
        <path d={points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.value)}`).join("")} fill="none" stroke="var(--series-1)" strokeWidth={2} />
        {points.map((p, i) => (
          <g key={p.label}>
            {p.ci !== null && p.ci > 0 && (
              <line x1={x(i)} x2={x(i)} y1={y(p.value - p.ci)} y2={y(p.value + p.ci)} stroke="var(--series-1)" strokeWidth={1} />
            )}
            <circle cx={x(i)} cy={y(p.value)} r={p.base ? 5 : 4} fill={p.base ? "var(--surface-1)" : "var(--series-1)"} stroke="var(--series-1)" strokeWidth={2} />
            <text x={x(i)} y={H - 10} textAnchor="middle" className={p.base ? "label-primary" : undefined}>{p.label}</text>
            <rect
              x={x(i) - 18}
              y={m.t}
              width={36}
              height={ih}
              fill="transparent"
              onMouseMove={(e) =>
                hover.show(e, (
                  <>
                    <strong>{p.label}{p.base ? " (your list)" : ""}</strong>
                    <br />
                    {p.value.toFixed(1)}% of games on track{p.ci ? ` (change ±${p.ci.toFixed(1)} at 95%)` : ""}
                  </>
                ))
              }
              onMouseLeave={hover.hide}
            />
          </g>
        ))}
      </svg>
      <Tooltip tip={hover.tip} />
    </div>
  );
}
