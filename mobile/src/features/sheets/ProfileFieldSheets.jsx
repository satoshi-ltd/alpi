import { useEffect, useMemo, useRef, useState } from 'react';
import { Linking, ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { radii, space } from '../../theme/tokens';

import { useConfirm } from '../../components/ConfirmProvider';
import { Field } from '../../components/Field';
import { PickerRow } from '../../components/PickerRow';
import { Pill } from '../../components/Pill';
import { Row, RowSeparator, SectionHeader } from '../../components/Row';
import { Sheet } from '../../components/Sheet';
import { useToast } from '../../components/Toast';
import { nextSheetValue } from '../../lib/sheet-value';
import { useOllamaModels } from '../../hooks/useDaemonData';
import { useEndpoint } from '../../lib/EndpointContext';
import { modelFactsLine } from '../../../../common/modelFacts.mjs';
import { distinctModelLabels } from '../../../../common/modelLabel.mjs';
import { CHATGPT_USAGE_URL } from '../../lib/chatgptPlan';
import { PROFILE_MODEL, modelLabel, modelProvider, runsOnPlan } from '../../lib/modelLabel';
import { VOICE_SHORTLIST } from '../../lib/voices';
import { LEGACY_EFFORTS } from '../../../../common/reasoningEfforts.mjs';
import { EffortSlider } from '../../components/EffortSlider';
import {
  currentlyPlayingVoice,
  playVoicePreview,
  stopVoicePreview,
  subscribeVoicePreview,
} from '../../lib/voicePreview';
import { useTheme } from '../../theme/ThemeContext';
import { Busy } from '../../components/Busy';
import { ListSkeleton } from '../../components/ListSkeleton';
import { Spinner } from '../../components/Spinner';
import { code } from '../../theme/code';
import { profileLabel } from '../../lib/profileName';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export function budgetError(value) {
  const text = String(value ?? '').trim();
  if (!text) return null;
  const n = Number(text);
  return Number.isFinite(n) && n >= 0 ? null : 'Enter a number, or leave it empty for no cap';
}

export function BudgetSheet({ open, onClose, profileName, initialValue, onSave }) {
  const toast = useToast();
  const [value, setValue] = useState(initialValue != null ? String(initialValue) : '');
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (open) setValue(initialValue != null ? String(initialValue) : '');
  }, [open, initialValue]);
  const error = budgetError(value);
  const save = async () => {
    if (error) return;
    setSaving(true);
    try {
      await onSave?.(value.trim());
      toast({ title: value.trim() ? 'Budget saved' : 'Budget cap removed', kind: 'success' });
      onClose?.();
    } catch (e) {
      toast(toastFailed('Couldn’t save the budget', e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Daily budget"
      subtitle={`@${profileLabel(profileName ?? '')} · per-day spend cap`}
      primaryAction={{ label: value.trim() ? 'Save cap' : 'Remove cap', onPress: save, disabled: !!error, loading: saving }}
    >
      <View style={{ paddingHorizontal: space.s7, paddingVertical: space.s8, gap: space.s7 }}>
        <Field label="USD per day" value={value} onChangeText={setValue} keyboardType="decimal-pad" mono helper="Cost stops the agent at this number · empty = no cap" error={error} />
      </View>
    </Sheet>
  );
}

export function ReasoningEffortSheet({ open, onClose, initialValue, onSave, modelRow = null, levels = LEGACY_EFFORTS, accent = null }) {
  const toast = useToast();
  const [value, setValue] = useState(initialValue ?? '');
  const saving = useRef(Promise.resolve());
  const latest = useRef(0);
  const confirmed = useRef(initialValue ?? '');
  useEffect(() => {
    if (!open) return;
    setValue(initialValue ?? '');
    confirmed.current = initialValue ?? '';
  }, [open, initialValue]);
  const pick = (next) => {
    const ticket = ++latest.current;
    setValue(next);
    saving.current = saving.current.then(() => onSave?.(next)).then(
      () => { confirmed.current = next; },
      (e) => {
        toast(toastFailed('Couldn’t save', e));
        if (ticket === latest.current) setValue(confirmed.current);
      },
    );
  };
  return (
    <Sheet open={open} onClose={onClose} title="Reasoning effort">
      <View style={{ paddingHorizontal: space.s7, paddingTop: space.s3, paddingBottom: space.s5, gap: space.s3 }}>
        <EffortSlider value={value} levels={levels} accent={accent} onChange={pick} captions />
      </View>
      {modelRow ? (
        <View>
          <RowSeparator />
          <PickerRow label="Change model…" helper={modelRow.label} onPress={modelRow.onPress} />
        </View>
      ) : null}
    </Sheet>
  );
}


export function WorkspaceSheet({ open, onClose, profileName, initialValue, onSave }) {
  const toast = useToast();
  const [value, setValue] = useState(initialValue ?? '');
  const prevInitRef = useRef(null);
  useEffect(() => {
    if (!open) { prevInitRef.current = null; return; }
    const newInit = initialValue ?? '';
    setValue((current) => nextSheetValue({
      current,
      newInitial: newInit,
      prevInitial: prevInitRef.current,
    }));
    prevInitRef.current = newInit;
  }, [open, initialValue]);
  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      await onSave?.(value);
      toast({ title: 'Workspace saved', kind: 'success' });
      onClose?.();
    } catch (e) {
      toast(toastFailed('Couldn’t save the workspace', e));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Workspace"
      subtitle={`@${profileLabel(profileName ?? '')} · root path`}
      primaryAction={{ label: 'Save workspace', onPress: save, loading: saving }}
    >
      <View style={{ paddingHorizontal: space.s7, paddingVertical: space.s8, gap: space.s7 }}>
        <Field
          label="Absolute path"
          value={value}
          onChangeText={setValue}
          placeholder="/Users/you/git/repo"
          mono
          autoCapitalize="none"
          autoCorrect={false}
          helper="Where this profile reads + writes files. Empty = no workspace."
        />
      </View>
    </Sheet>
  );
}

function providerKeyOf(modelId, ollamaServers) {
  if (!modelId) return 'other';
  const i = modelId.indexOf('/');
  if (i < 0) return 'other';
  const raw = modelId.slice(0, i);
  return ollamaServers.has(raw) ? `ollama/${raw}` : raw;
}

export function ModelSheet({
  open,
  onClose,
  profileName,
  accent,
  initialValue,
  profileModels = [],
  providerKeys = [],
  openrouterModels = [],
  ollamaNames = [],
  onSave,
  title = 'Model',
  subtitle = null,
  allowClear = false,
  inheritModel = '',
  exclude = null,
  primaryLabel = null,
}) {
  const { colors, fonts, fontSizes } = useTheme();
  const toast = useToast();
  const [picked, setPicked] = useState(initialValue ?? '');
  const ollama = useOllamaModels(open ? profileName : null);

  useEffect(() => {
    if (open) setPicked(initialValue ?? '');
  }, [open, initialValue]);

  const [saving, setSaving] = useState(false);
  const save = async () => {
    if (!picked && !allowClear) return;
    setSaving(true);
    try {
      await onSave?.(picked);
      toast({ title: `${title} saved`, hint: picked || PROFILE_MODEL, kind: 'success' });
      onClose?.();
    } catch (e) {
      toast(toastFailed(`Couldn’t save the ${title.toLowerCase()}`, e));
    } finally {
      setSaving(false);
    }
  };

  const ollamaServers = useMemo(() => {
    const s = new Set();
    const list = ollama.data?.models ?? [];
    for (let i = 0; i < list.length; i += 1) {
      const slash = list[i].indexOf('/');
      if (slash > 0) s.add(list[i].slice(0, slash));
    }
    for (let i = 0; i < ollamaNames.length; i += 1) s.add(ollamaNames[i]);
    return s;
  }, [ollama.data, ollamaNames]);

  const groups = useMemo(() => {
    const seen = new Set();
    const acc = {};
    const sources = [profileModels, ollama.data?.models ?? []];
    for (let s = 0; s < sources.length; s += 1) {
      const src = sources[s];
      for (let i = 0; i < src.length; i += 1) {
        const m = src[i];
        if (!m || seen.has(m) || exclude?.includes(m)) continue;
        seen.add(m);
        const k = providerKeyOf(m, ollamaServers);
        if (!acc[k]) acc[k] = [];
        acc[k].push(m);
      }
    }
    return acc;
  }, [profileModels, ollama.data, ollamaServers, exclude]);

  // ollama/* first (local before cloud) matches desktop ProviderPickerForm order.
  const KNOWN_ORDER = ['anthropic', 'openai', 'openrouter', 'gemini', 'groq'];
  const allKeys = Object.keys(groups);
  const ollamaCats = allKeys.filter((k) => k.startsWith('ollama/')).sort();
  const knownCloud = KNOWN_ORDER.filter((k) => allKeys.includes(k));
  const rest = allKeys
    .filter((k) => !KNOWN_ORDER.includes(k) && !k.startsWith('ollama/') && k !== 'other')
    .sort();
  const cats = [
    ...ollamaCats,
    ...knownCloud,
    ...rest,
    ...(allKeys.includes('other') ? ['other'] : []),
  ];

  const noOllamaConfigured = ollamaNames.length === 0;
  const ollamaErrors = ollama.data?.errors ?? [];

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={title}
      subtitle={subtitle ?? `@${profileLabel(profileName ?? '')} · default model`}
      primaryAction={{
        label: primaryLabel ?? (allowClear ? 'Save' : 'Set default'),
        onPress: save,
        disabled: allowClear ? false : !picked,
        loading: saving,
      }}
    >
      <ScrollView contentContainerStyle={{ paddingBottom: space.s7 }}>
        {allowClear ? (
          <View>
            <PickerRow
              selected={!picked}
              accent={accent}
              label={PROFILE_MODEL}
              helper={inheritModel ? modelLabel(inheritModel) : undefined}
              onPress={() => setPicked('')}
            />
            <RowSeparator />
          </View>
        ) : null}
        {cats.length === 0 ? (
          ollama.loading ? (
            <ListSkeleton flat rows={4} label="Loading models" />
          ) : (
            <View style={{ paddingHorizontal: space.s7, paddingVertical: space.s8, gap: space.s5 }}>
              <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.ink }}>
                No models available for @{profileLabel(profileName)}
              </Text>
              <View style={{ gap: space.s1 }}>
                <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}>
                  daemon profile.models: {profileModels.length}
                </Text>
                <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}>
                  provider_keys: {providerKeys.length} ({providerKeys.map((k) => k.env).join(', ') || '—'})
                </Text>
                <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}>
                  ollama configured: {ollamaNames.length}, reachable: {ollama.data?.models?.length ?? 0}
                </Text>
              </View>
              {ollamaErrors.map((e) => (
                <Text
                  key={e.name}
                  style={{ ...code(fonts, fontSizes.xs), color: colors.dangerText, lineHeight: fontSizes.xs * 1.5 }}
                >
                  ollama/{e.name} · {e.url} — {e.detail}
                </Text>
              ))}
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, marginTop: space.s1 }}>
                Go to Settings → Providers to fix.
              </Text>
            </View>
          )
        ) : (
          cats.map((cat) => (
            <View key={cat}>
              <SectionHeader bare>{cat.startsWith('ollama/') ? cat : modelProvider(`${cat}/x`) || cat}</SectionHeader>
              {(() => { const labels = distinctModelLabels(groups[cat]); return groups[cat].map((m, i) => {
                const facts = modelFactsLine(m);
                const labelText = labels[m];
                return (
                  <View key={m}>
                    {i > 0 ? <RowSeparator /> : null}
                    <PickerRow
                      selected={picked === m}
                      accent={accent}
                      label={labelText}
                      helper={facts || undefined}
                      onPress={() => setPicked(m)}
                    />
                  </View>
                );
              }); })()}
              {cat === 'chatgpt-plan' ? (
                <>
                  <RowSeparator />
                  <Row label="Manage usage" helper={runsOnPlan(picked) ? 'Using ChatGPT plan' : undefined} onPress={() => Linking.openURL(CHATGPT_USAGE_URL).catch(() => {})} />
                </>
              ) : null}
            </View>
          ))
        )}
        {/* One block per failing Ollama — daemon hands us the exact reason (timeout / refused / bad json / …) so we don't have to guess. */}
        {!noOllamaConfigured && !ollama.loading && ollamaErrors.length > 0 ? (
          <View style={{ paddingHorizontal: space.s7, paddingTop: space.s5, gap: space.s2 }}>
            {ollamaErrors.map((e) => (
              <Text
                key={e.name}
                style={{
                  ...code(fonts, fontSizes.xs),
                  color: colors.ink3,
                  lineHeight: fontSizes.xs * 1.5,
                }}
              >
                <Text style={{ color: colors.dangerText }}>ollama/{e.name}</Text> · {e.url} — {e.detail}
              </Text>
            ))}
          </View>
        ) : null}
        {ollama.loading && cats.length > 0 ? (
          <ListSkeleton flat rows={2} label="Loading Ollama models" />
        ) : null}
      </ScrollView>
    </Sheet>
  );
}

function formatCleanupBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function countLabel(n) {
  return `${n} ${n === 1 ? 'item' : 'items'}`;
}

export function CleanupSheet({ open, onClose, profileName, call, onCleaned }) {
  const { colors, fonts, fontSizes } = useTheme();
  const toast = useToast();
  const confirm = useConfirm();
  const [plan, setPlan] = useState(null);
  const [busyKey, setBusyKey] = useState(null);

  const fetchPlan = () =>
    call('host.cleanup.plan', { profile: profileName })
      .then((res) => setPlan(Array.isArray(res?.categories) ? res.categories : 'error'))
      .catch(() => setPlan('error'));

  useEffect(() => {
    if (!open) return;
    setPlan(null);
    fetchPlan();
  }, [open, profileName]);

  const doClean = async (cat) => {
    setBusyKey(cat.key);
    try {
      const res = await call('host.cleanup.apply', { profile: profileName, keys: [cat.key] });
      const results = Array.isArray(res?.results) ? res.results : [];
      const failed = results.filter((r) => !r.ok);
      const removed = results.reduce((n, r) => n + (r.removed ?? 0), 0);
      const freed = results.reduce((n, r) => n + (r.freed_bytes ?? 0), 0);
      if (failed.length > 0) {
        toast(toastFailed(`Couldn’t clean ${cat.label}`, failed[0].errors?.[0] ?? 'cleanup failed'));
      } else {
        toast({ title: `Freed ${formatCleanupBytes(freed)}`, hint: `${cat.label} · ${countLabel(removed)}`, kind: 'success' });
      }
      await fetchPlan();
      if (removed > 0) onCleaned?.();
    } catch (e) {
      toast(toastFailed(`Couldn’t clean ${cat.label}`, e));
    } finally {
      setBusyKey(null);
    }
  };

  const clean = (cat) => {
    if (busyKey) return;
    if (!cat.destructive) {
      doClean(cat);
      return;
    }
    confirm({
      title: `Delete ${cat.label.toLowerCase()}?`,
      body: `${cat.desc}. This cannot be undone.`,
      confirmLabel: 'Delete',
    }).then((ok) => { if (ok) doClean(cat); });
  };

  const reclaimable = plan === 'error' ? [] : (plan ?? []).filter((c) => c.size > 0 || c.count > 0);
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Reclaim space"
      subtitle={`@${profileLabel(profileName ?? '')} · caches, logs, old transcripts`}
    >
      <View style={{ paddingVertical: space.s5 }}>
        {plan === null ? (
          <Busy label="Measuring what can be reclaimed" />
        ) : plan === 'error' ? (
          <Text
            style={{
              paddingHorizontal: space.s7, paddingVertical: space.s8, fontFamily: fonts.sans.regular,
              fontSize: fontSizes.sm, color: colors.ink3,
            }}
          >
            Cleanup unavailable — daemon offline or older than 0.10.24.
          </Text>
        ) : reclaimable.length === 0 ? (
          <Text
            style={{
              paddingHorizontal: space.s7, paddingVertical: space.s8, fontFamily: fonts.sans.regular,
              fontSize: fontSizes.sm, color: colors.ink3,
            }}
          >
            Nothing to clean: this profile is tidy.
          </Text>
        ) : (
          reclaimable.map((c, i) => (
            <View key={c.key}>
              {i > 0 ? <RowSeparator /> : null}
              <PickerRow
                label={c.label}
                helper={c.desc}
                meta={(
                  <View style={{ flexDirection: 'row', gap: space.s2 }}>
                    <Pill>{formatCleanupBytes(c.size)}</Pill>
                    <Pill>{countLabel(c.count ?? 0)}</Pill>
                  </View>
                )}
                onPress={() => (busyKey ? null : clean(c))}
              />
            </View>
          ))
        )}
      </View>
    </Sheet>
  );
}


export function VoiceSheet({ open, onClose, profileName, accent, initialValue, onSave }) {
  const { colors, fonts, fontSizes } = useTheme();
  const toast = useToast();
  const { call } = useEndpoint();
  const [picked, setPicked] = useState(initialValue ?? VOICE_SHORTLIST[0]?.id);
  const [previewState, setPreviewState] = useState({ voiceId: currentlyPlayingVoice(), kind: null });

  useEffect(() => {
    if (open && initialValue) setPicked(initialValue);
  }, [open, initialValue]);

  useEffect(() => {
    return subscribeVoicePreview((s) => setPreviewState(s));
  }, []);

  useEffect(() => {
    if (!open) stopVoicePreview();
    return () => stopVoicePreview();
  }, [open]);

  const [saving, setSaving] = useState(false);
  const save = async () => {
    setSaving(true);
    try {
      await onSave?.(picked);
      toast({ title: 'Voice saved', kind: 'success' });
      onClose?.();
    } catch (e) {
      toast(toastFailed('Couldn’t save the voice', e));
    } finally {
      setSaving(false);
    }
  };

  const onPreview = (voiceId) => {
    playVoicePreview({ call, voiceId }).catch(() => {
      toast({ title: 'Couldn’t play the preview', kind: 'danger' });
    });
  };

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Voice"
      subtitle="Voice used for read-aloud"
      primaryAction={{ label: 'Save', onPress: save, disabled: !picked, loading: saving }}
    >
      <ScrollView contentContainerStyle={{ paddingBottom: space.s7 }}>
        {VOICE_SHORTLIST.map((v, i) => {
          const isPlaying = previewState.voiceId === v.id && (previewState.kind === 'playing' || previewState.kind === 'loading');
          const isLoading = previewState.voiceId === v.id && previewState.kind === 'loading';
          return (
            <View key={v.id}>
              {i > 0 ? <RowSeparator /> : null}
              <PickerRow
                selected={picked === v.id}
                accent={accent}
                label={v.name}
                helper={v.desc}
                onPress={() => setPicked(v.id)}
                right={
                  <Pressable
                    onPress={() => onPreview(v.id)}
                    hitSlop={8}
                    style={({ pressed }) => ({
                      paddingHorizontal: space.s5,
                      paddingVertical: space.s2,
                      borderRadius: radii.pill,
                      backgroundColor: pressed ? colors.pressed : isPlaying ? colors.field : 'transparent',
                      flexDirection: 'row',
                      alignItems: 'center',
                      gap: space.s2,
                    })}
                  >
                    {isLoading ? <Spinner color={colors.ink3} /> : null}
                    <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.xs, color: isPlaying ? colors.ink : colors.ink2 }}>
                      {isPlaying ? 'stop' : 'preview'}
                    </Text>
                  </Pressable>
                }
              />
            </View>
          );
        })}
      </ScrollView>
    </Sheet>
  );
}
