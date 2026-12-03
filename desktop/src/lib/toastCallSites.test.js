import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

const REPO = join(import.meta.dirname, "..", "..", "..");
const ROOTS = [
  ["desktop/src", /(?<![\w.])(?:window\.)?notify(?:Ref\.current)?\??\.?\(/g, /primitives\/Notification\.jsx$|hooks\/useNow\.js$|lib\/tts\.js$|lib\/swr-cache\.js$|hooks\/useProfileDetail\.js$/],
  ["mobile/src", /(?<![\w.])toast\??\.?\(/g, /components\/Toast\.jsx$/],
  ["mobile/app", /(?<![\w.])toast\??\.?\(/g, null],
];

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "node_modules" ? [] : files(path);
    return /\.(jsx?|mjs)$/.test(name) && !/\.test\./.test(name) ? [path] : [];
  });
}

function callsIn(source, pattern) {
  const out = [];
  for (const match of source.matchAll(pattern)) {
    let depth = 0;
    let i = match.index + match[0].length - 1;
    for (; i < source.length; i += 1) {
      const c = source[i];
      if ("([{".includes(c)) depth += 1;
      else if (")]}".includes(c)) {
        depth -= 1;
        if (depth === 0) break;
      } else if ("\"'`".includes(c)) {
        const quote = c;
        for (i += 1; i < source.length && source[i] !== quote; i += 1) if (source[i] === "\\") i += 1;
      }
    }
    out.push(source.slice(match.index, i + 1));
  }
  return out;
}

const sites = ROOTS.flatMap(([root, pattern, skip]) =>
  files(join(REPO, root))
    .filter((path) => !skip || !skip.test(path))
    .flatMap((path) => callsIn(readFileSync(path, "utf8"), pattern).map((call) => ({ where: relative(REPO, path), call }))));

describe("every toast in both clients speaks the one spec", () => {
  it("finds the toasts it checks", () => {
    expect(sites.length).toBeGreaterThan(250);
  });

  it("writes a title and a hint, never the old message, variant or onRetry", () => {
    const offenders = sites.filter(({ call }) => /\b(message|variant|onRetry)\s*:/.test(call)).map(({ where, call }) => `${where}: ${call.slice(0, 80)}`);
    expect(offenders).toEqual([]);
  });

  it("never glues a code prefix to a raw error: an error goes through toastFailed into the hint", () => {
    const glued = /`[^`]*:\s*\$\{\s*(?:String\()?(?:e|err|error|caught)\b/;
    const offenders = sites.filter(({ call }) => glued.test(call)).map(({ where, call }) => `${where}: ${call.slice(0, 80)}`);
    expect(offenders).toEqual([]);
  });

  it("never shows a bare error as the title", () => {
    const bare = /^(?:window\.)?(?:notify|toast)\??\.?\(\s*(?:\{\s*title:\s*)?(?:String\()?(?:e|err|error)(?:\?\.message)?\)?\s*\}?\s*\)$/;
    const offenders = sites.filter(({ call }) => bare.test(call)).map(({ where, call }) => `${where}: ${call.slice(0, 80)}`);
    expect(offenders).toEqual([]);
  });
});
