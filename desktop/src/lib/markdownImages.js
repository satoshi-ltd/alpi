import { useEffect, useMemo, useReducer, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { renderMarkdown } from "./markdown.js";
import { getImageRoots } from "./imageRoots.js";

const IMG_MIME = {
  png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg",
  webp: "image/webp", gif: "image/gif",
};

const CACHE_MAX_BYTES = 48 * 1024 * 1024;
const cache = new Map();
const drawn = new Map();
let cacheBytes = 0;
const DATA_SRC = /<img\b[^>]*\bdata-src="([^"]+)"/g;

export function _resetThumbCache() {
  cache.clear();
  drawn.clear();
  cacheBytes = 0;
}

export function _thumbCacheStats() {
  return { entries: cache.size, bytes: cacheBytes };
}

function cachedThumb(path) {
  const url = cache.get(path);
  if (url === undefined) return undefined;
  cache.delete(path);
  cache.set(path, url);
  return url;
}

function storeThumb(path, url) {
  const prev = cache.get(path);
  if (prev !== undefined) {
    cacheBytes -= prev.length;
    cache.delete(path);
  }
  cache.set(path, url);
  cacheBytes += url.length;
  for (const [key, value] of cache) {
    if (cacheBytes <= CACHE_MAX_BYTES) break;
    if (key === path || drawn.has(key)) continue;
    cache.delete(key);
    cacheBytes -= value.length;
  }
}

function allPaths(html) {
  const out = [];
  DATA_SRC.lastIndex = 0;
  let m;
  while ((m = DATA_SRC.exec(html))) {
    if (!out.includes(m[1])) out.push(m[1]);
  }
  return out;
}

function holdDrawn(paths) {
  for (const p of paths) drawn.set(p, (drawn.get(p) ?? 0) + 1);
  return () => {
    for (const p of paths) {
      const left = (drawn.get(p) ?? 1) - 1;
      if (left > 0) drawn.set(p, left);
      else drawn.delete(p);
    }
  };
}

function mimeOf(path) {
  return IMG_MIME[path.toLowerCase().split(".").pop()];
}

export function useRenderedMarkdown(source, { keep = true } = {}) {
  const [, force] = useReducer((x) => x + 1, 0);
  const base = useMemo(() => (source ? renderMarkdown(source, { keep }) : ""), [source, keep]);
  const shown = base ? allPaths(base).join("\n") : "";
  const asked = useRef(new Set());
  useEffect(() => {
    if (!shown) return undefined;
    const paths = shown.split("\n");
    const release = holdDrawn(paths);
    const missing = paths.filter((p) => !cache.has(p) && mimeOf(p) && !asked.current.has(p));
    for (const p of missing) asked.current.add(p);
    let alive = true;
    if (missing.length) {
      Promise.all(missing.map((p) =>
        invoke("attachment_thumb", { path: p, mime: mimeOf(p), roots: getImageRoots() })
          .then((url) => { if (url) storeThumb(p, url); })
          .catch(() => {}),
      )).then(() => { if (alive) force(); });
    }
    return () => {
      alive = false;
      release();
    };
  }, [shown]);
  if (!base) return "";
  return base.replace(DATA_SRC, (full, path) => {
    const url = cachedThumb(path);
    return url ? `${full} src="${url}"` : full;
  });
}
