import { platformKeys } from "../lib/platform.js";
import { useEffect, useRef } from "react";
import { I, Icon, Tip } from "./index.js";
import styles from "./SearchBar.module.css";
import { isComposing } from "../lib/composition.js";

export default function SearchBar({
  query,
  setQuery,
  total,
  currentIndex,
  onNext,
  onPrev,
  onClose,
}) {
  const inputRef = useRef(null);

  useEffect(() => {
    inputRef.current?.focus();
    inputRef.current?.select();
  }, []);

  function onKeyDown(e) {
    if (isComposing(e)) return;
    if (e.key === "Escape") {
      e.preventDefault();
      onClose();
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      if (e.shiftKey) onPrev();
      else onNext();
    }
  }

  const noHits = query && total === 0;
  const counter = !query ? "" : noHits ? "no hits" : `${currentIndex + 1}/${total}`;

  return (
    <div data-search-skip="1" role="search" className={`anim-menu ${styles.bar}`}>
      <I.Search className={styles.leadIcon} />
      <input
        ref={inputRef}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Find in transcript…"
        spellCheck={false}
        autoCapitalize="off"
        className={styles.input}
      />
      <span className={`mono tnum ${styles.counter} ${noHits ? styles.danger : ""}`}>
        {counter}
      </span>
      <Tip text={platformKeys("Previous · ⇧↵")} side="r">
        <button
          type="button"
          className={`iconbtn ${styles.iconbtn}`}
          onClick={onPrev}
          disabled={total === 0}
          aria-label="Previous match"
        >
          <Icon name="chevron-up" className={styles.chev} />
        </button>
      </Tip>
      <Tip text="Next · ↵" side="r">
        <button
          type="button"
          className={`iconbtn ${styles.iconbtn}`}
          onClick={onNext}
          disabled={total === 0}
          aria-label="Next match"
        >
          <Icon name="chevron-down" className={styles.chev} />
        </button>
      </Tip>
      <Tip text="Close · esc" side="r">
        <button
          type="button"
          className={`iconbtn ${styles.iconbtn}`}
          onClick={onClose}
          aria-label="Close search"
        >
          <I.X />
        </button>
      </Tip>
    </div>
  );
}
