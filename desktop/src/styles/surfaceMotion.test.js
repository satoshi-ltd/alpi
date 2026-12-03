import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const read = (f) => readFileSync(join(import.meta.dirname, "..", f), "utf8");
const ds = read("styles/design-system.css");
const modal = read("primitives/Modal.module.css");

const frames = (css, name) => css.match(new RegExp(`@keyframes ${name}\\s*\\{([\\s\\S]*?\\})\\s*\\}`))?.[1] ?? "";
const travel = (body) => Number(body.match(/translateY\((?:var\(--menu-dy, )?(-?\d+)px/)?.[1] ?? 0);

describe("surface motion", () => {
  it("dialogs rise 14 px and settle from 0.94 on the surface spring", () => {
    expect(frames(ds, "ds-dialog-in")).toMatch(/from \{[^}]*translateY\(14px\) scale\(0\.94\)/);
    expect(ds).toMatch(/\.anim-dialog\s*\{ animation: ds-dialog-in var\(--dur-surface\) var\(--spring-surface\) both/);
  });

  it("menus unfold from 0.9 at their anchor on the surface spring, and leave on the exit spring with no travel", () => {
    expect(frames(ds, "ds-menu-in")).toMatch(/translateY\(var\(--menu-dy, -4px\)\) scale\(0\.9\)/);
    expect(ds).toMatch(/\.anim-menu\s*\{ animation: ds-menu-in var\(--dur-surface\) var\(--spring-surface\) both/);
    expect(ds).toMatch(/\.anim-menu-out\s*\{ animation: ds-menu-out var\(--dur-spring-exit\) var\(--spring-exit\) both, ds-lift-out var\(--dur-spring-exit\) var\(--spring-exit\) both; pointer-events: none/);
    expect(travel(frames(ds, "ds-menu-out"))).toBe(0);
  });

  it("lets a menu's rows follow it in, 18 ms apart and never later than 90 ms", () => {
    const rows = '.anim-menu :is([role="menuitem"], [role="menuitemradio"], [role="menuitemcheckbox"], [role="option"])';
    const esc = rows.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    expect(ds).toMatch(new RegExp(`${esc} \\{ animation: ds-row-in var\\(--dur-surface\\) var\\(--spring-surface\\) backwards; \\}`));
    const delays = [...ds.matchAll(new RegExp(`${esc}:nth-child\\(([^)]+)\\) \\{ animation-delay: (\\d+)ms; \\}`, "g"))].map((m) => [m[1], Number(m[2])]);
    expect(delays).toEqual([["2", 18], ["3", 36], ["4", 54], ["5", 72], ["n+6", 90]]);
    expect(frames(ds, "ds-row-in")).toMatch(/from \{ opacity: 0; transform: translateY\(-2px\); \}/);
  });

  it("unfolds every anchored menu through the shared entry, the composer's mention list too, from the corner it grows out of", () => {
    const jsx = read("primitives/Composer.jsx");
    const css = read("primitives/Composer.module.css");
    expect(jsx).toMatch(/className=\{`anim-menu \$\{styles\.mentionPopover\}`\} role="listbox"/);
    const rule = css.match(/\.mentionPopover\s*\{([^}]*)\}/)[1];
    expect(rule).toMatch(/--menu-dy: 4px;/);
    expect(rule).toMatch(/transform-origin: bottom left;/);
    expect(rule).not.toMatch(/animation:/);
    for (const f of ["primitives/Popover.jsx", "primitives/ContextMenu.jsx", "primitives/Dropdown.jsx"]) expect(read(f)).toMatch(/anim-menu/);
  });

  it("hands each row back its own opacity once in, so a disabled row stays dimmed", () => {
    const body = frames(ds, "ds-row-in");
    expect(body).not.toMatch(/\bto\s*\{/);
    expect(ds).not.toMatch(/ds-row-in[^;]*\b(both|forwards);/);
  });

  it("drops every delay under reduced motion, so menu rows never trickle in", () => {
    expect(ds).toMatch(/@media \(prefers-reduced-motion: reduce\)\s*\{\s*\*, \*::before, \*::after\s*\{[^}]*animation-delay: 0s !important;/);
  });

  it("lifts every raised surface off the page in its own animation, beside the composited rise and fade", () => {
    expect(ds).toMatch(/@property --lift \{ syntax: "<number>"; inherits: false; initial-value: 1; \}/);
    const rule = ds.match(/\.anim-pop, \.anim-dialog, \.anim-dialog-out, \.anim-menu, \.anim-menu-out, \.lift \{([^}]*)\}/)?.[1] ?? "";
    expect(rule).toMatch(/--shadow-float: var\(--float-edge\), 0 calc\(2px \+ \(var\(--float-y\) - 2px\) \* var\(--lift, 1\)\) var\(--float-blur\) var\(--float-tint\);/);
    expect(rule).toMatch(/--shadow-edge-sm: var\(--shadow-float\);/);
    expect(rule).toMatch(/--shadow-edge-lg: var\(--shadow-float\);/);
    expect(frames(ds, "ds-lift-in")).toMatch(/from \{ --lift: 0; \} to \{ --lift: 1; \}/);
    expect(frames(ds, "ds-lift-out")).toMatch(/from \{ --lift: 1; \} 50% \{ --lift: 0; \} to \{ --lift: 0; \}/);
    expect(frames(modal, "liftOut")).toMatch(/from \{ --lift: 1; \}\s*50% \{ --lift: 0; \}\s*to \{ --lift: 0; \}/);
    for (const name of ["anim-pop", "anim-dialog", "anim-menu"]) {
      expect(ds, name).toMatch(new RegExp(`\\.${name}\\s*\\{ animation: ds-[\\w-]+ var\\(--dur-surface\\) var\\(--spring-surface\\) both, ds-lift-in var\\(--dur-surface\\) var\\(--spring-surface\\) both;`));
    }
    for (const name of ["anim-dialog-out", "anim-menu-out"]) {
      expect(ds, name).toMatch(new RegExp(`\\.${name}\\s*\\{ animation: ds-[\\w-]+ var\\(--dur-spring-exit\\) var\\(--spring-exit\\) both, ds-lift-out var\\(--dur-spring-exit\\) var\\(--spring-exit\\) both;`));
    }
    expect(modal).toMatch(/\.modalClosing\s*\{\s*animation: modalOut var\(--dur-spring-exit\) var\(--spring-exit\) both, liftOut var\(--dur-spring-exit\) var\(--spring-exit\) both;/);
  });

  it("keeps the lift out of every compositable keyframe, so rises and fades stay on the compositor", () => {
    const sheets = [ds, modal];
    for (const css of sheets) {
      for (const [, name, body] of css.matchAll(/@keyframes ([\w-]+)\s*\{([\s\S]*?\})\s*\}/g)) {
        if (/opacity|transform/.test(body)) expect(body, name).not.toMatch(/--lift/);
      }
    }
  });

  it("lifts the surfaces that animate on their own: the closing dialog and every toast", () => {
    expect(read("primitives/Modal.jsx")).toMatch(/closing \? `lift \$\{styles\.modal\}/);
    const toast = read("primitives/Notification.jsx");
    expect(toast).toMatch(/className=\{`lift \$\{styles\.toast\}/);
    expect(toast).toMatch(/ds-notif-in var\(--dur-surface\) var\(--spring-surface\) both, ds-lift-in var\(--dur-surface\) var\(--spring-surface\) both/);
    expect(toast).toMatch(/ds-notif-out var\(--dur-spring-exit\) var\(--spring-exit\) both, ds-lift-out var\(--dur-spring-exit\) var\(--spring-exit\) both/);
  });

  it("unfolds the search bar and every settings popover from their corner like any menu, lifting as they come", () => {
    expect(read("primitives/SearchBar.jsx")).toMatch(/className=\{`anim-menu \$\{styles\.bar\}`\}/);
    expect(read("features/settings/fields/network.jsx").match(/className=\{`anim-menu \$\{styles\.popover\}`\}/g)).toHaveLength(2);
    for (const file of ["features/settings/fields/TcpPortField.jsx", "features/settings/fields/PipelineLimitField.jsx"]) {
      expect(read(file), file).toMatch(/className=\{`anim-menu \$\{styles\.popover\}`\}/);
    }
    expect(read("features/settings/Settings.module.css").match(/\.popover \{([^}]*)\}/)[1]).toMatch(/transform-origin: top left;/);
    expect(read("primitives/SearchBar.module.css").match(/\.bar \{([^}]*)\}/)[1]).toMatch(/transform-origin: top right;/);
  });

  it("leaves no raised float with an animation of its own: floats move only through the shared lifting classes", () => {
    const walk = (dir) => readdirSync(dir).flatMap((n) => {
      const p = join(dir, n);
      return statSync(p).isDirectory() ? walk(p) : /\.css$/.test(n) ? [p] : [];
    });
    const offenders = [];
    for (const file of walk(join(import.meta.dirname, ".."))) {
      const css = readFileSync(file, "utf8").replace(/@keyframes[^{]*\{(?:[^{}]*\{[^}]*\})*[^}]*\}/g, "");
      const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [selector.trim(), body]);
      const floats = new Set();
      for (const [selector, body] of rules) {
        if (/box-shadow:\s*var\(--shadow-(?:float|edge-sm|edge-lg)\)/.test(body)) for (const [, name] of selector.matchAll(/\.([\w-]+)/g)) floats.add(name);
      }
      for (const [selector, body] of rules) {
        const moving = body.match(/animation(?:-name)?:\s*([^;]+)/)?.[1]?.trim();
        if (!moving || moving === "none") continue;
        const classes = [...selector.matchAll(/\.([\w-]+)/g)].map((m) => m[1]);
        if (classes.some((c) => floats.has(c)) && !classes.some((c) => /^anim-/.test(c))) offenders.push(`${file.slice(file.indexOf("src/"))} ${selector}`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("unfolds every auto-positioned settings popover from the corner its placement picked", () => {
    for (const file of ["features/settings/fields/PeersField.jsx", "features/settings/fields/devices.jsx", "features/settings/fields/AddProviderField.jsx"]) {
      expect(read(file), file).toMatch(/\.\.\.menuMotion\(pos\.direction, pos\.align\)/);
    }
    expect(read("features/settings/fields/AddProviderField.jsx")).toMatch(/visibility: pos\.ready \|\| closing \? "visible" : "hidden"/);
    expect(read("features/settings/Settings.module.css").match(/\.popover\.networkPopover \{([^}]*)\}/)[1]).toMatch(/transform-origin: top right;/);
  });

  it("toasts rise 8 px in and sink 4 px out", () => {
    expect(travel(frames(ds, "ds-notif-in"))).toBe(8);
    expect(travel(frames(ds, "ds-notif-out"))).toBe(4);
  });

  it("every exit travels less than its entrance", () => {
    expect(travel(frames(modal, "modalOut"))).toBe(4);
    expect(travel(frames(modal, "modalOut"))).toBeLessThan(travel(frames(ds, "ds-dialog-in")));
    expect(modal).toMatch(/\.modalClosing\s*\{\s*animation: modalOut var\(--dur-spring-exit\) var\(--spring-exit\) both/);
  });

  it("introduces no duration or curve of its own", () => {
    const motion = [ds.match(/\.anim-(?:dialog|menu|menu-out)\s*\{[^}]*\}/g), modal.match(/\.modalClosing\s*\{[^}]*\}/)].flat().join("\n");
    expect(motion).not.toMatch(/\d+ms|cubic-bezier/);
  });

  it("fades the image preview's veil in and out with the shared classes, not an animation of its own", () => {
    const css = read("primitives/ImageLightbox.module.css");
    const jsx = read("primitives/ImageLightbox.jsx");
    expect(css).not.toMatch(/animation:/);
    expect(jsx).toMatch(/closing \? "anim-overlay-out" : "anim-fade"\} \$\{styles\.backdrop\}/);
  });

  it("stops under reduced motion through the global rule", () => {
    expect(ds).toMatch(/@media \(prefers-reduced-motion: reduce\)\s*\{\s*\*, \*::before, \*::after\s*\{\s*animation-duration: 0\.01ms !important/);
  });

  it("leaves the plain fade to the usage tooltip: no window or popover still uses anim-pop", () => {
    const walk = (dir) => readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return walk(path);
      return /\.jsx$/.test(name) && !/\.test\./.test(name) ? [path] : [];
    });
    const users = walk(join(import.meta.dirname, "..")).filter((f) => /anim-pop\b/.test(readFileSync(f, "utf8")));
    expect(users.map((f) => f.split("/src/")[1])).toEqual(["features/settings/Usage.jsx"]);
  });
});
