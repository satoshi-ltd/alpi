import { fmtTok } from './format.mjs';
import { MODEL_CATALOG } from './modelCatalog.mjs';
import { modelLabel, modelProvider, runsOnPlan } from './modelLabel.mjs';

const SAME_MODEL_SUFFIXES = new Set(['nitro', 'floor', 'online', 'exacto']);

export function catalogEntry(id) {
  if (typeof id !== 'string') return null;
  const key = runsOnPlan(id) ? `openai/${id.trim().split('/').slice(1).join('/')}` : id.trim();
  if (MODEL_CATALOG[key]) return MODEL_CATALOG[key];
  const cut = key.lastIndexOf(':');
  if (cut < 0 || !SAME_MODEL_SUFFIXES.has(key.slice(cut + 1))) return null;
  const base = MODEL_CATALOG[key.slice(0, cut)];
  if (!base) return null;
  const { price, ...sameModel } = base;
  return sameModel;
}

const money = (n) => {
  const r = Number(n.toFixed(2));
  return `$${Number.isInteger(r) ? r : r.toFixed(2)}`;
};

export function priceLabel(id, entry = catalogEntry(id)) {
  if (runsOnPlan(id)) return 'on your plan';
  const price = entry?.price;
  if (!Array.isArray(price) || price.length !== 2) return '';
  if (price[0] === 0 && price[1] === 0) return 'free';
  return `${money(price[0])} · ${money(price[1])} / 1M`;
}

export function modelFacts(id, provider = modelProvider(id), name = modelLabel(id)) {
  const entry = catalogEntry(id);
  const rows = [
    { key: 'provider', label: 'Provider', value: provider },
    { key: 'model', label: 'Model', value: name, mono: true },
  ];
  if (entry?.ctx > 0) rows.push({ key: 'context', label: 'Context', value: fmtTok(entry.ctx) });
  if (entry?.input?.length) rows.push({ key: 'input', label: 'Input', value: entry.input.join(', ') });
  const price = priceLabel(id, entry);
  if (price) rows.push({ key: 'price', label: 'Price', value: price });
  return rows.filter((r) => r.value);
}

export function modelFactsLine(id) {
  const entry = catalogEntry(id);
  const price = priceLabel(id, entry);
  return [
    entry?.ctx > 0 ? fmtTok(entry.ctx) : '',
    entry?.input?.length ? entry.input.join(', ') : '',
    price === 'on your plan' ? 'plan' : price,
  ].filter(Boolean).join(' · ');
}
