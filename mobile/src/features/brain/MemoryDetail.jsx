import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { SafeAreaView } from 'react-native-safe-area-context';
import { radii, space } from '../../theme/tokens';

import { AlertBanner } from '../../components/AlertBanner';
import { useAttention } from '../../hooks/useAttention';
import { memoryBanner, memoryItem } from '../../../../common/attention.mjs';
import { Icon } from '../../components/Icon';
import { useConfirm } from '../../components/ConfirmProvider';
import { KeyboardPane } from '../../components/KeyboardPane';
import { useToast } from '../../components/Toast';
import { RichText } from '../../components/RichText';
import { PanelHeader } from '../profile/PanelHeader';
import { entryNote, memoryEntries, memoryFile } from '../../../../common/memoryEntries.mjs';
import { useDirtyBack } from '../../hooks/useDirtyBack';
import { useMemoryEditor } from '../../hooks/useMemoryEditor';
import { useTheme } from '../../theme/ThemeContext';
import { ReaderSkeleton } from '../../components/ReaderSkeleton';
import { DetailHead } from '../../components/DetailHead';
import { FactTable } from '../../components/FactTable';
import { useEndpoint } from '../../lib/EndpointContext';
import { memoryShare } from '../../../../common/panelRow.mjs';
import { memoryWord } from '../../../../common/attention.mjs';
import { toastFailed } from '../../../../common/toastSpec.mjs';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function entryDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}` : String(iso || '');
}

export function updatedDay(sec) {
  if (!Number.isFinite(sec) || sec <= 0) return null;
  const d = new Date(sec * 1000);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

function useMemoryUsage(profile, name, version) {
  const { call } = useEndpoint();
  const [usage, setUsage] = useState(null);
  useEffect(() => {
    if (!profile || !name) return undefined;
    let live = true;
    call('host.profile.memory_usage', { profile: String(profile) })
      .then((r) => { if (live) setUsage(r?.files?.[String(name)] ?? null); })
      .catch(() => { if (live) setUsage(null); });
    return () => { live = false; };
  }, [profile, name, version, call]);
  return usage;
}

function Usage({ used, limit, over }) {
  const { colors } = useTheme();
  const pct = memoryShare(used, limit);
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>
      <View style={{ width: 40, height: 3, borderRadius: radii.pill, backgroundColor: colors.line2 ?? colors.hover, overflow: 'hidden' }}>
        <View style={{ width: `${Math.min(100, pct)}%`, height: 3, backgroundColor: over ? colors.danger : colors.ink2 }} />
      </View>
      <FactNumber over={over}>{`${used.toLocaleString('en-US')} / ${limit.toLocaleString('en-US')} · ${pct}%`}</FactNumber>
    </View>
  );
}

function FactNumber({ children, over }) {
  const { colors, fonts, fontSizes } = useTheme();
  return <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, fontVariant: ['tabular-nums'], color: over ? colors.dangerText : colors.ink2 }}>{children}</Text>;
}

export function MemoryDetail({ profile: id, name, embedded = false, onBack, onDirtyChange, onSaved }) {
  const file = memoryFile(String(name));
  const theme = useTheme();
  const { colors, fonts, fontSizes } = theme;
  const confirm = useConfirm();
  const toast = useToast();
  const mem = useMemoryEditor(id, name);
  const { att } = useAttention(id);
  const flag = memoryItem(att, String(name));
  const usage = useMemoryUsage(id, name, mem.raw);
  const askLeave = useDirtyBack(mem.dirty, onBack ?? (() => {}));
  useEffect(() => {
    onDirtyChange?.(mem.dirty);
    return () => onDirtyChange?.(false);
  }, [mem.dirty]); // eslint-disable-line react-hooks/exhaustive-deps

  async function onSave() {
    const res = await mem.save();
    if (res.ok) {
      onSaved?.();
      return;
    }
    if (res.conflict) {
      const answer = await confirm({
        title: 'Changed elsewhere',
        body: 'This file changed since you opened it. Overwrite it with your edits, or reload it and discard them?',
        confirmLabel: 'Overwrite',
        alternateLabel: 'Reload (discard)',
        cancelLabel: 'Keep editing',
      });
      if (answer === 'alternate') {
        mem.reload();
        return;
      }
      if (!answer) return;
      const r = await mem.save({ force: true });
      if (r.ok) onSaved?.();
      else if (r.message) toast(toastFailed('Couldn’t save the memory', r.message));
    } else if (res.message) {
      toast(toastFailed('Couldn’t save the memory', res.message));
    }
  }

  const entries = memoryEntries(mem.raw ?? '');
  const mono = { fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * 1.55, color: colors.ink };
  const iconBtn = (icon, onPress) => (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={icon === 'edit' ? 'Edit' : icon === 'check' ? 'Save' : 'Cancel'} style={styles.iconBtn}>
      <Icon name={icon} size="md" color={colors.ink2} />
    </Pressable>
  );

  const right = mem.editing ? (
    <View style={styles.actions}>
      {iconBtn('check', onSave)}
      {iconBtn('x', mem.cancel)}
    </View>
  ) : mem.canEdit ? (
    iconBtn('edit', mem.startEdit)
  ) : null;

  const Shell = embedded ? View : SafeAreaView;
  const shellProps = embedded ? { style: [styles.safe, { backgroundColor: colors.bg }] } : { edges: ['top', 'left', 'right'], style: [styles.safe, { backgroundColor: colors.bg }] };

  return (
    <Shell {...shellProps}>
      {embedded ? (
        <View style={styles.toolbar}>{right}</View>
      ) : (
        <PanelHeader profile={id} section="Memories" onBack={askLeave} right={right} />
      )}
      {mem.loading ? (
        <ReaderSkeleton label="Loading the memory file" />
      ) : mem.loadError ? (
        <View style={styles.center}>
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.dangerText, textAlign: 'center', padding: space.s8 }}>
            Couldn't load this file.{'\n'}{mem.loadError}
          </Text>
        </View>
      ) : mem.editing ? (
        <KeyboardPane>
          <TextInput
            value={mem.draft}
            onChangeText={mem.setDraft}
            multiline
            autoCapitalize="none"
            autoCorrect={false}
            textAlignVertical="top"
            style={[styles.editor, mono]}
          />
        </KeyboardPane>
      ) : (
        <ScrollView contentContainerStyle={styles.readBody}>
          {flag ? <AlertBanner {...memoryBanner(flag)} /> : null}
          <DetailHead
            title={file.label}
            state={flag ? memoryWord(flag) : usage?.over ? 'over' : null}
            stateTone={flag || usage?.over ? 'danger' : null}
            id={String(name)}
          />
          <FactTable
            rows={[
              { label: 'About', value: file.caption(String(id)) || null },
              { label: 'Usage', block: true, value: memoryShare(usage?.used, usage?.limit) == null ? null : <Usage used={usage.used} limit={usage.limit} over={!!usage.over} /> },
              { label: 'Entries', value: String(entries.length) },
              { label: 'Updated', value: updatedDay(usage?.updated_at) },
            ]}
          />
          {entries.length === 0 ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink3 }}>(empty)</Text>
          ) : entries.map((entry, i) => (
            <View key={i} style={{ gap: space.s2 }}>
              <RichText size={fontSizes.md} color={colors.ink}>{entry.text}</RichText>
              {entryNote(entry, entryDate) ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>{entryNote(entry, entryDate)}</Text>
              ) : null}
            </View>
          ))}
        </ScrollView>
      )}
    </Shell>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  actions: { flexDirection: 'row', gap: space.s2 },
  toolbar: { flexDirection: 'row', justifyContent: 'flex-end', minHeight: 44, paddingHorizontal: space.s5 },
  iconBtn: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  editor: { flex: 1, padding: space.s8 },
  readBody: { padding: space.s8, gap: space.s6, paddingBottom: space.s10 },
});
