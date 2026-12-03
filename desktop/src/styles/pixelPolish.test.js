import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = join(import.meta.dirname, "..");
const css = (rel) => readFileSync(join(SRC, rel), "utf8");
const rule = (sheet, selector) => {
  const start = sheet.indexOf(`${selector} {`);
  expect(start, `${selector} rule`).toBeGreaterThanOrEqual(0);
  return sheet.slice(start, sheet.indexOf("}", start));
};

describe("sidebar footer", () => {
  const sidebar = css("features/Sidebar.module.css");
  const version = css("features/VersionButton.module.css");

  it("draws Settings as a 32 px round icon button like its neighbours, with no label", () => {
    expect(sidebar).not.toMatch(/footerLabel|footerTight/);
    const jsx = readFileSync(join(SRC, "features/Sidebar.jsx"), "utf8");
    expect(jsx).toMatch(/aria-label="Settings"/);
    expect(jsx).not.toMatch(/>Settings<\/span>/);
    expect(rule(sidebar, ".footer :global(.ds-tip) .footerIcon")).toMatch(/width: var\(--ctl-32\);\s*height: var\(--ctl-32\)/);
  });

  it("lets the version fill the rest of the row, ending on the same inset the Settings pill starts on", () => {
    expect(rule(sidebar, ".footer > :last-child")).toMatch(/flex:\s*1 1 0/);
    expect(rule(sidebar, ".footer > :last-child")).not.toMatch(/margin-left/);
    const trigger = rule(version, ".trigger");
    expect(trigger).not.toMatch(/margin:/);
    expect(trigger).toMatch(/width:\s*100%/);
    expect(trigger).toMatch(/justify-content:\s*flex-end/);
  });

  it("sizes the version as a 32 px control centred like the icon buttons", () => {
    const trigger = rule(version, ".trigger");
    expect(trigger).toMatch(/height:\s*var\(--ctl-32\)/);
    expect(trigger).toMatch(/align-items:\s*center/);
    expect(trigger).toMatch(/line-height:\s*var\(--lh-tight\)/);
  });

  it("keeps the pin button on a whole pixel inside its wrapper", () => {
    expect(rule(sidebar, ".pinWrap")).toMatch(/display:\s*flex/);
  });
});

describe("connection label", () => {
  it("names the switcher for screen readers only, so the pill stands alone at the top of the sidebar", () => {
    const label = rule(css("features/ConnectionSwitcher.module.css"), ".label");
    expect(label).toMatch(/position:\s*absolute/);
    expect(label).toMatch(/clip-path:\s*inset\(50%\)/);
    expect(label).not.toMatch(/padding/);
  });
});

describe("whole-pixel line boxes", () => {
  it("keeps the chat header meta row at a whole height with one shared line height", () => {
    const sheet = css("styles/design-system.css");
    const row = rule(sheet, ".ds-chat-header .meta-row");
    expect(row).toMatch(/line-height:\s*var\(--lh-tight\)/);
    expect(row).toMatch(/padding:\s*3px 0/);
    expect(rule(sheet, ".ds-chat-header .meta-row .sep")).toMatch(/height:\s*11px/);
  });

  it("gives menu rows the ui leading inside their 40 px minimum", () => {
    expect(rule(css("primitives/Menu.module.css"), ".row")).toMatch(/line-height:\s*var\(--lh-ui\)/);
  });

  it("aligns a menu row caption to the name's baseline", () => {
    expect(rule(css("primitives/Dropdown.module.css"), ".rowMain")).toMatch(/align-items:\s*baseline/);
  });

  it("gives banners, action links, toasts, the welcome hint and the empty model whole-pixel lines", () => {
    expect(rule(css("primitives/Banner.module.css"), ".body")).toMatch(/line-height:\s*var\(--lh-small\)/);
    expect(rule(css("styles/design-system.css"), ".ds-alink, .alink")).toMatch(/line-height:\s*var\(--sp-16\)/);
    expect(rule(css("primitives/Notification.module.css"), ".title,\n.hint")).toMatch(/line-height:\s*var\(--toast-line\)/);
    expect(css("styles/tokens.css")).toMatch(/--toast-line: 20px;/);
    const welcome = css("features/Welcome.module.css");
    expect(rule(welcome, ".hint")).toMatch(/line-height:\s*var\(--sp-16\)/);
    expect(rule(css("pages/ChatPane.module.css"), ".emptyModel")).toMatch(/line-height:\s*var\(--sp-16\)/);
  });
});

describe("approved pixel decisions", () => {
  it("puts the toast stack 32 px from the right and 16 px from the bottom", () => {
    const pile = rule(css("primitives/Notification.module.css"), ".pile");
    expect(pile).toMatch(/bottom:\s*var\(--sp-16\)/);
    expect(pile).toMatch(/right:\s*var\(--sp-32\)/);
    expect(pile).toMatch(/width:\s*min\(var\(--toast-w\), calc\(100vw - var\(--sp-32\) \* 2\)\)/);
  });

  it("draws every status dot on the 6 or 8 px tokens and declares no 7 px dot", () => {
    expect(css("styles/tokens.css")).not.toMatch(/--dot-size/);
    expect(css("styles/tokens.css")).toMatch(/--dot-sm:\s*6px;[^]*--dot-md:\s*8px;/);
    for (const file of ["styles/design-system.css", "primitives/Banner.module.css", "primitives/ConnPill.module.css", "features/ConnectionSwitcher.module.css", "primitives/MarkerCard.module.css", "pages/WorkgroupView.module.css", "pages/WorkgroupsView.module.css", "primitives/Notification.module.css"]) {
      expect(css(file), file).not.toMatch(/dot-size|(width|height):\s*7px/);
    }
    expect(rule(css("primitives/Banner.module.css"), ".dot")).toMatch(/width:\s*var\(--dot-md\);\s*height:\s*var\(--dot-md\)/);
    expect(rule(css("primitives/ConnPill.module.css"), ".dot")).toMatch(/width:\s*var\(--dot-md\)/);
    expect(rule(css("primitives/Notification.module.css"), ".dot")).toMatch(/width:\s*var\(--dot-md\)/);
  });

  it("insets the composer's round buttons 8 px inside the 56 px pill, with no border", () => {
    const body = rule(css("primitives/Composer.module.css"), ".body");
    expect(body).toMatch(/border:\s*0;/);
    expect(body).toMatch(/min-height:\s*var\(--composer-h\)/);
    expect(body).toMatch(/padding:\s*var\(--sp-8\);/);
  });

  it("sets the banner action at the 14 px message size, distinguished by weight", () => {
    const action = rule(css("primitives/Banner.module.css"), ".action");
    expect(action).toMatch(/font-size:\s*var\(--text-small\)/);
    expect(action).toMatch(/font-weight:\s*var\(--fw-semibold\)/);
    expect(rule(css("primitives/Banner.module.css"), ".body")).toMatch(/font-size:\s*var\(--text-small\)/);
    expect(rule(css("styles/design-system.css"), ".ds-alink, .alink")).toMatch(/font-size:\s*var\(--text-ui\)/);
  });

  it("keeps menu and dropdown rows at the 40 px row height", () => {
    const row = rule(css("primitives/Menu.module.css"), ".row");
    expect(row).toMatch(/min-height:\s*var\(--row-h\)/);
    expect(row).toMatch(/padding:\s*var\(--sp-8\) var\(--sp-12\)/);
    expect(row).toMatch(/line-height:\s*var\(--lh-ui\)/);
    expect(css("primitives/Dropdown.module.css")).toMatch(/height:\s*var\(--ctl-32\)/);
    expect(rule(css("primitives/Dropdown.module.css"), ".rowMain")).toMatch(/height:\s*var\(--sp-16\)/);
  });

  it("starts the sidebar section label on the glyph column", () => {
    expect(rule(css("primitives/SectionLabel.module.css"), ".label")).toMatch(/padding-left:\s*0;/);
  });
});

describe("first-run welcome", () => {
  const welcome = css("features/Welcome.module.css");
  const connect = css("primitives/ConnectElsewhere.module.css");

  it("keeps one left edge: 64 px (2 x --sp-32) from the window, one --modal-md column", () => {
    expect(rule(welcome, ".scroll")).toMatch(/padding:\s*var\(--sp-32\) calc\(var\(--sp-32\) \* 2\)/);
    expect(rule(welcome, ".scroll")).toMatch(/overflow-y:\s*auto/);
    const column = rule(welcome, ".column");
    expect(column).toMatch(/width:\s*var\(--modal-md\)/);
    expect(column).toMatch(/align-items:\s*flex-start/);
    expect(column).toMatch(/text-align:\s*left/);
    expect(column).not.toMatch(/margin:\s*0 auto|align-self:\s*center|justify-content:\s*center/);
    expect(rule(welcome, ".welcome")).not.toMatch(/max-width/);
  });

  it("clears the traffic lights with a --titlebar-h strip above a 32 px top padding", () => {
    expect(rule(welcome, ".strip")).toMatch(/flex:\s*0 0 var\(--titlebar-h\)/);
    expect(rule(welcome, ".strip")).toMatch(/height:\s*var\(--titlebar-h\)/);
    expect(css("styles/tokens.css")).toMatch(/--titlebar-h:\s*38px/);
    expect(css("styles/tokens.css")).toMatch(/--modal-md:\s*520px/);
  });

  it("sets the rhythm 24 / 8 / 16 / 24 on whole-pixel lines", () => {
    const jsx = readFileSync(join(SRC, "features/Welcome.jsx"), "utf8");
    expect(jsx).toMatch(/marginTop:\s*"var\(--sp-24\)"/);
    expect(rule(welcome, ".title")).toMatch(/line-height:\s*calc\(var\(--text-display\) \+ var\(--sp-8\)\)/);
    expect(rule(welcome, ".sub")).toMatch(/margin:\s*var\(--sp-8\) 0 0/);
    expect(rule(welcome, ".sub")).toMatch(/line-height:\s*calc\(var\(--sp-16\) \+ var\(--sp-4\)\)/);
    expect(rule(welcome, ".sub.below")).toMatch(/margin-top:\s*var\(--sp-16\)/);
    expect(rule(welcome, ".facts")).toMatch(/margin-top:\s*var\(--sp-16\)/);
    expect(rule(welcome, ".actions")).toMatch(/margin-top:\s*var\(--sp-24\)/);
    expect(rule(welcome, ".actions")).toMatch(/gap:\s*var\(--sp-8\)/);
    expect(rule(welcome, ".command")).toMatch(/margin-top:\s*var\(--sp-8\)/);
    expect(rule(welcome, ".command")).toMatch(/height:\s*var\(--ctl-32\)/);
  });

  it("draws every primary 176 px wide, in the welcome and in the link form", () => {
    expect(rule(welcome, ".primary")).toMatch(/width:\s*176px/);
    expect(rule(connect, ".primary")).toMatch(/width:\s*176px/);
  });

  it("caps the failure log at 12 lines of 16 px inside the column, danger ink, no box", () => {
    const log = rule(welcome, ".log");
    expect(log).toMatch(/max-height:\s*calc\(var\(--sp-16\) \* 12\)/);
    expect(log).toMatch(/line-height:\s*var\(--sp-16\)/);
    expect(log).toMatch(/overflow-y:\s*auto/);
    expect(log).toMatch(/overflow-wrap:\s*anywhere/);
    expect(log).toMatch(/color:\s*var\(--c-danger-text\)/);
    expect(log).not.toMatch(/background|padding/);
  });

  it("sizes the link form: label 11 px, 40 px field, sources 11 over 13 Mono, failure 13 over 11", () => {
    expect(rule(connect, ".label")).toMatch(/font-size:\s*var\(--text-meta\)/);
    expect(rule(connect, ".label")).toMatch(/margin-bottom:\s*var\(--sp-4\)/);
    expect(rule(connect, ".connect .linkInput")).toMatch(/height:\s*var\(--ctl-40\)/);
    expect(rule(connect, ".sourceLabel")).toMatch(/font-size:\s*var\(--text-meta\)/);
    expect(rule(connect, ".sources .sourcePath")).toMatch(/font-size:\s*var\(--text-ui\)/);
    expect(rule(connect, ".sources")).toMatch(/gap:\s*var\(--sp-8\)/);
    expect(rule(connect, ".middle")).toMatch(/margin-top:\s*var\(--sp-16\)/);
    expect(rule(connect, ".failure")).toMatch(/margin-top:\s*var\(--sp-16\)/);
    expect(rule(connect, ".failure strong")).toMatch(/font-size:\s*var\(--text-ui\)/);
    expect(rule(connect, ".failure span")).toMatch(/font-size:\s*var\(--text-meta\)/);
    expect(rule(connect, ".actions")).toMatch(/margin-top:\s*var\(--sp-24\)/);
  });

  it("mounts the sidebar only outside the welcome and lets the single column fill the window", () => {
    const app = readFileSync(join(SRC, "App.jsx"), "utf8");
    expect(app).toMatch(/\{bare \? null : \(\s*<Sidebar/);
    expect(rule(css("App.module.css"), ".bare")).toMatch(/grid-template-columns:\s*1fr/);
  });
});

describe("one content edge per surface", () => {
  it("starts panel headers and panel content on the same 20 px edge", () => {
    expect(css("styles/tokens.css")).toMatch(/--panel-pad-x: 20px;\s*--panel-head-pad: 12px var\(--panel-pad-x\);/);
    expect(rule(css("features/ShortcutsSheet.module.css"), ".body")).toMatch(/padding: var\(--sp-8\) var\(--panel-pad-x\) var\(--sp-24\)/);
    const sessions = css("features/sessions/ManageSessionsModal.module.css");
    expect(rule(sessions, ".toolbar")).toMatch(/padding: var\(--sp-8\) var\(--panel-pad-x\) var\(--sp-12\)/);
    expect(rule(sessions, ".tableWrap")).toMatch(/padding: 0 calc\(var\(--panel-pad-x\) - var\(--sp-12\)\)/);
    expect(rule(sessions, ".footer")).toMatch(/padding: var\(--sp-12\) var\(--panel-pad-x\)/);
    const panels = css("primitives/Panels.module.css");
    expect(rule(panels, ".connList")).toMatch(/padding: var\(--sp-8\) calc\(var\(--panel-pad-x\) - var\(--sp-12\)\)/);
    expect(rule(panels, ".pairFoot")).toMatch(/padding: var\(--sp-16\) var\(--panel-pad-x\)/);
    expect(rule(panels, ".paletteInputWrap")).toMatch(/padding: 0 var\(--panel-pad-x\)/);
    expect(rule(css("features/ActivityPanel.module.css"), ".filters")).toMatch(/padding: var\(--sp-8\) var\(--panel-pad-x\)/);
    const notifications = css("features/NotificationsModal.module.css");
    expect(rule(notifications, ".filters")).toMatch(/padding: var\(--sp-8\) var\(--panel-pad-x\)/);
    expect(rule(notifications, ".keys")).toMatch(/padding: var\(--sp-8\) var\(--panel-pad-x\)/);
    expect(rule(notifications, ".filterCount")).not.toMatch(/margin/);
    const browse = css("primitives/BrowseModal.module.css");
    expect(rule(browse, ".searchWrap")).toMatch(/padding: 0 var\(--panel-pad-x\)/);
    for (const sheet of [browse, css("features/NotificationsModal.module.css")]) {
      expect(rule(sheet, ".list")).toMatch(/padding: var\(--sp-8\)/);
      expect(rule(sheet, ".empty")).toMatch(/padding: var\(--sp-24\) calc\(var\(--panel-pad-x\) - var\(--sp-8\)\)/);
    }
  });

  it("lines the model picker's plan, effort and footer up with its 8 + 12 px rows", () => {
    const picker = css("primitives/ModelPicker.module.css");
    expect(rule(picker, ".modelPickerPop")).toMatch(/--menu-pad-x: calc\(var\(--nest-inset\) \+ var\(--sp-12\)\)/);
    expect(rule(picker, ".modelPickerList")).toMatch(/padding: var\(--nest-inset\)/);
    expect(rule(picker, ".modelPickerOption")).toMatch(/padding: var\(--sp-8\) var\(--sp-12\)/);
    expect(rule(picker, ".modelPickerPlan")).toMatch(/padding: var\(--sp-8\) var\(--menu-pad-x\)/);
    expect(rule(picker, ".modelPickerFooter")).toMatch(/padding: var\(--sp-8\) var\(--menu-pad-x\)/);
    expect(rule(css("primitives/EffortSlider.module.css"), ".effort")).toMatch(/padding: var\(--sp-12\) var\(--menu-pad-x, var\(--sp-16\)\) var\(--sp-16\)/);
  });

  it("centres a session title's single line in its 32 px box", () => {
    expect(rule(css("primitives/EditableSessionTitle.module.css"), ".title")).toMatch(/height: var\(--ctl-32\);\s*line-height: var\(--ctl-32\);/);
  });

  it("keeps a settings value and its actions on one line, the value giving way", () => {
    const settings = css("features/settings/Settings.module.css");
    expect(rule(settings, ".valueRow")).toMatch(/justify-content: flex-end;[^}]*min-width: 0;/);
    expect(settings).toMatch(/\.valueRow > :first-child \{\s*min-width: 0;/);
    expect(settings).toMatch(/\.valueRow > :not\(:first-child\) \{\s*flex-shrink: 0;/);
    expect(rule(settings, ".stackEnd")).toMatch(/flex-direction: column;\s*align-items: flex-end;/);
    expect(rule(settings, ".popover.networkPopover")).toMatch(/left: auto;\s*right: 0;/);
    const detail = readFileSync(join(SRC, "features/settings/ProfileDetail.jsx"), "utf8");
    expect(detail).toMatch(/<Row label="Home">\s*<span className=\{styles\.valueRow\}>/);
    expect(detail).toMatch(/<Row label="Public key"[^>]*>\s*<span className=\{styles\.valueRow\}>/);
    expect(readFileSync(join(SRC, "features/settings/fields/network.jsx"), "utf8")).toMatch(/className=\{current && supportsEndpoints \? styles\.stackEnd : styles\.inlineRow\}/);
  });
});
