import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const read = (file) => readFileSync(join(import.meta.dirname, "..", file), "utf8");
const rule = (css, selector) => css.match(new RegExp(`(?:^|\\n)${selector.replace(/[.\[\]="()]/g, "\\$&")}\\s*\\{([^{}]*)\\}`))?.[1] ?? "";

describe("message actions", () => {
  const ds = read("styles/design-system.css");

  it("reveals actions on focus within as well as hover, and at rest when marked", () => {
    expect(ds).toMatch(/\.msg-row:hover \.msg-actions,\s*\.msg-row:focus-within \.msg-actions,\s*\.msg-actions\[data-rest\]\s*\{\s*opacity:\s*1;/);
  });
});

describe("sidebar selection and muted rows", () => {
  const ds = read("styles/design-system.css");

  it("marks the chosen row with the selected fill alone, no bar, and rings keyboard focus inside the row", () => {
    expect(ds).toMatch(/\.ds-sb-row\[data-sel\]:hover, \.sb-row\[data-sel\]:hover \{\s*background: var\(--selected\);\s*\}/);
    expect(ds).not.toMatch(/inset 3px 0 0|--row-accent/);
    expect(ds).toMatch(/\.ds-sb-row:focus-visible, \.sb-row:focus-visible \{\s*outline-offset: var\(--focus-inset\);/);
    expect(ds).toMatch(/\.sb-name\.is-sel \{ font-weight: var\(--fw-medium\); color: var\(--ink\); \}/);
  });

  it("never fades a row with opacity", () => {
    expect(ds).not.toMatch(/\.(?:ds-)?sb-row\[data-(?:state|muted)[^{]*\{[^}]*opacity/);
    expect(read("primitives/SidebarRow.jsx")).not.toMatch(/opacity/);
  });

  it("keeps muted names on the secondary ink at full opacity", () => {
    expect(ds).toMatch(/\.ds-sb-row\[data-state="paused"\] \.sb-name,[^{]*\{\s*font-weight: var\(--fw-regular\);\s*color: var\(--ink-3\);/);
  });
});

describe("hit areas", () => {
  const sidebar = read("features/Sidebar.module.css");

  it("gives the footer icon buttons a 32 px target", () => {
    expect(rule(sidebar, ".footer :global(.ds-tip) .footerIcon")).toMatch(/width:\s*var\(--ctl-32\);\s*height:\s*var\(--ctl-32\)/);
  });

  it.each([".pinButton", ".searchClose"])("gives %s at least 24 px", (selector) => {
    expect(rule(sidebar, selector)).toMatch(/width:\s*var\(--sp-24\);\s*height:\s*var\(--sp-24\)/);
  });

  it("makes a section's plus the footer's own icon button, its glyph on the edge the rows end on", () => {
    expect(rule(sidebar, ":global(.ds-tip) .sectionAdd")).toMatch(/width:\s*var\(--ctl-32\);\s*height:\s*var\(--ctl-32\);\s*margin-inline-end:\s*calc\(\(var\(--icon-sm\) - var\(--ctl-32\)\) \/ 2\);/);
    const jsx = readFileSync(join(import.meta.dirname, "..", "features/Sidebar.jsx"), "utf8");
    const add = jsx.match(/function SectionAddButton[\s\S]*?\n\}/)[0];
    expect(add).toMatch(/<Tip text=\{tip\} side="r" escape>/);
    expect(add).toMatch(/<IconBtn size="sm" onClick=\{onClick\} aria-label=\{ariaLabel\} className=\{styles\.sectionAdd\}>/);
    expect(add).toMatch(/<Icon name="plus" size="sm" \/>/);
  });
});
