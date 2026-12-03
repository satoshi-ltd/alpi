import { createElement, useState } from "react";
import { canonicalIcon, iconElements, morphFor, SPINNING } from "../../../common/iconMorphs.mjs";
import { iconPx, iconStroke } from "./Icon.jsx";
import styles from "./MorphIcon.module.css";

function shapes(els, keyPrefix, extra = () => null) {
  return els.map(([tag, attrs], i) => createElement(tag, { key: `${keyPrefix}${i}`, ...attrs, ...extra(i) }));
}

function Glyph({ name, children }) {
  return SPINNING.has(canonicalIcon(name)) ? <g className={styles.spin}>{children}</g> : children;
}

export default function MorphIcon({ name, size = "sm", className = "", style = null, ...rest }) {
  const [state, setState] = useState({ from: null, to: name, n: 0 });
  if (state.to !== name) setState({ from: state.to, to: name, n: state.n + 1 });
  const from = state.from && state.to === name ? state.from : null;
  const toEls = iconElements(name);
  if (!toEls) return null;
  const fromEls = from ? iconElements(from) : null;
  const spec = fromEls ? morphFor(from, name) : null;
  const px = iconPx(size);
  const vars = spec && {
    "--morph-ease": `var(--spring-${spec.spring === "pop" ? "pop" : "surface"})`,
    "--morph-dur": spec.spring === "pop" ? "var(--dur-pop)" : "var(--dur-morph)",
  };
  const drawn = spec ? spec.draw : {};
  const settle = () => setState((s) => (s.n === state.n ? { ...s, from: null } : s));
  return (
    <svg
      {...rest}
      viewBox="0 0 24 24"
      width={px}
      height={px}
      fill="none"
      stroke="currentColor"
      strokeWidth={iconStroke(px, 24)}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`${styles.icon} ds-icon ${className}`.trim()}
      style={{ ...vars, ...style }}
      aria-hidden="true"
      data-icon={name}
      data-morph={spec ? `${canonicalIcon(from)}>${canonicalIcon(name)}` : undefined}
      onAnimationEnd={spec ? settle : undefined}
    >
      {fromEls && (
        <g key={`from${state.n}`} className={styles.leave} style={{ "--s": spec.leaveScale, "--r": `${spec.leaveRotate}deg` }}>
          <Glyph name={from}>{shapes(fromEls, "f")}</Glyph>
        </g>
      )}
      <g
        key={`to${state.n}`}
        className={spec ? styles.enter : undefined}
        style={spec ? { "--s": spec.enterScale, "--r": `${spec.enterRotate}deg` } : undefined}
      >
        <Glyph name={name}>{shapes(toEls.filter((_, i) => !(i in drawn)), "t")}</Glyph>
      </g>
      {Object.entries(drawn).map(([i, len]) => {
        const [tag, attrs] = toEls[Number(i)];
        return createElement(tag, { key: `d${state.n}-${i}`, ...attrs, className: styles.draw, style: { "--len": len, strokeDasharray: len } });
      })}
    </svg>
  );
}
