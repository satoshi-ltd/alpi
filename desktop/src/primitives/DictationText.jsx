import { useLayoutEffect, useRef } from "react";
import styles from "./DictationText.module.css";

export default function DictationText({ draft = "", live }) {
  const box = useRef(null);
  const said = [draft.replace(/\s+$/, ""), live.final].filter(Boolean).join(" ");
  useLayoutEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [said, live.open]);
  return (
    <div ref={box} className={styles.text} data-dictation-text="">
      {said}
      {said && live.open ? " " : ""}
      {live.open ? <span className={styles.open}>{live.open}</span> : null}
    </div>
  );
}
