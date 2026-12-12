import { tintVars } from "../lib/tintVars.js";
import styles from "./MessageBubble.module.css";

export default function MessageBubble({
  side = "left",
  tint,
  children,
  meta,
  footer,
  maxWidth = "var(--bubble-max)",
  actionsAtRest = false,
}) {
  const isRight = side === "right";
  const tinted = tint ? tintVars(tint) : { background: "var(--fill)" };
  return (
    <div className={`msg-row ${styles.root} ${isRight ? styles.rootRight : styles.rootLeft}`}>
      {meta && (
        <div className={`${styles.meta} ${isRight ? styles.metaRight : ""}`.trim()}>
          {meta}
        </div>
      )}
      <div className={`${styles.bubble} ${tint ? styles.tinted : ""}`.trim()} style={{ maxWidth, ...tinted }}>
        {children}
      </div>
      {footer && (
        <div data-rest={actionsAtRest || undefined} className={`msg-actions ${styles.footer} ${isRight ? styles.footerRight : ""}`.trim()}>
          {footer}
        </div>
      )}
    </div>
  );
}
