import { useEffect, useRef, useState } from "react";
import { DEFAULT_SHAPE, FALLBACK_ACCENT, SHAPE_IDS, shapeOf } from "../../../common/shapes.mjs";
import { ACCENTS, pairName, selectedAccent } from "../../../common/accents.mjs";
import { LINE_UP_LABEL, alikeWords, lineUp, lineUpWords, lookAlike } from "../../../common/lookAlike.mjs";
import { profileLabel } from "../lib/profile-display.js";
import ActionLink from "./ActionLink.jsx";
import Eyebrow from "./Eyebrow.jsx";
import Fold from "./Fold.jsx";
import IconBtn from "./IconBtn.jsx";
import Selectish from "./Selectish.jsx";
import { useDismissOnOutside } from "../hooks/useDismissOnOutside.js";
import useExit from "../hooks/useExit.js";
import styles from "./AppearancePicker.module.css";

const HEX_RE = /^#[0-9a-f]{6}$/i;

export default function AppearancePicker({ shape, accent, profileName = "", team = [], onChange }) {
  const [open, setOpen] = useState(false);
  const { mounted, closing } = useExit(open);
  const [hex, setHex] = useState(accent || FALLBACK_ACCENT);
  const ref = useRef(null);

  useDismissOnOutside({ open, onClose: () => setOpen(false), wrapRef: ref });

  useEffect(() => {
    setHex(accent || FALLBACK_ACCENT);
  }, [accent]);

  const id = shapeOf(shape);
  const colour = accent || FALLBACK_ACCENT;
  const name = pairName(id, colour);
  const swatch = selectedAccent(colour);
  const row = lineUp(team, profileName, { shape: id, accent: colour });
  const alike = lookAlike(team, profileName, { shape: id, accent: colour });
  const isValidHex = HEX_RE.test(hex);

  const pickColour = (c) => {
    setHex(c);
    onChange?.({ accent: c });
  };

  return (
    <span ref={ref} className={styles.wrap}>
      <Selectish
        leading={<Fold shape={id} color={colour} />}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
      >
        {name}
      </Selectish>
      {mounted && (
        <div className={`${closing ? "anim-menu-out" : "anim-menu"} ${styles.popover}`} inert={closing || undefined}>
          <Eyebrow>Shape</Eyebrow>
          <div className={styles.objects}>
            {SHAPE_IDS.map((candidate) => {
              const sel = candidate === id;
              return (
                <IconBtn
                  key={candidate}
                  tip={candidate}
                  tipSide="up"
                  aria-label={candidate}
                  aria-pressed={sel}
                  onClick={() => onChange?.({ shape: candidate })}
                  className={`${styles.object} ${sel ? styles.selected : ""}`}
                >
                  <Fold shape={candidate} color={colour} size={28} />
                </IconBtn>
              );
            })}
          </div>
          <Eyebrow>Colour</Eyebrow>
          <div className={styles.colours}>
            {ACCENTS.map(([label, c]) => {
              const sel = swatch === c;
              return (
                <IconBtn
                  key={c}
                  tip={`${label} · ${c}`}
                  tipSide="up"
                  aria-label={`${label} ${c}`}
                  aria-pressed={sel}
                  onClick={() => pickColour(c)}
                  className={`${styles.colour} ${sel ? styles.selected : ""}`}
                >
                  <span
                    className={styles.chip}
                    style={{ background: c }}
                  />
                </IconBtn>
              );
            })}
          </div>
          <input
            value={hex}
            onChange={(e) => {
              setHex(e.target.value);
              if (HEX_RE.test(e.target.value)) onChange?.({ accent: e.target.value }, { typed: true });
            }}
            className={`field field-mono ${styles.hexInput}`}
            placeholder="#hex"
            spellCheck={false}
            aria-label="accent hex"
          />
          {!isValidHex && hex.length > 0 && (
            <div className={styles.hexError}>must be 6-digit #hex</div>
          )}
          <div className={styles.preview}>
            <Fold shape={id} color={colour} size={40} />
            <span className={styles.previewName}>{name.charAt(0).toUpperCase() + name.slice(1)}</span>
          </div>
          {row && (
            <>
              <Eyebrow>{LINE_UP_LABEL}</Eyebrow>
              <div className={styles.lineUp} role="img" aria-label={lineUpWords(row, profileLabel)}>
                {row.map((p) => (
                  <span key={p.name} title={profileLabel(p.name)} className={`${styles.place} ${p.mine ? styles.mine : ""}`} data-mine={p.mine || undefined}>
                    <Fold shape={p.shape} color={p.accent || FALLBACK_ACCENT} still />
                  </span>
                ))}
              </div>
            </>
          )}
          <span className={styles.alike} role="status">{alike && <>{alikeWords(alike)[0]}<b>{alike.name}</b>{alikeWords(alike)[1]}</>}</span>
          <ActionLink onClick={() => onChange?.({ shape: DEFAULT_SHAPE })}>{`Reset to ${DEFAULT_SHAPE}`}</ActionLink>
        </div>
      )}
    </span>
  );
}
