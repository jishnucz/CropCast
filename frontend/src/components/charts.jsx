/**
 * Small dependency-free SVG charts used by the forecast and research pages.
 * All charts scale to their container width via viewBox.
 */

const AXIS = "#6b7885";
const GRID = "#e8ecf0";

function scale(domain, range) {
  const [d0, d1] = domain;
  const [r0, r1] = range;
  return (v) => r0 + ((v - d0) / (d1 - d0 || 1)) * (r1 - r0);
}

function niceTicks(lo, hi, n = 4) {
  const step = (hi - lo) / n;
  return Array.from({ length: n + 1 }, (_, i) => lo + i * step);
}

/** Quantile fan chart: bands p05–p95 and p25–p75 with the median line; dashed = usual for the date if known. */
export function FanChart({ days, variable, color = "#b8461b", unit = "°C", height = 180 }) {
  const pts = days.filter((d) => d.quantiles[variable]);
  if (!pts.length) return null;
  const W = 520, H = height, P = { l: 36, r: 10, t: 10, b: 24 };
  const normal = pts.every((d) => d.normal?.[variable] != null) ? pts.map((d) => d.normal[variable]) : null;
  const lo = Math.floor(Math.min(...pts.map((d) => d.quantiles[variable].p05), ...(normal || [])) - 0.5);
  const hi = Math.ceil(Math.max(...pts.map((d) => d.quantiles[variable].p95), ...(normal || [])) + 0.5);
  const x = scale([0, Math.max(1, pts.length - 1)], [P.l, W - P.r]);
  const y = scale([lo, hi], [H - P.b, P.t]);
  const band = (a, b) =>
    pts.map((d, i) => `${x(i)},${y(d.quantiles[variable][a])}`).join(" ") + " " +
    pts.map((d, i) => `${x(pts.length - 1 - i)},${y(pts[pts.length - 1 - i].quantiles[variable][b])}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label={`${variable} forecast range`}>
      {niceTicks(lo, hi).map((t) => (
        <g key={t}>
          <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={P.l - 6} y={y(t) + 4} fontSize="10" fill={AXIS} textAnchor="end">{t.toFixed(0)}</text>
        </g>
      ))}
      <polygon points={band("p05", "p95")} fill={color} opacity="0.15" />
      <polygon points={band("p25", "p75")} fill={color} opacity="0.3" />
      {normal && <polyline points={normal.map((v, i) => `${x(i)},${y(v)}`).join(" ")} fill="none" stroke={AXIS} strokeWidth="1.5" strokeDasharray="5 4" />}
      <polyline points={pts.map((d, i) => `${x(i)},${y(d.quantiles[variable].p50)}`).join(" ")} fill="none" stroke={color} strokeWidth="2.5" />
      {pts.map((d, i) => (
        <g key={d.date}>
          <circle cx={x(i)} cy={y(d.quantiles[variable].p50)} r="3.5" fill="#fff" stroke={color} strokeWidth="2" />
          <text x={x(i)} y={H - 6} fontSize="10" fill={AXIS} textAnchor={i === 0 ? "start" : i === pts.length - 1 ? "end" : "middle"}>{d.date.slice(5)}</text>
        </g>
      ))}
      <text x={P.l} y={P.t + 2} fontSize="10" fill={AXIS}>{unit}</text>
    </svg>
  );
}

/** Daily rain: bar = median, whisker = p25–p95. */
export function RainBars({ days, height = 160 }) {
  const pts = days.filter((d) => d.quantiles.precip);
  if (!pts.length) return null;
  const W = 520, H = height, P = { l: 36, r: 10, t: 10, b: 24 };
  const hi = Math.max(5, Math.ceil(Math.max(...pts.map((d) => Math.max(d.quantiles.precip.p95, d.normal?.precip ?? 0)))));
  const bw = (W - P.l - P.r) / pts.length;
  const y = scale([0, hi], [H - P.b, P.t]);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label="rain forecast">
      {niceTicks(0, hi).map((t) => (
        <g key={t}>
          <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={P.l - 6} y={y(t) + 4} fontSize="10" fill={AXIS} textAnchor="end">{t.toFixed(0)}</text>
        </g>
      ))}
      {pts.map((d, i) => {
        const q = d.quantiles.precip;
        const cx = P.l + bw * i + bw / 2;
        return (
          <g key={d.date}>
            <rect x={cx - bw * 0.3} y={y(q.p50)} width={bw * 0.6} height={Math.max(0, y(0) - y(q.p50))} rx="3" fill="#1f5fa8" />
            <line x1={cx} x2={cx} y1={y(q.p25)} y2={y(q.p95)} stroke="#15212c" strokeOpacity="0.55" strokeWidth="1.5" />
            <line x1={cx - 5} x2={cx + 5} y1={y(q.p95)} y2={y(q.p95)} stroke="#15212c" strokeOpacity="0.55" strokeWidth="1.5" />
            {d.normal?.precip != null && <line x1={cx - bw * 0.42} x2={cx + bw * 0.42} y1={y(d.normal.precip)} y2={y(d.normal.precip)} stroke={AXIS} strokeWidth="1.5" strokeDasharray="4 3" />}
            <text x={cx} y={H - 6} fontSize="10" fill={AXIS} textAnchor="middle">{d.date.slice(5)}</text>
          </g>
        );
      })}
      <text x={P.l} y={P.t + 2} fontSize="10" fill={AXIS}>mm</text>
    </svg>
  );
}

/** Multi-series line chart: series = [{ label, color, points: [[x, y], ...], width }]. */
export function LineChart({ series, xLabel, yLabel, height = 200, yDomain }) {
  const all = series.flatMap((s) => s.points);
  if (!all.length) return null;
  const W = 520, H = height, P = { l: 44, r: 10, t: 12, b: 30 };
  const xs = all.map((p) => p[0]);
  const ys = all.map((p) => p[1]);
  const [ylo, yhi] = yDomain || [Math.min(...ys), Math.max(...ys)];
  const pad = (yhi - ylo) * 0.08 || 0.1;
  const x = scale([Math.min(...xs), Math.max(...xs)], [P.l, W - P.r]);
  const y = scale([ylo - pad, yhi + pad], [H - P.b, P.t]);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label={yLabel}>
      {niceTicks(ylo - pad, yhi + pad).map((t) => (
        <g key={t}>
          <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={P.l - 6} y={y(t) + 4} fontSize="10" fill={AXIS} textAnchor="end">{t.toFixed(2)}</text>
        </g>
      ))}
      {[...new Set(xs)].map((t) => (
        <text key={t} x={x(t)} y={H - 14} fontSize="10" fill={AXIS} textAnchor="middle">{t}</text>
      ))}
      <text x={(P.l + W - P.r) / 2} y={H - 2} fontSize="10" fill={AXIS} textAnchor="middle">{xLabel}</text>
      {series.map((s) => (
        <g key={s.label}>
          <polyline points={s.points.map((p) => `${x(p[0])},${y(p[1])}`).join(" ")} fill="none" stroke={s.color} strokeWidth={s.width || 1.6} />
          {s.points.map((p) => <circle key={p[0]} cx={x(p[0])} cy={y(p[1])} r="2.5" fill={s.color} />)}
        </g>
      ))}
    </svg>
  );
}

export function Legend({ items }) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 14px", fontSize: "0.75rem", color: "#3c4a57", marginTop: 6 }}>
      {items.map((it) => (
        <span key={it.label} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 12, height: 3, background: it.color, borderRadius: 2, display: "inline-block" }} />
          {it.label}
        </span>
      ))}
    </div>
  );
}

/** Reliability diagram: forecast probability vs observed frequency, with the diagonal. */
export function ReliabilityChart({ series, height = 220 }) {
  const W = 260, H = height, P = { l: 34, r: 8, t: 8, b: 28 };
  const x = scale([0, 1], [P.l, W - P.r]);
  const y = scale([0, 1], [H - P.b, P.t]);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} role="img" aria-label="reliability diagram">
      {[0, 0.5, 1].map((t) => (
        <g key={t}>
          <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke={GRID} />
          <text x={P.l - 4} y={y(t) + 4} fontSize="9" fill={AXIS} textAnchor="end">{t}</text>
          <text x={x(t)} y={H - 14} fontSize="9" fill={AXIS} textAnchor="middle">{t}</text>
        </g>
      ))}
      <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="#9aa6b2" strokeDasharray="4 3" />
      <text x={(P.l + W - P.r) / 2} y={H - 2} fontSize="9" fill={AXIS} textAnchor="middle">forecast probability (x) against observed frequency (y)</text>
      {series.map((s) => (
        <g key={s.label}>
          <polyline points={s.points.map(([px, py]) => `${x(px)},${y(py)}`).join(" ")} fill="none" stroke={s.color} strokeWidth="1.8" />
          {s.points.map(([px, py], i) => <circle key={i} cx={x(px)} cy={y(py)} r="2.5" fill={s.color} />)}
        </g>
      ))}
    </svg>
  );
}
