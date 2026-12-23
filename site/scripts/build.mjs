#!/usr/bin/env node
// Build script for the alpi site. Zero runtime dependencies.
// Reads docs at HEAD from the repo and bakes a static site into site/dist/.

import { ICONS } from '../../common/iconPaths.mjs';
import { fontStacks, monoScale, palettes, radii, typeLadder } from '../../common/tokens.mjs';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync, rmSync, readdirSync, copyFileSync, existsSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { renderMarkdown, parseFrontmatter } from './markdown.mjs';
import { copyButton, copyCss, copyScript } from './copy.mjs';
import { FONT_FILE, SOCIAL_ALT, brandCss, cardSvg, castCss, castHtml, castScript, demoProfiles, familyRow, favicon, honeycomb, liveMark, lockup, profileName, socialSvg, statesHtml, themeScript, thumbnailSvg, twinBadge } from './brand.mjs';

const __dirname = dirname(fileURLToPath(import.meta.url));
const SITE = resolve(__dirname, '..');
const REPO = resolve(SITE, '..');
const DIST = join(SITE, 'dist');
const TPL  = join(SITE, 'templates');

// ── deploy metadata (override with env vars on CI if needed) ────────────────
const SITE_URL    = (process.env.SITE_URL    || 'https://alpi-agent.com').replace(/\/+$/, '');
const SITE_NAME   = process.env.SITE_NAME   || 'alpi';
const SITE_TAGLINE = 'agent infrastructure you run yourself';
const SITE_DESCRIPTION = "alpi runs long-lived agents on machines you own. Every agent gets an Ed25519 identity, its own memory, a deny-by-default permission list and a daily spend ceiling the daemon enforces below the model. ALP links agents across machines with no registry, no central account and no mandatory cloud.";
// 1200×630 — standard OG / Twitter card ratio. Crops cleanly on Twitter, Slack, LinkedIn and Discord previews.
const OG_IMAGE_KEY = createHash('sha256').update(readFileSync(join(SITE, 'assets', 'alpi-social.png'))).digest('hex').slice(0, 8);
const OG_IMAGE = `${SITE_URL}/assets/alpi-social.png?v=${OG_IMAGE_KEY}`;
const OG_IMAGE_W = 1200;
const OG_IMAGE_H = 630;

// ── version (single source of truth: pyproject.toml) ─────────────────────────
const pyproject = readFileSync(join(REPO, 'pyproject.toml'), 'utf8');
const VERSION = (pyproject.match(/^version\s*=\s*"([^"]+)"/m) || [null, '0.0.0'])[1];

const DEMO_JS = readFileSync(join(TPL, 'demo.js'), 'utf8')
  .replace(/\bv?\d+\.\d+\.\d+\b/g, m => (m.startsWith('v') ? 'v' : '') + VERSION)
  .replace('__PROFILES__', () => JSON.stringify(demoProfiles({ reviewer: 'bell', builder: 'pill', librarian: 'pebble' })));
const DEMO_CSS = readFileSync(join(TPL, 'demo.css'), 'utf8');
const contentVersion = (text) => createHash('sha256').update(text).digest('hex').slice(0, 10);
const DEMO_JS_V = contentVersion(DEMO_JS);
const DEMO_CSS_V = contentVersion(DEMO_CSS);

// Desktop version travels separately (released on its own cadence as
// `desktop-vX.Y.Z`). Source of truth: tauri.conf.json — package.json
// and src-tauri/Cargo.toml track the same value but the workflow's
// gate verifies they're aligned.
const tauriConf = readFileSync(join(REPO, 'desktop/src-tauri/tauri.conf.json'), 'utf8');
const DESKTOP_VERSION = JSON.parse(tauriConf).version;
const INSTALL_CMD = 'uv tool install alpi-agent';
const DOCKER_CMD = 'docker pull satoshiltd/alpi:latest';
const APPLE_GLYPH = '<svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor" aria-hidden="true"><path d="M16.1 12.7c0-2.3 1.9-3.4 2-3.5-1.1-1.6-2.8-1.8-3.4-1.8-1.4-.15-2.8.85-3.5.85-.7 0-1.85-.83-3-.81-1.55.02-3 .9-3.8 2.29-1.62 2.81-.41 6.97 1.16 9.25.77 1.11 1.68 2.36 2.88 2.32 1.16-.05 1.6-.75 3-.75s1.79.75 3.01.72c1.24-.02 2.03-1.13 2.79-2.25.88-1.29 1.24-2.54 1.26-2.6-.03-.01-2.41-.93-2.4-3.71zM13.9 5.6c.63-.77 1.06-1.83.94-2.9-.91.04-2.02.61-2.67 1.37-.58.68-1.09 1.77-.95 2.81 1.02.08 2.05-.52 2.68-1.28z"/></svg>';
const ANDROID_GLYPH = '<svg viewBox="0 0 24 24" width="17" height="17" fill="currentColor" aria-hidden="true"><path d="M16.6 9.5l1.6-2.8c.1-.2 0-.4-.1-.5-.2-.1-.4 0-.5.1l-1.6 2.8c-1.2-.55-2.6-.86-4-.86s-2.8.3-4 .86L6.4 6.3c-.1-.2-.3-.2-.5-.1-.2.1-.2.3-.1.5l1.6 2.8C4.7 11 3 13.5 3 16.4h18c0-2.9-1.7-5.4-4.4-6.9zM8 14c-.4 0-.8-.4-.8-.8s.4-.8.8-.8.8.4.8.8-.4.8-.8.8zm8 0c-.4 0-.8-.4-.8-.8s.4-.8.8-.8.8.4.8.8-.4.8-.8.8z"/></svg>';
const DESKTOP_DOWNLOAD_URL = 'https://github.com/satoshi-ltd/alpi/releases/download/desktop-latest/alpi-latest.dmg';
const DESKTOP_RELEASES_URL = `https://github.com/satoshi-ltd/alpi/releases/tag/desktop-v${DESKTOP_VERSION}`;

// ── doc metadata ─────────────────────────────────────────────────────────────
// Order drives prev/next pager and the docs index.
const DOCS = [
  { slug: 'README',       src: 'README.md',             title: 'Overview',      group: 'Start',    sub: "Start here. The public thesis: local-first, user-owned agent infrastructure." },
  { slug: 'INSTALL',      src: 'docs/INSTALL.md',       title: 'Install',       group: 'Start',    sub: "Install with uv or pipx, the update path, uninstall, supported platforms." },
  { slug: 'QUICKSTART',   src: 'QUICKSTART.md',         title: 'Quickstart',    group: 'Start',    sub: 'Install, pick a model, pin a workspace, send a first message, and check health.' },
  { slug: 'PROFILES',     src: 'docs/PROFILES.md',      title: 'Profiles',      group: 'Use alpi', sub: 'The isolation primitive: identity, keys, memory, skills, peers, schedules, and cost.' },
  { slug: 'SKILLS',       src: 'docs/SKILLS.md',        title: 'Skills',        group: 'Use alpi', sub: "Directory contract, frontmatter, the scanner, eligibility gates, secrets." },
  { slug: 'MODELS',       src: 'docs/MODELS.md',        title: 'Models',        group: 'Use alpi', sub: 'Model tiers for tool-heavy agent use: quality, cost/service, and local Ollama.' },
  { slug: 'WORKGROUPS',   src: 'docs/WORKGROUPS.md',    title: 'Workgroups',    group: 'Use alpi', sub: "Briefings, task markers, recipes, pipelines with gates, and how a human steers." },
  { slug: 'ALP',          src: 'docs/ALP.md',           title: 'ALP',           group: 'Connect',  sub: 'Alpi Link Protocol: pinned identity, signed envelopes, peer capabilities, workgroups.' },
  { slug: 'INTEGRATIONS', src: 'docs/INTEGRATIONS.md',  title: 'Integrations',  group: 'Connect',  sub: "Drive a profile or a workgroup from your own code, over the host-plane WebSocket." },
  { slug: 'DEPLOYMENTS',  src: 'docs/DEPLOYMENTS.md',   title: 'Deployments',   group: 'Run it',   sub: "Reference topologies from one laptop to an enterprise mesh, Docker and WSS included." },
  { slug: 'OPERATIONS',   src: 'docs/OPERATIONS.md',    title: 'Operations',    group: 'Run it',   sub: 'Day-2 runbook. Doctor, diagnostics, log rotation, backup, recovery, upgrade.' },
  { slug: 'SECURITY',     src: 'docs/SECURITY.md',      title: 'Security',      group: 'Run it',   sub: 'Two-layer security model. Approval system, SSRF, prompt-injection, sensitive paths. Sandbox.' },
  { slug: 'CONFIG',       src: 'docs/CONFIG.md',        title: 'Configuration', group: 'Run it',   sub: "Every YAML key, what it controls, its default, and when a change takes effect." },
  { slug: 'ARCHITECTURE', src: 'docs/ARCHITECTURE.md',  title: 'Architecture',  group: 'Project',  sub: 'How alpi is built, for contributors: code structure, turn loop, memory, scheduler, MCP.' },
  { slug: 'LICENSE',      src: 'LICENSE',               title: 'License',       group: 'Project',  sub: "Source-available terms: what individuals get free, when a company needs a licence.", raw: true },
];
const DOC_GROUPS = [...new Set(DOCS.map(d => d.group))];
const WORDS_PER_MINUTE = 230;
const readingMinutes = (text) => Math.max(1, Math.round(String(text).split(/\s+/).filter(Boolean).length / WORDS_PER_MINUTE));
for (const d of DOCS) {
  const path = join(REPO, d.src);
  d.minutes = existsSync(path) ? readingMinutes(readFileSync(path, 'utf8')) : 1;
}
const ROADMAP_URL = 'https://github.com/satoshi-ltd/alpi/blob/main/docs/ROADMAP.md';

// ── blog posts ───────────────────────────────────────────────────────────────
// Auto-discovered from site/posts/*.md — no manual registry. Drop a markdown
// file with front-matter (title, date, description, tags, draft?) and it
// publishes on the next build. `draft: true` is skipped.
const POSTS_DIR = join(SITE, 'posts');
function loadPosts() {
  if (!existsSync(POSTS_DIR)) return [];
  const out = [];
  for (const name of readdirSync(POSTS_DIR)) {
    if (!name.endsWith('.md')) continue;
    const raw = readFileSync(join(POSTS_DIR, name), 'utf8');
    const { meta, body } = parseFrontmatter(raw);
    if (meta.draft === true) continue;
    const slug = name.replace(/\.md$/, '');
    const h1 = body.match(/^#\s+(.+?)\s*$/m);
    const title = meta.title || (h1 && h1[1]) || slug;
    out.push({
      slug,
      title,
      date: meta.date || '',
      description: meta.description || '',
      tags: Array.isArray(meta.tags) ? meta.tags : [],
      minutes: readingMinutes(body),
      body,
    });
  }
  // Newest first; ISO dates sort lexically, undated posts sink to the bottom.
  out.sort((a, b) => (b.date || '').localeCompare(a.date || ''));
  return out;
}
const POSTS = loadPosts();

// ── SEO head block — identical shape across every page, just data differs ─
// kind: 'landing' | 'docs-index' | 'doc'
function renderHead({ kind, title, description, path, iconPath, date }) {
  const canonical = `${SITE_URL}${path}`;
  const root = kind === 'landing' ? '' : '../';
  const ogType = (kind === 'doc' || kind === 'post') ? 'article' : 'website';
  const structuredData = renderJsonLd({ kind, title, description, canonical, date });
  return `<meta charset="utf-8" />
<title>${escapeHtml(title)}</title>
<meta name="description" content="${escapeAttr(description)}" />
<meta name="author" content="Satoshi Ltd." />
<meta name="theme-color" content="${palettes.dark.bg}" />
<script src="${root}theme.js?v=${VERSION}"></script>
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1" />
<meta name="generator" content="${SITE_NAME} static build" />
<link rel="canonical" href="${canonical}" />
<link rel="icon" href="${root}favicon.ico" sizes="any" />
<link rel="icon" href="${iconPath}" type="image/svg+xml" />
<link rel="apple-touch-icon" href="${root}apple-touch-icon.png" />
<link rel="mask-icon" href="${iconPath.replace(FAVICON, 'alpi-black.svg')}" color="#14110c" />
<link rel="stylesheet" href="${root}tokens.css?v=${TOKENS_V}" />
<link rel="stylesheet" href="${root}brand.css?v=${VERSION}" />${kind === 'landing' ? `\n<link rel="preload" href="assets/fonts/${FONT_FILE}" as="font" type="font/woff2" crossorigin />` : ''}

<!-- Open Graph -->
<meta property="og:type" content="${ogType}" />
<meta property="og:site_name" content="${SITE_NAME}" />
<meta property="og:title" content="${escapeAttr(title)}" />
<meta property="og:description" content="${escapeAttr(description)}" />
<meta property="og:url" content="${canonical}" />
<meta property="og:locale" content="en_US" />
<meta property="og:image" content="${OG_IMAGE}" />
<meta property="og:image:secure_url" content="${OG_IMAGE}" />
<meta property="og:image:type" content="image/png" />
<meta property="og:image:width" content="${OG_IMAGE_W}" />
<meta property="og:image:height" content="${OG_IMAGE_H}" />
<meta property="og:image:alt" content="${SOCIAL_ALT}" />

<!-- Twitter -->
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="${escapeAttr(title)}" />
<meta name="twitter:description" content="${escapeAttr(description)}" />
<meta name="twitter:image" content="${OG_IMAGE}" />
<meta name="twitter:image:alt" content="${SOCIAL_ALT}" />

${structuredData}`;
}

function escapeHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function escapeAttr(s) {
  return escapeHtml(s).replace(/"/g, '&quot;');
}

// ── JSON-LD structured data ─────────────────────────────────────────────────
function renderJsonLd({ kind, title, description, canonical, date }) {
  const opts = { date };
  const organization = {
    '@type': 'Organization',
    name: 'Satoshi Ltd.',
    url: 'https://www.satoshi-ltd.com/',
  };

  if (kind === 'landing') {
    const blocks = [
      {
        '@context': 'https://schema.org',
        '@type': 'WebSite',
        name: SITE_NAME,
        alternateName: 'alpi agent',
        url: SITE_URL,
        description: SITE_DESCRIPTION,
        publisher: organization,
      },
      {
        '@context': 'https://schema.org',
        '@type': 'SoftwareApplication',
        name: 'alpi',
        applicationCategory: 'DeveloperApplication',
        operatingSystem: 'macOS, Linux, Windows',
        description: SITE_DESCRIPTION,
        url: SITE_URL,
        softwareVersion: VERSION,
        license: 'https://mariadb.com/bsl11/',
        author: organization,
        publisher: organization,
        offers: {
          '@type': 'Offer',
          price: '0',
          priceCurrency: 'USD',
        },
      },
    ];
    return blocks.map(b => `<script type="application/ld+json">${JSON.stringify(b)}</script>`).join('\n');
  }

  if (kind === 'docs-index' || kind === 'blog-index') {
    const data = {
      '@context': 'https://schema.org',
      '@type': kind === 'blog-index' ? 'Blog' : 'CollectionPage',
      name: title,
      description,
      url: canonical,
      isPartOf: { '@type': 'WebSite', name: SITE_NAME, url: SITE_URL },
      publisher: organization,
    };
    return `<script type="application/ld+json">${JSON.stringify(data)}</script>`;
  }

  if (kind === 'post') {
    const data = {
      '@context': 'https://schema.org',
      '@type': 'BlogPosting',
      headline: title,
      description,
      url: canonical,
      inLanguage: 'en',
      ...(opts.date ? { datePublished: opts.date } : {}),
      isPartOf: { '@type': 'Blog', name: `${SITE_NAME} blog`, url: `${SITE_URL}/blog/` },
      author: organization,
      publisher: organization,
    };
    return `<script type="application/ld+json">${JSON.stringify(data)}</script>`;
  }

  // kind === 'doc'
  const data = {
    '@context': 'https://schema.org',
    '@type': 'TechArticle',
    headline: title,
    description,
    url: canonical,
    inLanguage: 'en',
    isPartOf: { '@type': 'WebSite', name: SITE_NAME, url: SITE_URL },
    author: organization,
    publisher: organization,
  };
  return `<script type="application/ld+json">${JSON.stringify(data)}</script>`;
}

function siteTokens(p, lift) {
  const rgb = p.bg.match(/\w\w/g).map(h => parseInt(h, 16)).join(',');
  return {
    '--bg': p.bg, '--bg-rgb': rgb, '--fg': p.ink, '--ink-2': p.ink2, '--muted': p.ink3, '--dim': p.ink4,
    '--line': p.line, '--line-2': p.line2, '--hover': p.hover, '--selected': p.selected,
    '--soft': p.fill, '--pane': p.fill, '--band': p.bgSide, '--panel-bg': p.fill, '--panel-soft': p.fill,
    '--nav-bg': p.bg, '--drawer-bg': p.bg, '--ctrl-bg': p.bgPane,
    '--accent': p.ink, '--accent-wash': p.hover, '--warn': p.dangerText,
    '--prose': p.ink2, '--prose-lead': p.ink, '--code-fg': p.ink, '--code-bg': p.hover,
    '--term-bg': p.fill, '--term-fg': p.ink, '--term-muted': p.ink3,
    '--term-cmd': p.ink, '--term-flag': p.ink2, '--term-string': p.ink2,
    '--mark-eye': p.markEye, '--focus': p.focus, '--lift': lift,
  };
}
const block = (vars) => Object.entries(vars).map(([k, v]) => `${k}:${v}`).join(';');
const px = (n) => `${n}px`;
const DISPLAY = { hero: 'clamp(44px,4.9vw,68px)', headline: 'clamp(34px,4vw,52px)' };
const SHAPE = {
  '--r-xs': px(radii.xs), '--r-control': px(radii.control), '--r-surface': px(radii.surface), '--r-sheet': px(radii.sheet), '--r-pill': px(radii.pill),
  ...Object.fromEntries(Object.entries(typeLadder).map(([k, v]) => [`--t-${k}`, px(v)])),
  '--t-hero': DISPLAY.hero, '--t-headline': DISPLAY.headline, '--t-mono': `${monoScale}em`,
  '--font-sans': fontStacks.sans, '--font-mono': fontStacks.mono,
};
const TOKENS_CSS = `:root{${block(SHAPE)};${block(siteTokens(palettes.dark, 'rgba(0,0,0,.55)'))}}\n:root[data-theme="light"]{${block(siteTokens(palettes.light, 'rgba(20,20,20,.16)'))}}\n`;

const TOKENS_V = contentVersion(TOKENS_CSS);
const FAVICON = 'alpi-favicon.svg';
const ROOT_ICONS = ['favicon.ico', 'apple-touch-icon.png'];

// Same lucide source the desktop app renders, so the toggle can never drift from it.
function lucide(name, className) {
  const body = ICONS[name]
    .map(([tag, attrs]) => `<${tag} ${Object.entries(attrs).map(([k, v]) => `${k}="${v}"`).join(' ')}/>`)
    .join('');
  return `<svg class="${className}" viewBox="0 0 24 24" fill="none" stroke="currentColor" `
    + `stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

const logoSvg = lockup({ height: 34, live: true });
const GITHUB_URL = 'https://github.com/satoshi-ltd/alpi';
const githubIcon = `<svg viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path fill="currentColor" d="M8 0C3.58 0 0 3.67 0 8.2c0 3.62 2.29 6.69 5.47 7.78.4.08.55-.18.55-.4l-.01-1.52c-2.23.5-2.7-1.1-2.7-1.1-.36-.95-.89-1.2-.89-1.2-.73-.51.06-.5.06-.5.8.06 1.23.85 1.23.85.72 1.26 1.88.9 2.34.68.07-.53.28-.9.51-1.1-1.78-.21-3.64-.91-3.64-4.04 0-.9.31-1.62.82-2.2-.08-.21-.36-1.04.08-2.17 0 0 .68-.22 2.2.84A7.42 7.42 0 0 1 8 3.84c.68 0 1.36.09 1.99.28 1.52-1.06 2.2-.84 2.2-.84.44 1.13.16 1.96.08 2.17.51.58.82 1.31.82 2.2 0 3.14-1.87 3.83-3.65 4.03.29.26.54.76.54 1.53l-.01 2.37c0 .22.14.48.55.4A8.12 8.12 0 0 0 16 8.2C16 3.67 12.42 0 8 0Z"/></svg>`;

// ── shared nav component — identical markup on landing + docs + doc pages ──
// kind: 'landing' | 'docs-index' | 'doc'
// opts.current (doc pages): the slug shown as current crumb
// opts.brandHref: link for the brand chip (home-of-section)
// A plain-text licence is hard-wrapped for a 72-column terminal. On the page that
// reads as ragged prose, so rebuild it as a document: the words are untouched,
// only the wrapping is handed back to the browser.
// A reference table is wider than a phone; give it its own scroller instead of
// letting it widen the whole page.
function wrapTables(html) {
  return html.replace(/<table>[\s\S]*?<\/table>/g, m => `<div class="md-table">${m}</div>`);
}

function renderPlainDocument(raw) {
  const e = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const blocks = raw.replace(/\r\n/g, '\n').split(/\n{2,}/).map(b => b.replace(/\s+$/, '')).filter(Boolean);
  const out = [];
  blocks.forEach((block, idx) => {
    const lines = block.split('\n');
    if (/^-{3,}$/.test(lines[0].trim()) && lines.length === 1) { out.push('<hr />'); return; }
    // "Key:   value" rows whose continuations are indented under the value column.
    if (/^[A-Z][A-Za-z ]+:\s+\S/.test(lines[0])) {
      const rows = [];
      for (const line of lines) {
        const m = /^\s/.test(line) ? null : line.match(/^([A-Z][A-Za-z ]+:)\s+(.*)$/);
        if (m) rows.push([m[1].replace(/:$/, ''), [m[2]]]);
        else if (rows.length) rows[rows.length - 1][1].push(line.trim());
      }
      out.push('<dl class="doc-terms">' + rows.map(([k, v]) =>
        `<dt>${e(k)}</dt><dd>${e(v.join(' '))}</dd>`).join('') + '</dl>');
      return;
    }
    // "1. …" clauses with a hanging indent.
    if (/^\d+\.\s/.test(lines[0])) {
      const text = lines.map(l => l.trim()).join(' ').replace(/^\d+\.\s*/, '');
      const n = lines[0].match(/^(\d+)\./)[1];
      out.push(`<p class="doc-clause"><span>${e(n)}.</span> ${e(text)}</p>`);
      return;
    }
    const text = lines.map(l => l.trim()).join(' ');
    // The first line, and any short standalone line, is a section title.
    if (lines.length === 1 && text.length < 60 && !/[.:]$/.test(text)) {
      out.push(`<h2>${e(text)}</h2>`);
      return;
    }
    out.push(`<p>${e(text)}</p>`);
  });
  return out.join('\n');
}

function renderNav(kind, opts = {}) {
  const crumbs = [];
  let brandHref;
  let showMenu = false;

  if (kind === 'landing') {
    brandHref = 'index.html';
    showMenu = true;
  } else if (kind === 'docs-index') {
    brandHref = '../index.html';
    // On /docs/ the DOCS crumb is current AND keeps the bold+highlight
    // "docs-link" treatment so the section label always reads the same way.
    crumbs.push({ label: 'Docs', current: true, docs: true });
  } else if (kind === 'doc') {
    brandHref = '../index.html';
    crumbs.push({ label: 'Docs', href: 'index.html', docs: true });
    crumbs.push({ label: opts.current, current: true });
  } else if (kind === 'apps') {
    // Subpage at the site root — brand goes to landing, crumb shows the section.
    brandHref = 'index.html';
    crumbs.push({ label: 'Apps', current: true, docs: true });
  } else if (kind === 'blog-index') {
    brandHref = '../index.html';
    crumbs.push({ label: 'Blog', current: true, docs: true });
  } else if (kind === 'blog') {
    brandHref = '../index.html';
    crumbs.push({ label: 'Blog', href: 'index.html', docs: true });
    if (opts.current) crumbs.push({ label: opts.current, current: true });
  }

  const crumbsHtml = crumbs.length
    ? `<span class="bp-tail">${crumbs.map(c => {
        const sep = '<span class="bp-sep">/</span>';
        const extra = c.docs ? ' bp-docs' : '';
        const seg = c.current
          ? `<span class="bp-seg bp-current${extra}">${c.label}</span>`
          : `<a href="${c.href}" class="bp-seg${extra}">${c.label}</a>`;
        return sep + seg;
      }).join('')}</span>`
    : '';

  // Menu is only rendered on the landing — paths are relative to the site root.
  const menuLinks = [
    ['#what', 'Profiles'],
    ['#alp', 'Protocol'],
    ['docs/index.html', 'Docs'],
    ['blog/index.html', 'Blog'],
  ];
  const menuHtml = showMenu
    ? `<ul class="nav-menu">${menuLinks.map(([h, l]) => `<li><a href="${h}">${l}</a></li>`).join('')}</ul>`
    : '';
  const burgerHtml = showMenu
    ? `<button class="burger" aria-label="Menu" aria-controls="nav-drawer" aria-expanded="false"><span></span><span></span><span></span></button>`
    : '';
  const getHref = kind === 'landing' ? '#apps' : '../index.html#apps';
  const drawerHtml = showMenu
    ? `<div class="nav-drawer" id="nav-drawer" hidden>
    <ul>${menuLinks.map(([h, l]) => `<li><a href="${h}">${l}</a></li>`).join('')}</ul>
    <a href="${getHref}" class="drawer-get">Get alpi</a>
  </div>`
    : '';

  return `<nav class="top${showMenu ? ' has-menu' : ''}">
  <div class="shell row">
    <div class="brand-lockup">
      <a class="brand" href="${brandHref}" aria-label="alpi — home">
        ${logoSvg}
      </a>${crumbsHtml}
    </div>
    ${menuHtml}
    <div class="nav-actions">
      <button class="theme-btn" type="button" aria-label="Switch theme">${lucide('sun', 'sun')}${lucide('moon', 'moon')}</button>
      <a href="${getHref}" class="nav-get">Get alpi</a>
      ${burgerHtml}
    </div>
  </div>
  ${drawerHtml}
</nav>
<script>
document.addEventListener('click', function (e) {
  var a = e.target.closest && e.target.closest('a.brand');
  if (!a) return;
  // Same page: the wordmark means "back to the top", not a reload.
  if (new URL(a.href, location.href).pathname !== location.pathname) return;
  e.preventDefault();
  window.scrollTo({ top: 0, behavior: 'smooth' });
});
</script>
<script type="module">
import { followPointer } from '${kind === 'landing' ? './' : '../'}gaze.js?v=${VERSION}';
const logo = document.querySelector('nav.top .logo-gaze');
const hero = document.querySelector('.hero');
const fine = matchMedia('(pointer: fine)');
const still = matchMedia('(prefers-reduced-motion: reduce)');
let stop = null;
const sync = () => {
  const on = fine.matches && !still.matches && (!hero || hero.classList.contains('is-away'));
  if (on && !stop) stop = followPointer(logo);
  if (!on && stop) { stop(); stop = null; }
};
if (logo) {
  if (hero) new MutationObserver(sync).observe(hero, { attributes: true, attributeFilter: ['class'] });
  fine.addEventListener('change', sync);
  still.addEventListener('change', sync);
  sync();
}
</script>`;
}

// The footer is a shared component, so it carries its own styles — the landing
// keeps them inline and doc.css never had them, which left 37 pages unstyled.
const FOOTER_CSS = `<style>
footer{background:var(--band);padding:64px 0 48px;margin-top:80px;position:relative;z-index:5}
footer .row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:40px;max-width:960px}
@media(max-width:760px){footer .row{grid-template-columns:1fr 1fr}}
footer h5{font-family:var(--font-sans);font-size:var(--t-small);font-weight:500;color:var(--muted);margin-bottom:16px}
footer ul{list-style:none}
footer li{margin-bottom:10px}
footer a{color:var(--ink-2);text-decoration:none;font-size:var(--t-ui)}
footer a:hover{color:var(--fg)}
footer .sig{margin-top:48px;display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap}
footer .sig .brand{display:inline-block;color:var(--fg);line-height:1}
footer .sig .brand .logo{gap:10px}
footer .sig .brand .logo-mark{height:28px;width:auto}
footer .sig .brand .logo-word{font-size:var(--t-display)}
footer .sig .who{display:flex;align-items:center;gap:13px}
footer .sig .ver{font-family:var(--font-mono);font-size:var(--t-mono);color:var(--muted);background:var(--hover);padding:2px 8px;border-radius:var(--r-control)}
footer .attr{margin-top:20px;font-size:var(--t-small);color:var(--muted)}
footer .attr a{font-size:inherit;color:var(--fg)}
footer .attr a.source{color:var(--muted);text-decoration:underline;text-decoration-color:var(--dim);text-underline-offset:3px}
footer .attr a.source:hover{color:var(--fg)}
@media(max-width:760px){footer .family{gap:6px}}
.theme-btn{display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:var(--r-pill);border:0;background:transparent;color:var(--ink-2);cursor:pointer;transition:background .15s,color .15s}
.theme-btn:hover{background:var(--hover);color:var(--fg)}
.theme-btn svg{width:20px;height:20px;display:block}
.theme-btn .moon{display:none}
:root[data-theme="light"] .theme-btn .sun{display:none}
:root[data-theme="light"] .theme-btn .moon{display:block}
</style>`;

const NAV_CSS = [
  '.nav-get,.drawer-get{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:0 18px;border-radius:var(--r-pill);background:var(--fg);color:var(--bg);font-family:var(--font-sans);font-size:var(--t-ui);font-weight:500;text-decoration:none;white-space:nowrap;transition:background .15s}',
  '.nav-get{margin-left:8px}',
  '.drawer-get{display:flex;min-height:48px}',
  '.nav-get:hover,.drawer-get:hover{background:var(--ink-2)}',
  '.nav-get:focus-visible,.drawer-get:focus-visible{outline:2px solid var(--focus);outline-offset:2px}',
  '@media (max-width:760px){nav.has-menu .nav-get{display:none}}',
  '',
].join('\n');

// ── table of contents — built from the rendered h2s, shown only when a document
// is long enough that scrolling blind is a real cost.
function buildToc(bodyHtml) {
  const heads = [...bodyHtml.matchAll(/<h2 id="([^"]+)">([\s\S]*?)<\/h2>/g)]
    .map(m => ({ id: m[1], text: m[2].replace(/<[^>]+>/g, '').trim() }))
    .filter(h => h.text);
  if (heads.length < 4) return '';
  return `<aside class="toc" aria-label="On this page">
    <p class="toc-h">On this page</p>
    <ol>${heads.map(h => `<li><a href="#${h.id}">${h.text}</a></li>`).join('')}</ol>
  </aside>`;
}

// ── shared footer — one component for every surface. `base` is the path back
// to the site root ('' on the landing, '../' from docs/ and blog/).
function renderFooter(base = '') {
  const abs = h => {
    if (/^(https?:|mailto:)/.test(h)) return h;
    // Landing-section anchors have to travel back to the landing from a sub-page.
    if (h.startsWith('#')) return base ? base + 'index.html' + h : h;
    return base + h;
  };
  const cols = [
    ['Guides', [['docs/INSTALL.html','Install'], ['docs/QUICKSTART.html','Quickstart'], ['docs/PROFILES.html','Profiles'], ['docs/SKILLS.html','Skills'], ['docs/MODELS.html','Models'], ['docs/INTEGRATIONS.html','Integrations']]],
    ['Reference', [['docs/ARCHITECTURE.html','Architecture'], ['docs/ALP.html','ALP specification'], ['docs/CONFIG.html','Configuration'], ['docs/SECURITY.html','Security'], ['docs/OPERATIONS.html','Operations'], ['docs/DEPLOYMENTS.html','Deployments']]],
    ['Project', [['blog/index.html','Blog'], [REPO_FILES.changelog,'Changelog'], [ROADMAP_URL,'Roadmap'], ['docs/LICENSE.html','Licence'], ['mailto:info@satoshi-ltd.com','Commercial use']]],
  ];
  const colHtml = cols.map(([head, links]) => `<div>
        <h5>${head}</h5>
        <ul>${links.map(([h, l]) => `<li><a href="${abs(h)}">${l}</a></li>`).join('')}</ul>
      </div>`).join('\n      ');
  return `${FOOTER_CSS}<footer>
  <div class="shell">
    <div class="row">
      ${colHtml}
    </div>
    <div class="sig">
      <div class="who">
        <a class="brand" href="${base || ''}index.html">${lockup({ height: 28 })}</a>
        <span class="ver">v${VERSION}</span>
      </div>
      ${familyRow(20)}
    </div>
    <p class="attr">By <a href="https://www.satoshi-ltd.com/">Satoshi Ltd.</a> &middot; no telemetry &middot; <a class="source" href="${GITHUB_URL}">source on GitHub</a></p>
  </div>
</footer>`;
}

// ── docs: grouped by what the reader is doing ───────────────────────────────
function renderDocGroups(hrefPrefix = '') {
  return `<div class="doc-groups">${DOC_GROUPS.map(group => `
    <section class="doc-group">
      <h2 class="group-h">${group}</h2>
      <ul>${DOCS.filter(d => d.group === group).map(d => `
        <li><a href="${hrefPrefix}${d.slug}.html"><span class="row-t">${d.title}</span><span class="row-m">${d.minutes} min</span><span class="row-s">${d.sub}</span></a></li>`).join('')}
      </ul>
    </section>`).join('')}
  </div>`;
}

function renderDocRail(current) {
  return DOC_GROUPS.map(group => `<p class="rail-h">${group}</p>
    <ul>${DOCS.filter(d => d.group === group).map(d => d.slug === current
      ? `<li><a href="${d.slug}.html" aria-current="page">${d.title}</a></li>`
      : `<li><a href="${d.slug}.html">${d.title}</a></li>`).join('')}</ul>`).join('');
}

function titleLinkText(html) {
  return html.replace(/<a href="([A-Z_]+)\.html(#[^"]*)?">(<code>)?([A-Za-z_]+)(?:\.md)?(<\/code>)?<\/a>/g, (whole, slug, hash = '', _open, text) => {
    const doc = DOCS.find(d => d.slug === slug);
    if (!doc || text.toUpperCase() !== slug) return whole;
    return `<a href="${slug}.html${hash}">${doc.title}</a>`;
  });
}

// ── helpers ──────────────────────────────────────────────────────────────────
function ensureDir(p) { mkdirSync(p, { recursive: true }); }
function write(p, content) { ensureDir(dirname(p)); writeFileSync(p, content); }
function copyTree(srcDir, destDir) {
  ensureDir(destDir);
  for (const name of readdirSync(srcDir)) {
    const s = join(srcDir, name), d = join(destDir, name);
    if (statSync(s).isDirectory()) copyTree(s, d);
    else copyFileSync(s, d);
  }
}

// Rewrites intra-doc markdown links: .md → .html; keeps anchors; external untouched.
// Files that live in the repo but are deliberately not built as pages.
const REPO_FILES = {
  'changelog': 'https://github.com/satoshi-ltd/alpi/blob/main/CHANGELOG.md',
  'docker/readme': 'https://github.com/satoshi-ltd/alpi/blob/main/docker/README.md',
  'release': 'https://github.com/satoshi-ltd/alpi/blob/main/docs/RELEASE.md',
  'roadmap': ROADMAP_URL,
};

function linkRewrite(url) {
  if (/^(https?:|mailto:|#|\/)/.test(url)) return url;
  // Strip leading ../ segments; keep just the basename.
  const clean = url.replace(/^(\.\/|\.\.\/)+/, '').replace(/^docs\//, '');
  const [path, hash = ''] = clean.split('#');
  const base = path.replace(/\.md$/i, '');
  const known = DOCS.find(d => d.slug.toLowerCase() === base.toLowerCase());
  if (known) return known.slug + '.html' + (hash ? '#' + hash : '');
  const repoFile = REPO_FILES[base.toLowerCase()];
  if (repoFile) return repoFile + (hash ? '#' + hash : '');
  if (url.startsWith('../')) {
    const target = url.replace(/^(\.\.\/)+/, '');
    return `${GITHUB_URL}/${target.split('#')[0].endsWith('/') ? 'tree' : 'blob'}/main/${target}`;
  }
  return url;
}

// Strip YAML front-matter if present (some docs may grow it later).
function stripFrontmatter(src) {
  if (src.startsWith('---\n')) {
    const end = src.indexOf('\n---\n', 4);
    if (end !== -1) return src.slice(end + 5);
  }
  return src;
}

// Strip the first H1 — the page header already shows the title.
function stripFirstH1(src) {
  return src.replace(/^#\s+.+\n+/, '').replace(/^<p align="center">[\s\S]*?<\/p>\n+/, '');
}

// ── doc page template ────────────────────────────────────────────────────────
function docPage(doc, bodyHtml, prev, next) {
  const toc = buildToc(bodyHtml);
  const tocItems = toc ? toc.match(/<ol>[\s\S]*<\/ol>/)[0] : '';
  return `<!doctype html>
<html lang="en">
<head>
${renderHead({
  kind: 'doc',
  title: `${doc.title} — alpi docs`,
  description: `${doc.sub} Part of the alpi documentation (${doc.group}). v${VERSION}.`,
  path: `/docs/${doc.slug}.html`,
  iconPath: '../assets/alpi-favicon.svg',
})}
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400..700&family=Geist+Mono:wght@400..700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../doc.css?v=${VERSION}" />
<link rel="stylesheet" href="../demo.css?v=${DEMO_CSS_V}" />
</head>
<body>

${renderNav('doc', { current: doc.title })}

<main class="shell doc with-rail">
  <nav class="docrail" aria-label="Documentation">${renderDocRail(doc.slug)}</nav>
${toc}
  <details class="docnav-m">
    <summary><span>Docs</span><span class="d">/</span><b>${doc.title}</b></summary>
    <nav aria-label="Documentation">${renderDocRail(doc.slug)}</nav>
  </details>
  <header class="dochead">
    <h1 class="display display-heading">${doc.title}</h1>
    <p class="sub">${doc.sub}</p>
    <div class="meta">
      <span>${doc.group}</span><span class="d">·</span><span>${doc.minutes} min read</span><span class="d">·</span><code class="ver">v${VERSION}</code>
    </div>
  </header>
${tocItems ? `  <details class="toc-m"><summary>On this page</summary>${tocItems}</details>\n` : ''}
  <article id="md-target" class="md">
${bodyHtml}
  </article>

  <nav class="pager">
    ${prev
      ? `<a class="pg prev" href="${prev.slug}.html"><span class="lbl">Previous</span><span class="tt">${prev.title}</span></a>`
      : `<a class="pg prev" href="index.html"><span class="lbl">Back</span><span class="tt">All docs</span></a>`}
    ${next
      ? `<a class="pg next" href="${next.slug}.html"><span class="lbl">Next</span><span class="tt">${next.title}</span></a>`
      : `<a class="pg next" href="index.html"><span class="lbl">Index</span><span class="tt">All docs</span></a>`}
  </nav>
</main>

${renderFooter('../')}

<script src="../doc.js?v=${VERSION}"></script>
<script src="../demo.js?v=${DEMO_JS_V}" defer></script>
</body>
</html>
`;
}

// ── docs index ──────────────────────────────────────────────────────────────
function docsIndexPage() {
  return `<!doctype html>
<html lang="en">
<head>
${renderHead({
  kind: 'docs-index',
  title: 'alpi docs — documentation index',
  description: `Documentation for alpi v${VERSION}: install, a first agent, profiles, skills, models, workgroups, the Alpi Link Protocol, deployment, operations and security.`,
  path: '/docs/',
  iconPath: '../assets/alpi-favicon.svg',
})}
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400..700&family=Geist+Mono:wght@400..700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../doc.css?v=${VERSION}" />
</head>
<body>

${renderNav('docs-index')}

<main class="shell shell-wide docs-index">
  <div class="eyebrow">v${VERSION} · ${DOCS.length} documents</div>
  <h1 class="index-title display display-heading">Documentation</h1>
  <p class="sub">Start with Install and Quickstart; the rest is grouped by what you are doing.</p>
  <nav class="docs-start" aria-label="Start using alpi">
    <a href="INSTALL.html"><span>01 · Install</span><strong>Put alpi on your machine <span aria-hidden="true">→</span></strong></a>
    <a href="QUICKSTART.html"><span>02 · First run</span><strong>Talk to your first agent <span aria-hidden="true">→</span></strong></a>
    <a href="PROFILES.html"><span>03 · Make it yours</span><strong>Give each agent a role <span aria-hidden="true">→</span></strong></a>
  </nav>
${renderDocGroups('')}
</main>

${renderFooter('../')}

<script src="../doc.js?v=${VERSION}"></script>
</body>
</html>
`;
}

function redirectPage(url, title) {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>${title}</title>
<meta name="robots" content="noindex" />
<link rel="canonical" href="${url}" />
<meta http-equiv="refresh" content="0; url=${url}" />
</head>
<body><p><a href="${url}">${title}</a> lives in the repository.</p></body>
</html>
`;
}

// ── blog ─────────────────────────────────────────────────────────────────────
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function formatPostDate(iso) {
  const m = (iso || '').match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return iso || '';
  return `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}`;
}

// Post-aware link rewrite: a `<slug>.md` matching another post resolves within
// /blog/; everything else falls back to the docs/external rewrite.
function postLinkRewrite(url) {
  if (/^(https?:|mailto:|#|\/)/.test(url)) return url;
  const clean = url.replace(/^(\.\/|\.\.\/)+/, '');
  const [path, hash = ''] = clean.split('#');
  const base = path.replace(/\.md$/i, '');
  if (POSTS.some(p => p.slug === base)) return base + '.html' + (hash ? '#' + hash : '');
  return linkRewrite(url);
}

const tagSlug = (tag) => String(tag).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const tagHref = (tag) => `tag-${tagSlug(tag)}.html`;
const shortDate = (iso) => formatPostDate(iso).replace(/, \d{4}$/, '');
const POST_TAGS = (() => {
  const count = new Map();
  for (const post of POSTS) for (const tag of post.tags) count.set(tag, (count.get(tag) || 0) + 1);
  return [...count.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([tag]) => tag);
})();

const TOPIC_CHIPS = 8;

function tagChips(tags, current = null) {
  return tags.map(tag => tag === current
    ? `<span class="chip on" aria-current="page">${escapeHtml(tag)}</span>`
    : `<a class="chip" href="${tagHref(tag)}">${escapeHtml(tag)}</a>`).join('');
}

function renderPostList(posts) {
  if (!posts.length) return `    <p class="sub">No posts yet.</p>`;
  const [lead, ...rest] = posts;
  const leadHtml = `<a class="post-lead" href="${lead.slug}.html">
      <span class="lead-m">Latest · ${escapeHtml(formatPostDate(lead.date))} · ${lead.minutes} min read</span>
      <h2>${escapeHtml(lead.title)}</h2>
      <p>${escapeHtml(lead.description)}</p>
    </a>`;
  const years = [...new Set(rest.map(p => (p.date || '').slice(0, 4)))];
  const yearsHtml = years.map(year => `<section class="post-year">
      <h2 class="group-h">${year || 'Undated'}</h2>
      <ul>${rest.filter(p => (p.date || '').slice(0, 4) === year).map(p => `
        <li><a href="${p.slug}.html"><span class="row-d">${escapeHtml(shortDate(p.date))}</span><span class="row-t">${escapeHtml(p.title)}</span><span class="row-m">${p.minutes} min</span><span class="row-s">${escapeHtml(p.description)}</span></a></li>`).join('')}
      </ul>
    </section>`).join('\n');
  return `${leadHtml}\n${yearsHtml}`;
}

function blogIndexPage(tag = null) {
  const posts = tag ? POSTS.filter(p => p.tags.includes(tag)) : POSTS;
  const heading = tag ? `Posts on ${escapeHtml(tag)}` : 'Notes from the project';
  return `<!doctype html>
<html lang="en">
<head>
${renderHead({
  kind: 'blog-index',
  title: tag ? `alpi blog — ${tag}` : 'alpi blog — posts',
  description: tag
    ? `Posts from the alpi project about ${tag}. ${posts.length} post${posts.length === 1 ? '' : 's'}.`
    : `Writing from the alpi project: positioning, architecture, and how local-first agent infrastructure plays out in practice. ${POSTS.length} post${POSTS.length === 1 ? '' : 's'}.`,
  path: tag ? `/blog/${tagHref(tag)}` : '/blog/',
  iconPath: '../assets/alpi-favicon.svg',
})}
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400..700&family=Geist+Mono:wght@400..700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../doc.css?v=${VERSION}" />
</head>
<body>

${renderNav(tag ? 'blog' : 'blog-index', tag ? { current: escapeHtml(tag) } : {})}

<main class="shell docs-index blog-index">
  <div class="eyebrow">${posts.length} post${posts.length === 1 ? '' : 's'}</div>
  <h1 class="index-title display display-heading">${heading}</h1>
  <p class="sub">On building, running and keeping control of your own agents.</p>
  <nav class="chips" aria-label="Topics">${tag ? '<a class="chip" href="index.html">All</a>' : '<span class="chip on" aria-current="page">All</span>'}${tagChips(tag && !POST_TAGS.slice(0, TOPIC_CHIPS).includes(tag) ? [...POST_TAGS.slice(0, TOPIC_CHIPS), tag] : POST_TAGS.slice(0, TOPIC_CHIPS), tag)}</nav>
${renderPostList(posts)}
</main>

${renderFooter('../')}

<script src="../doc.js?v=${VERSION}"></script>
</body>
</html>
`;
}

function postPage(post, bodyHtml, prev, next) {
  return `<!doctype html>
<html lang="en">
<head>
${renderHead({
  kind: 'post',
  title: `${post.title} — alpi blog`,
  description: post.description || `A post from the alpi blog.`,
  path: `/blog/${post.slug}.html`,
  iconPath: '../assets/alpi-favicon.svg',
  date: post.date || undefined,
})}
<meta name="viewport" content="width=device-width, initial-scale=1" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400..700&family=Geist+Mono:wght@400..700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../doc.css?v=${VERSION}" />
</head>
<body>

${renderNav('blog', { current: escapeHtml(post.title) })}

<main class="shell doc">
  <header class="dochead">
    <h1 class="display display-heading">${escapeHtml(post.title)}</h1>
    ${post.description ? `<p class="sub">${escapeHtml(post.description)}</p>` : ''}
    <div class="meta"><span>${escapeHtml(formatPostDate(post.date))}</span><span class="d">·</span><span>${post.minutes} min read</span>${post.tags.length ? `<span class="chips">${tagChips(post.tags)}</span>` : ''}</div>
  </header>

  <article id="md-target" class="md">
${bodyHtml}
  </article>

  <aside class="post-cta">
    ${twinBadge(40)}
    <div class="eyebrow">Get started</div>
    <h2 class="post-cta-h">Run your own private agent network.</h2>
    <p class="post-cta-sub">Local-first, source-available, no telemetry. Your agents run on machines you already own.</p>
    <div class="cta-row">
      <a class="btn btn-primary" href="${DESKTOP_DOWNLOAD_URL}">${APPLE_GLYPH}Download for macOS</a>
      ${copyButton({ text: INSTALL_CMD, shown: INSTALL_CMD, label: `Copy the install command: ${INSTALL_CMD}`, className: 'btn btn-ghost post-copy' })}
    </div>
    <p class="post-cta-meta">Free for individuals &middot; <a class="link-inline" href="../docs/LICENSE.html">Read the licence &#8594;</a></p>
  </aside>

  <nav class="pager">
    ${prev
      ? `<a class="pg prev" href="${prev.slug}.html"><span class="lbl">Newer</span><span class="tt">${escapeHtml(prev.title)}</span></a>`
      : `<a class="pg prev" href="index.html"><span class="lbl">Back</span><span class="tt">All posts</span></a>`}
    ${next
      ? `<a class="pg next" href="${next.slug}.html"><span class="lbl">Older</span><span class="tt">${escapeHtml(next.title)}</span></a>`
      : `<a class="pg next" href="index.html"><span class="lbl">Index</span><span class="tt">All posts</span></a>`}
  </nav>
</main>

${renderFooter('../')}

<script src="../doc.js?v=${VERSION}"></script>
</body>
</html>
`;
}

const STAGE = [
  ['desktop', 'stage-desk', 1280, 680, 'The alpi desktop app: a chat with doc, one approval waiting'],
  ['phone', 'stage-phone', 410, 864, 'The alpi phone app: the profiles and workgroups on the roster'],
];

function stageHtml() {
  const shots = STAGE.flatMap(([name, cls, w, h, alt]) => ['light', 'dark'].map(mode =>
    `<img class="${cls} shot-${mode}" src="assets/stage-${name}-${mode}.png" width="${w}" height="${h}" alt="${alt}" loading="lazy" decoding="async">`));
  return `<div class="stage">\n      ${shots.join('\n      ')}\n    </div>`;
}

// ── runtime JS (drops renderDoc — docs are pre-rendered at build) ──────────
const runtimeJs = (() => {
  const full = readFileSync(join(TPL, 'doc.js'), 'utf8');
  // Keep everything up to the async function renderDoc declaration.
  const idx = full.indexOf('async function renderDoc');
  const runtime = idx === -1 ? full : full.slice(0, idx).trimEnd();
  return `${runtime.replace("'__COPY_BUTTON__'", JSON.stringify(copyButton({ shown: 'Copy', label: 'Copy code' })))}\n${copyScript()}\n`;
})();

// ── build ────────────────────────────────────────────────────────────────────
console.log(`alpi site build — v${VERSION}`);

// Clean dist
if (existsSync(DIST)) rmSync(DIST, { recursive: true });
ensureDir(DIST);

const fontData = readFileSync(join(SITE, 'assets', 'fonts', FONT_FILE)).toString('base64');
writeFileSync(join(SITE, 'assets', FAVICON), favicon());
writeFileSync(join(SITE, 'assets', 'alpi-brand.svg'), cardSvg({ height: 520, fontData }));
writeFileSync(join(SITE, 'assets', 'alpi-social.svg'), socialSvg({ fontData }));

copyTree(join(SITE, 'assets'), join(DIST, 'assets'));
for (const name of ROOT_ICONS) copyFileSync(join(SITE, 'assets', name), join(DIST, name));
writeFileSync(join(DIST, 'brand.css'), brandCss() + copyCss() + '\n' + NAV_CSS);
writeFileSync(join(DIST, 'tokens.css'), TOKENS_CSS);

writeFileSync(join(DIST, 'theme.js'), themeScript(readFileSync(join(TPL, 'theme.js'), 'utf8')));

// Shared doc.css + baked doc.js
copyFileSync(join(TPL, 'doc.css'), join(DIST, 'doc.css'));
writeFileSync(join(DIST, 'doc.js'), runtimeJs);

writeFileSync(join(DIST, 'demo.css'), DEMO_CSS);
writeFileSync(join(DIST, 'gaze.js'), readFileSync(join(REPO, 'common', 'gaze.mjs'), 'utf8'));
writeFileSync(join(DIST, 'demo.js'), DEMO_JS);

// Landing — inject head, shared nav + docs grid, rewrite version refs
const landingHead = renderHead({
  kind: 'landing',
  title: `alpi — ${SITE_TAGLINE}`,
  description: SITE_DESCRIPTION,
  path: '/',
  iconPath: 'assets/alpi-favicon.svg',
});
const landing = readFileSync(join(TPL, 'landing.html'), 'utf8')
  .replace('<meta charset="utf-8" />\n<!-- SEO_HEAD (injected by build.mjs) -->', landingHead)
  .replace('<!-- NAV (injected by build.mjs) -->', renderNav('landing'))
  .replace('</head>', `<style>\n${castCss()}\n</style>\n</head>`)
  .replace('<!-- HERO_CAST -->', castHtml())
  .replace('<!-- CAST_SCRIPT -->', castScript())
  .replace('<!-- STATES -->', statesHtml())
  .replace('<!-- STAGE -->', stageHtml())
  .replace('<!-- RUNG 1 -->', `<span class="rung-pair inside">${liveMark({ shape: 'bell', state: 'working', size: 32, seed: 'rung1a' })}${liveMark({ shape: 'pebble', state: 'busy', size: 32, seed: 'rung1b' })}</span>`)
  .replace('<!-- RUNG 2 -->', `<span class="rung-pair"><span class="rung-pair inside">${liveMark({ shape: 'bell', state: 'working', size: 32, seed: 'rung2a' })}</span><span class="rung-link" aria-hidden="true">ALP</span><span class="rung-pair inside">${liveMark({ shape: 'clover', state: 'busy', size: 32, seed: 'rung2b' })}</span></span>`)
  .replace('<!-- RUNG 3 -->', honeycomb('bell', 44))
  .replaceAll('<!-- CHECK -->', lucide('check', 'check'))
  .replace('<!-- ICON clock -->', lucide('clock', 'clock'))
  .replace(/<!-- MARK (\w+) (\d+) (\w+) -->/g, (_, shape, size, state) => liveMark({ shape, state, size: Number(size) }))
  .replaceAll('<!-- APPLE -->', APPLE_GLYPH)
  .replace('<!-- ANDROID -->', ANDROID_GLYPH)
  .replace('<!-- COPY_HERO -->', copyButton({ text: INSTALL_CMD, shown: INSTALL_CMD, label: `Copy the install command: ${INSTALL_CMD}`, className: 'btn btn-ghost hero-copy' }))
  .replace('<!-- COPY_PULL_UV -->', copyButton({ text: INSTALL_CMD, shown: INSTALL_CMD, label: `Copy the install command: ${INSTALL_CMD}`, className: 'pullcmd' }))
  .replace('<!-- COPY_PULL_DOCKER -->', copyButton({ text: DOCKER_CMD, shown: DOCKER_CMD, label: `Copy the container command: ${DOCKER_CMD}`, className: 'pullcmd' }))
  .replace('<!-- COPY_SCRIPT -->', copyScript())
  .replace('<!-- BUNDLER_THUMBNAIL -->', `<template id="__bundler_thumbnail" data-bg-color="${palettes.light.bg}">${thumbnailSvg()}</template>`)
  // Match any v<semver> in the landing template so the hero, terminal
  // chrome, and footer all track pyproject.toml regardless of which
  // version the template was last saved with.
  .replace(/\bv\d+\.\d+\.\d+\b/g, `v${VERSION}`)
  .replace('src="demo.js"', `src="demo.js?v=${DEMO_JS_V}"`)
  .replace('gaze.js?v=__VERSION__', `gaze.js?v=${VERSION}`)
  .replace('href="demo.css"', `href="demo.css?v=${DEMO_CSS_V}"`)
  // Desktop version goes AFTER the alpi-version sweep so the regex
  // above doesn't clobber it (desktop ships on its own track).
  .replace('<!-- FOOTER (injected by build.mjs) -->', renderFooter(''))
  .replace(/<!-- PROFILE (\w+) (\d+) (\w+)(?: (\w+))? -->/g, (_, shape, size, name, state) => profileName(shape, name, Number(size), state || ''))
  .replaceAll('<!-- DESKTOP_DOWNLOAD_URL -->', DESKTOP_DOWNLOAD_URL)
  .replaceAll('<!-- DESKTOP_RELEASES_URL -->', DESKTOP_RELEASES_URL)
  .replaceAll('<!-- DESKTOP_RELEASES_URL -->', DESKTOP_RELEASES_URL)
  .replaceAll('<!-- DESKTOP_VERSION -->', `v${DESKTOP_VERSION}`);
write(join(DIST, 'index.html'), landing);

// Docs index
write(join(DIST, 'docs', 'index.html'), docsIndexPage());

// Each doc
for (let k = 0; k < DOCS.length; k++) {
  const doc = DOCS[k];
  const srcPath = join(REPO, doc.src);
  if (!existsSync(srcPath)) {
    console.warn(`  skip ${doc.slug} — missing ${doc.src}`);
    continue;
  }
  const raw = readFileSync(srcPath, 'utf8');
  let body;
  if (doc.raw) {
    body = renderPlainDocument(raw);
  } else {
    body = renderMarkdown(stripFirstH1(stripFrontmatter(raw)), { linkRewrite });
    body = wrapTables(body);
    // The ``<!-- alpi-demo -->`` marker survives Markdown rendering as
    // an escaped paragraph; swap it for the mount node the demo widget
    // hydrates on load.
    body = body.replace(
      /<p>(?:&lt;|<)!--\s*alpi-demo\s*--(?:&gt;|>)<\/p>/g,
      '<div data-alpi-demo class="demo-console"></div>',
    );
  }
  const prev = DOCS[k - 1] || null;
  const next = DOCS[k + 1] || null;
  write(join(DIST, 'docs', `${doc.slug}.html`), docPage(doc, titleLinkText(body), prev, next));
  console.log(`  ${doc.group.padEnd(9)} ${doc.slug.padEnd(14)} ← ${doc.src}`);
}
write(join(DIST, 'docs', 'ROADMAP.html'), redirectPage(ROADMAP_URL, 'alpi roadmap'));

// Blog — auto-discovered posts. Index + one page per post; newest-first pager.
write(join(DIST, 'blog', 'index.html'), blogIndexPage());
for (const tag of POST_TAGS) write(join(DIST, 'blog', tagHref(tag)), blogIndexPage(tag));
for (let k = 0; k < POSTS.length; k++) {
  const post = POSTS[k];
  const body = wrapTables(renderMarkdown(stripFirstH1(post.body), { linkRewrite: postLinkRewrite }));
  const prev = POSTS[k - 1] || null;   // newer
  const next = POSTS[k + 1] || null;   // older
  write(join(DIST, 'blog', `${post.slug}.html`), postPage(post, body, prev, next));
  console.log(`  blog  ${post.slug.padEnd(14)} ← posts/${post.slug}.md`);
}

// sitemap.xml — discoverable URL list for crawlers
const today = new Date().toISOString().slice(0, 10);
const sitemapUrls = [
  { loc: `${SITE_URL}/`, priority: '1.0', changefreq: 'weekly' },
  { loc: `${SITE_URL}/docs/`, priority: '0.9', changefreq: 'weekly' },
  ...DOCS.map(d => ({
    loc: `${SITE_URL}/docs/${d.slug}.html`,
    priority: '0.8',
    changefreq: 'weekly',
  })),
  ...(POSTS.length ? [{ loc: `${SITE_URL}/blog/`, priority: '0.7', changefreq: 'weekly' }] : []),
  ...POSTS.map(p => ({
    loc: `${SITE_URL}/blog/${p.slug}.html`,
    priority: '0.6',
    changefreq: 'monthly',
  })),
  ...POST_TAGS.map(tag => ({
    loc: `${SITE_URL}/blog/${tagHref(tag)}`,
    priority: '0.5',
    changefreq: 'weekly',
  })),
];
const sitemapXml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${sitemapUrls.map(u => `  <url>
    <loc>${u.loc}</loc>
    <lastmod>${today}</lastmod>
    <changefreq>${u.changefreq}</changefreq>
    <priority>${u.priority}</priority>
  </url>`).join('\n')}
</urlset>
`;
write(join(DIST, 'sitemap.xml'), sitemapXml);

// robots.txt — allow all, point at sitemap
const robotsTxt = `User-agent: *
Allow: /

Sitemap: ${SITE_URL}/sitemap.xml
`;
write(join(DIST, 'robots.txt'), robotsTxt);

console.log(`  sitemap.xml (${sitemapUrls.length} urls)`);
console.log(`  robots.txt`);
console.log(`done → ${DIST}`);
