import React, { useMemo, useRef, useState } from "react";

/* Shared hover tooltip, positioned inside a relatively positioned chart wrapper. */
type Tip = { x: number; y: number; content: React.ReactNode } | null;
function useTip() {
  const ref = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip>(null);
  const show = (
    event: React.MouseEvent | React.FocusEvent,
    content: React.ReactNode,
  ) => {
    const box = ref.current?.getBoundingClientRect();
    if (!box) return;
    const target = (event.target as Element).getBoundingClientRect();
    const x =
      "clientX" in event ? event.clientX : target.left + target.width / 2;
    const y = "clientY" in event ? event.clientY : target.top;
    setTip({ x: x - box.left, y: y - box.top, content });
  };
  const tooltip = tip && (
    <div
      className="chart-tip"
      style={{
        left: Math.min(
          Math.max(tip.x, 70),
          (ref.current?.clientWidth || 0) - 70,
        ),
        top: tip.y,
      }}
      role="status"
    >
      {tip.content}
    </div>
  );
  return { ref, show, hide: () => setTip(null), tooltip };
}

/** Sequential single-hue scale (dark surface → accent). Level 0 means "none". */
export const LEVELS = 6;
export function level(value: number, max: number) {
  if (!value || max <= 0) return 0;
  return Math.max(
    1,
    Math.min(LEVELS - 1, Math.ceil((value / max) * (LEVELS - 1))),
  );
}

export function Legend({
  low = "Less",
  high = "More",
}: {
  low?: string;
  high?: string;
}) {
  return (
    <div className="seq-legend" aria-hidden="true">
      <span>{low}</span>
      {Array.from({ length: LEVELS }, (_, i) => (
        <i key={i} className={`seq-${i}`} />
      ))}
      <span>{high}</span>
    </div>
  );
}

const niceMax = (value: number) => {
  if (value <= 5) return 5;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const steps = [1, 2, 2.5, 5, 10];
  return steps.map((s) => s * magnitude).find((s) => s >= value) || value;
};

export type Point = { key: string; label: string; value: number };

/**
 * Time series as thin columns (counts) or an area (cumulative).
 * The whole plot is the hover target, so small marks are easy to hit.
 */
export function Timeline({
  points,
  mode,
  unit,
  onSelect,
  tickEvery = 12,
  formatTick = (p: Point) => p.label,
}: {
  points: Point[];
  mode: "bars" | "area";
  unit: string;
  onSelect?: (point: Point) => void;
  tickEvery?: number;
  formatTick?: (p: Point) => string;
}) {
  const { ref, show, hide, tooltip } = useTip();
  const [active, setActive] = useState<number>();
  const W = 1000,
    H = 240,
    left = 44,
    bottom = 24,
    top = 10;
  const max = niceMax(Math.max(1, ...points.map((p) => p.value)));
  const step = (W - left) / Math.max(1, points.length);
  const y = (v: number) => top + (H - top - bottom) * (1 - v / max);
  const ticks = [0, max / 2, max];
  const pick = (event: React.MouseEvent<SVGRectElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const ratio = (event.clientX - box.left) / box.width;
    const index = Math.min(
      points.length - 1,
      Math.max(0, Math.floor(ratio * points.length)),
    );
    setActive(index);
    const p = points[index];
    show(
      event,
      <>
        <strong>{p.label}</strong>
        <span>
          {p.value.toLocaleString()} {unit}
        </span>
        {onSelect && <small>Click to see songs</small>}
      </>,
    );
  };
  const coords =
    mode === "area"
      ? points.map((p, i) => `${left + step * (i + 0.5)},${y(p.value)}`)
      : [];
  const line = coords.length ? `M${coords.join(" L")}` : "";
  const area = coords.length
    ? `M${left + step * 0.5},${y(0)} L${coords.join(" L")} L${left + step * (points.length - 0.5)},${y(0)} Z`
    : "";

  return (
    <div className="chart" ref={ref}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="timeline"
        role="img"
        aria-label={`${points.length} periods, up to ${Math.max(...points.map((p) => p.value), 0).toLocaleString()} ${unit}`}
      >
        {ticks.map((t) => (
          <g key={t} className="grid">
            <line x1={left} x2={W} y1={y(t)} y2={y(t)} />
            <text x={left - 8} y={y(t) + 4} textAnchor="end">
              {t >= 1000 ? `${t / 1000}k` : t}
            </text>
          </g>
        ))}
        {mode === "bars" ? (
          points.map((p, i) => {
            const height = Math.max(p.value ? 2 : 0, y(0) - y(p.value));
            return (
              <rect
                key={p.key}
                className={"bar" + (active === i ? " active" : "")}
                x={left + step * i + Math.min(1, step * 0.15)}
                width={Math.max(1, step - Math.min(2, step * 0.3))}
                y={y(0) - height}
                height={height}
                rx={Math.min(3, step / 3)}
              />
            );
          })
        ) : (
          <>
            <path className="area" d={area} />
            <path className="area-line" d={line} />
            {active !== undefined && (
              <circle
                className="dot"
                cx={left + step * (active + 0.5)}
                cy={y(points[active].value)}
                r={5}
              />
            )}
          </>
        )}
        {active !== undefined && (
          <line
            className="crosshair"
            x1={left + step * (active + 0.5)}
            x2={left + step * (active + 0.5)}
            y1={top}
            y2={y(0)}
          />
        )}
        {points.map(
          (p, i) =>
            i % tickEvery === 0 && (
              <text
                key={p.key}
                className="axis"
                x={left + step * (i + 0.5)}
                y={H - 6}
                textAnchor="middle"
              >
                {formatTick(p)}
              </text>
            ),
        )}
        <rect
          className="hit"
          x={left}
          y={0}
          width={W - left}
          height={H - bottom}
          onMouseMove={pick}
          onMouseLeave={() => {
            setActive(undefined);
            hide();
          }}
          onClick={() => active !== undefined && onSelect?.(points[active])}
        />
      </svg>
      {tooltip}
    </div>
  );
}

/** GitHub-style year calendar: one square per day, weeks as columns. */
export function Calendar({
  year,
  counts,
  onSelect,
}: {
  year: number;
  counts: Map<string, number>;
  onSelect?: (date: string) => void;
}) {
  const { ref, show, hide, tooltip } = useTip();
  const days = useMemo(() => {
    const list: { date: string; week: number; dow: number; count: number }[] =
      [];
    const first = new Date(Date.UTC(year, 0, 1));
    const offset = first.getUTCDay();
    for (
      let d = new Date(first);
      d.getUTCFullYear() === year;
      d.setUTCDate(d.getUTCDate() + 1)
    ) {
      const date = d.toISOString().slice(0, 10);
      const index =
        Math.round((d.getTime() - first.getTime()) / 86400000) + offset;
      list.push({
        date,
        week: Math.floor(index / 7),
        dow: d.getUTCDay(),
        count: counts.get(date) || 0,
      });
    }
    return list;
  }, [year, counts]);
  // Scale against the 95th percentile so one huge import day doesn't wash out the rest.
  const sorted = days
    .map((d) => d.count)
    .filter(Boolean)
    .sort((a, b) => a - b);
  const max = sorted[Math.floor(sorted.length * 0.95)] || sorted.at(-1) || 1;
  const total = sorted.reduce((a, b) => a + b, 0);
  const cell = 13,
    gap = 3,
    left = 28,
    top = 18;
  const months = Array.from({ length: 12 }, (_, m) => {
    const d = new Date(Date.UTC(year, m, 1));
    const offset = new Date(Date.UTC(year, 0, 1)).getUTCDay();
    const index =
      Math.round((d.getTime() - Date.UTC(year, 0, 1)) / 86400000) + offset;
    return {
      label: d.toLocaleString(undefined, { month: "short", timeZone: "UTC" }),
      week: Math.floor(index / 7),
    };
  });
  const width = left + 54 * (cell + gap);
  return (
    <div className="chart calendar" ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${top + 7 * (cell + gap)}`}
        role="img"
        aria-label={`${total.toLocaleString()} songs liked in ${year}`}
      >
        {months.map((m) => (
          <text
            key={m.label}
            className="axis"
            x={left + m.week * (cell + gap)}
            y={11}
          >
            {m.label}
          </text>
        ))}
        {["Mon", "Wed", "Fri"].map((label, i) => (
          <text
            key={label}
            className="axis"
            x={0}
            y={top + (i * 2 + 1) * (cell + gap) + cell - 3}
          >
            {label}
          </text>
        ))}
        {days.map((d) => (
          <rect
            key={d.date}
            className={`day seq-${level(d.count, max)}`}
            x={left + d.week * (cell + gap)}
            y={top + d.dow * (cell + gap)}
            width={cell}
            height={cell}
            rx={3}
            onMouseEnter={(e) =>
              show(
                e,
                <>
                  <strong>
                    {new Date(d.date + "T12:00:00Z").toLocaleDateString(
                      undefined,
                      {
                        weekday: "short",
                        month: "short",
                        day: "numeric",
                        year: "numeric",
                        timeZone: "UTC",
                      },
                    )}
                  </strong>
                  <span>
                    {d.count ? `${d.count} songs liked` : "No songs liked"}
                  </span>
                </>,
              )
            }
            onMouseLeave={hide}
            onClick={() => d.count && onSelect?.(d.date)}
            style={{ cursor: d.count && onSelect ? "pointer" : "default" }}
          />
        ))}
      </svg>
      {tooltip}
    </div>
  );
}

/** Rows × columns grid of shaded cells (e.g. weekday × hour, genre × year). */
export function Matrix({
  rows,
  columns,
  values,
  format,
  columnEvery = 1,
  onSelect,
  rowWidth = 92,
}: {
  rows: string[];
  columns: string[];
  values: number[][];
  format: (value: number, row: number, column: number) => React.ReactNode;
  columnEvery?: number;
  onSelect?: (row: number, column: number) => void;
  rowWidth?: number;
}) {
  const { ref, show, hide, tooltip } = useTip();
  const max = Math.max(0, ...values.flat());
  return (
    <div className="chart" ref={ref}>
      <div
        className="matrix"
        style={{
          gridTemplateColumns: `${rowWidth}px repeat(${columns.length}, minmax(0, 1fr))`,
        }}
        role="table"
        aria-label="Heatmap"
      >
        <span />
        {columns.map((c, i) => (
          <span key={c} className="matrix-col" role="columnheader">
            {i % columnEvery === 0 ? c : ""}
          </span>
        ))}
        {rows.map((r, ri) => (
          <React.Fragment key={r}>
            <span className="matrix-row" role="rowheader" title={r}>
              {r}
            </span>
            {columns.map((c, ci) => {
              const value = values[ri][ci];
              const content = (
                <>
                  <strong>
                    {r} · {c}
                  </strong>
                  <span>{format(value, ri, ci)}</span>
                  {onSelect && value > 0 && <small>Click to see songs</small>}
                </>
              );
              return (
                <button
                  key={c}
                  role="cell"
                  className={`matrix-cell seq-${level(value, max)}${onSelect && value > 0 ? " selectable" : ""}`}
                  aria-label={`${r}, ${c}`}
                  onMouseEnter={(e) => show(e, content)}
                  onFocus={(e) => show(e, content)}
                  onMouseLeave={hide}
                  onBlur={hide}
                  onClick={() => value > 0 && onSelect?.(ri, ci)}
                  tabIndex={onSelect && value > 0 ? 0 : -1}
                />
              );
            })}
          </React.Fragment>
        ))}
      </div>
      {tooltip}
    </div>
  );
}

/** Tiny column chart for small multiples; shares a y-scale when `max` is passed. */
export function Spark({
  values,
  labels,
  max,
  unit,
}: {
  values: number[];
  labels: string[];
  max?: number;
  unit: string;
}) {
  const { ref, show, hide, tooltip } = useTip();
  const top = max || Math.max(1, ...values);
  return (
    <div className="chart spark" ref={ref}>
      {values.map((v, i) => (
        <span
          key={labels[i]}
          className="spark-col"
          onMouseEnter={(e) =>
            show(
              e,
              <>
                <strong>{labels[i]}</strong>
                <span>
                  {v} {unit}
                </span>
              </>,
            )
          }
          onMouseLeave={hide}
        >
          <i style={{ height: `${v ? Math.max(6, (v / top) * 100) : 0}%` }} />
        </span>
      ))}
      {tooltip}
    </div>
  );
}

/** Small line chart with point markers for yearly rates. */
export function LineChart({
  points,
  format,
  domain,
}: {
  points: { label: string; value: number | null }[];
  format: (v: number) => string;
  domain?: [number, number];
}) {
  const { ref, show, hide, tooltip } = useTip();
  const [active, setActive] = useState<number>();
  const W = 400,
    H = 150,
    left = 34,
    bottom = 22,
    top = 12;
  const values = points
    .map((p) => p.value)
    .filter((v): v is number => v !== null);
  const [lo, hi] = domain || [0, niceMax(Math.max(1, ...values))];
  const x = (i: number) => left + ((W - left - 10) * (i + 0.5)) / points.length;
  const y = (v: number) =>
    top + (H - top - bottom) * (1 - (v - lo) / (hi - lo || 1));
  const path = points
    .map((p, i) => (p.value === null ? null : `${x(i)},${y(p.value)}`))
    .filter(Boolean)
    .join(" L");
  return (
    <div className="chart" ref={ref}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label={points
          .map(
            (p) => `${p.label}: ${p.value === null ? "none" : format(p.value)}`,
          )
          .join(", ")}
      >
        {[lo, (lo + hi) / 2, hi].map((t) => (
          <g key={t} className="grid">
            <line x1={left} x2={W - 6} y1={y(t)} y2={y(t)} />
            <text x={left - 6} y={y(t) + 4} textAnchor="end">
              {format(t)}
            </text>
          </g>
        ))}
        {path && <path className="line" d={`M${path}`} />}
        {points.map(
          (p, i) =>
            p.value !== null && (
              <circle
                key={p.label}
                className={"dot" + (active === i ? " active" : "")}
                cx={x(i)}
                cy={y(p.value)}
                r={active === i ? 6 : 4}
              />
            ),
        )}
        {points.map((p, i) => (
          <text
            key={p.label}
            className="axis"
            x={x(i)}
            y={H - 6}
            textAnchor="middle"
          >
            {points.length > 8 ? `’${p.label.slice(2)}` : p.label}
          </text>
        ))}
        {points.map((p, i) => (
          <rect
            key={p.label}
            className="hit"
            x={x(i) - (W - left) / points.length / 2}
            y={0}
            width={(W - left) / points.length}
            height={H - bottom}
            onMouseEnter={(e) => {
              setActive(i);
              show(
                e,
                <>
                  <strong>{p.label}</strong>
                  <span>{p.value === null ? "No data" : format(p.value)}</span>
                </>,
              );
            }}
            onMouseLeave={() => {
              setActive(undefined);
              hide();
            }}
          />
        ))}
      </svg>
      {tooltip}
    </div>
  );
}
