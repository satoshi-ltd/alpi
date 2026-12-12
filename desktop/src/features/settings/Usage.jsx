import { useState } from "react";
import { fmtTok, formatUsd as usd } from "../../lib/format.js";
import { tintVars } from "../../lib/tintVars.js";
import styles from "./Usage.module.css";
import { usageRangeEmpty } from "../../../../common/emptyCopy.mjs";

export { fmtTok };

const PRICE_IN = 0.15 / 1e6;
const PRICE_OUT = 0.6 / 1e6;
const CHART_H = 104;
const SCALE_HEADROOM = 1.08;

function costOf(d) {
  if (d.cost != null) return d.cost;
  return (d.tokIn || 0) * PRICE_IN + (d.tokOut || 0) * PRICE_OUT;
}

function tokensOf(d) {
  return (d.tokIn || 0) + (d.tokOut || 0);
}

function outShareOf(d) {
  const out = (d.tokOut || 0) * PRICE_OUT;
  const total = (d.tokIn || 0) * PRICE_IN + out;
  return total > 0 ? out / total : 0;
}

export default function Usage({ days = [], accent = "var(--accent)", capLine = null, total30 = null }) {
  const [hover, setHover] = useState(null);
  if (!days.length) return null;

  const today = days.find((d) => d.today) ?? days[days.length - 1];
  const totIn = days.reduce((s, d) => s + (d.tokIn || 0), 0);
  const totOut = days.reduce((s, d) => s + (d.tokOut || 0), 0);
  const totCost = days.reduce((s, d) => s + costOf(d), 0);
  const avg = totCost / days.length;
  const byCost = days.some((d) => (d.cost || 0) > 0);
  const sizeOf = byCost ? costOf : tokensOf;
  const maxSize = Math.max(0, ...days.map(sizeOf));
  const scale = (maxSize || 1) * SCALE_HEADROOM;

  const empty = !days.some((d) => tokensOf(d) > 0 || costOf(d) > 0);
  const capNum = typeof capLine === "number" && capLine > 0 ? capLine : null;
  const todayCost = costOf(today);
  const pctLeft =
    capNum != null ? Math.max(0, Math.round((1 - todayCost / capNum) * 100)) : null;

  return (
    <div className={styles.wrap} style={tintVars(accent, "--u-accent", "--u-lift")}>
      <div className={styles.stats}>
        <div className={styles.stat}>
          <div className={styles.statLabel}>Today</div>
          <div className={`${styles.today} tnum`}>{usd(todayCost)}</div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>Input</div>
          <div className={`${styles.statValue} tnum`}>
            {fmtTok(today.tokIn || 0)}
            <span className={styles.unit}>tok</span>
          </div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>Output</div>
          <div className={`${styles.statValue} tnum`}>
            {fmtTok(today.tokOut || 0)}
            <span className={styles.unit}>tok</span>
          </div>
        </div>
        <div className={styles.stat}>
          <div className={styles.statLabel}>{capNum != null ? "Cap / day" : "Avg / day"}</div>
          <div className={`${styles.statValue} tnum`}>
            {capNum != null ? usd(capNum) : usd(avg)}
            {capNum != null && <span className={styles.unit}>{pctLeft}% left</span>}
          </div>
        </div>
      </div>

      {empty ? (
        <p className={styles.empty}>{usageRangeEmpty(days.length)}</p>
      ) : (
      <div className={styles.chart}>
        <div className={styles.track}>
          {days.map((d, i) => {
            const tok = tokensOf(d);
            const size = sizeOf(d);
            const hasData = tok > 0 || costOf(d) > 0;
            const totalPx = (size / scale) * CHART_H;
            const outPx = byCost
              ? totalPx * outShareOf(d)
              : tok > 0 ? Math.min(totalPx, ((d.tokOut || 0) / scale) * CHART_H) : 0;
            const dim = hover != null && hover !== i;
            return (
              <div
                key={d.iso}
                data-day={d.iso}
                className={styles.col}
                onMouseEnter={() => { if (hasData) setHover(i); }}
                onMouseLeave={() => setHover(null)}
              >
                {hover === i && (
                  <div className={styles.tipAnchor}>
                    <div className={`anim-pop ${styles.tip}`}>
                      <div className={styles.tipDay}>
                        {d.day}
                        {d.today && <span className={styles.tipToday}> · today</span>}
                      </div>
                      <div className={`${styles.tipCost} tnum`}>{usd(costOf(d))}</div>
                      <div className={styles.tipRow}>
                        <span className={`${styles.swatch} ${styles.swatchIn}`} />
                        in
                        <span className={`${styles.tipTok} tnum`}>{fmtTok(d.tokIn || 0)}</span>
                      </div>
                      <div className={styles.tipRow}>
                        <span className={`${styles.swatch} ${styles.swatchOut}`} />
                        out
                        <span className={`${styles.tipTok} tnum`}>{fmtTok(d.tokOut || 0)}</span>
                      </div>
                    </div>
                  </div>
                )}
                <div
                  className={`${styles.bar} ${dim ? styles.dim : ""} ${d.today ? styles.barToday : ""}`}
                  style={{ height: `${Math.max(hasData ? 3 : 0, totalPx)}px` }}
                >
                  <div className={styles.barOut} style={{ height: `${outPx}px` }} />
                  <div className={styles.barIn} />
                </div>
              </div>
            );
          })}
        </div>
        <div className={styles.labels}>
          {days.map((d) => (
            <div
              key={d.iso}
              className={`${styles.dayLabel} ${d.today ? styles.dayLabelToday : ""}`}
            >
              {d.label}
            </div>
          ))}
        </div>
      </div>
      )}

      {empty ? null : (
      <div className={styles.foot}>
        <div className={styles.legend}>
          <span className={`${styles.swatch} ${styles.swatchIn}`} />
          input
          <span className={styles.legendSep} />
          <span className={`${styles.swatch} ${styles.swatchOut}`} />
          output
        </div>
        <div className={`${styles.totals} tnum`}>
          <span>bars by {byCost ? "cost" : "tokens"} · </span>
          {total30
            ? <>30-day total {usd(total30.cost || 0)} · {fmtTok(total30.tokIn || 0)} in / {fmtTok(total30.tokOut || 0)} out</>
            : <>14-day total {usd(totCost)} · {fmtTok(totIn)} in / {fmtTok(totOut)} out</>}
        </div>
      </div>
      )}
    </div>
  );
}
