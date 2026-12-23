import { useLayoutEffect, useRef, useState } from "react";
import Button from "../../primitives/Button.jsx";
import { useNotify } from "../../primitives/Notification.jsx";
import { Section as DSSection, Group as DSGroup, Field as DSField } from "../../primitives/SettingsLayout.jsx";
export { FieldLine } from "../../primitives/SettingsLayout.jsx";
import { SectionHitProvider, sectionId, settingsMatch, useSectionTitleHit, useSettingsQuery } from "./SettingsNav.jsx";
import { copyText } from "../../lib/clipboard.js";

function useNothingShown(ref, query, hit, children) {
  const [nothing, setNothing] = useState(false);
  useLayoutEffect(() => {
    if (!query || hit) {
      setNothing(false);
      return undefined;
    }
    const root = ref.current;
    if (!root) return undefined;
    const look = () => {
      const rows = Array.from(root.querySelectorAll("[data-settings-row]"));
      setNothing(!root.querySelector("[data-settings-group-hit]") && !rows.some((r) => !r.hidden));
    };
    look();
    if (typeof MutationObserver === "undefined") return undefined;
    const mo = new MutationObserver(look);
    mo.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden"] });
    return () => mo.disconnect();
  }, [query, hit, children]);
  return !!query && !hit && nothing;
}

export function Section({ title, keywords, tooltip, kicker, children }) {
  const query = useSettingsQuery();
  const titleHit = !query || settingsMatch(title, query) || settingsMatch(keywords, query);
  const ref = useRef(null);
  const hidden = useNothingShown(ref, query, titleHit, children);
  return (
    <SectionHitProvider value={!!query && titleHit}>
      <DSSection
        ref={ref}
        id={sectionId(title)}
        label={title}
        kicker={kicker ?? tooltip}
        hidden={hidden}
      >
        {children}
      </DSSection>
    </SectionHitProvider>
  );
}

export function Group({ label, keywords, kicker, children }) {
  const query = useSettingsQuery();
  const sectionHit = useSectionTitleHit();
  const hit = !query || sectionHit || settingsMatch(label, query) || settingsMatch(keywords, query);
  const ref = useRef(null);
  const hidden = useNothingShown(ref, query, hit, children);
  return (
    <SectionHitProvider value={!!query && hit}>
      <DSGroup ref={ref} label={label} kicker={kicker} hidden={hidden} hit={!!query && hit}>
        {children}
      </DSGroup>
    </SectionHitProvider>
  );
}

export function Row({ label, keywords, alignTop, stacked = false, helper, hidden = false, children }) {
  const query = useSettingsQuery();
  const titleHit = useSectionTitleHit();
  const filtered = !!query && !titleHit && !settingsMatch(label, query) && !settingsMatch(keywords, query);
  return (
    <DSField label={label} helper={helper} align={alignTop ? "top" : "center"} stacked={stacked} hidden={hidden || filtered} searchable>
      {children}
    </DSField>
  );
}

export function CopyButton({ value, message }) {
  const notify = useNotify();
  return (
    <Button
      size="sm"
      onClick={async () => {
        if (await copyText(value)) notify({ title: message, kind: "success" });
        else notify({ title: "Couldn’t copy", kind: "danger" });
      }}
    >
      Copy
    </Button>
  );
}
