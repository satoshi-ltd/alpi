import { contrastText, mixHex } from "../../../../common/color.mjs";
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, TextInput, View } from 'react-native';
import { Pressable } from '../../components/Pressable';

import { Icon } from '../../components/Icon';
import { Sheet } from '../../components/Sheet';
import { warning } from '../../lib/haptics';
import { lineHeights, mobile, radii, space, alpha } from '../../theme/tokens';
import { useTheme } from '../../theme/ThemeContext';
import { useJustShown } from '../../hooks/useAnswering';
import { useClarificationQueue } from './useClarificationQueue';
import { useWell } from '../../components/well';
import { buttonPressed } from '../../../../common/button.mjs';
import { useScreenInterval } from '../../lib/appActive';
import { Button } from '../../components/Button';
import { AskHead } from '../approval/AskHead';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { parkedNote } from '../../../../common/approval.mjs';

const EMPTY_DRAFT = { otherText: '', otherMode: false, picked: [] };

function modeFor(current) {
  if (!current) return 'single';
  if (current.multi) return 'multi';
  // Confirm = explicit yes/no — exactly 2 closed choices, no free-text escape.
  if (!current.allow_other && current.choices?.length === 2) return 'confirm';
  return 'single';
}

function formatRemaining(deadline, now) {
  if (!deadline) return null;
  const ms = Math.max(0, deadline - now);
  const s = Math.round(ms / 1000);
  return `${s}S`;
}

export function ClarificationSheet() {
  const { colors, fonts, fontSizes } = useTheme();
  const { current, busy, error, respond: send, cancel: skip, later } = useClarificationQueue();
  const parked = !!current?.parked;
  const id = current?.request_id ?? null;
  const justShown = useJustShown(id);
  const respond = (choice) => { if (!justShown()) send(choice); };
  const cancel = () => { if (!justShown()) skip(); };
  const mode = modeFor(current);
  const summaries = useProfileSummaries();
  const asker = current?.profile ? summaries.data?.profiles?.find((p) => p.name === current.profile) : null;

  const [drafts, setDrafts] = useState({});
  const { otherText, otherMode, picked } = drafts[id] ?? EMPTY_DRAFT;
  const edit = (change) => setDrafts((all) => {
    const draft = all[id] ?? EMPTY_DRAFT;
    return { ...all, [id]: { ...draft, ...change(draft) } };
  });
  const setOtherText = (text) => edit(() => ({ otherText: text }));
  const setOtherMode = (on) => edit(() => ({ otherMode: on }));
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (current?.request_id && !current.parked) warning();
  }, [current?.request_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useScreenInterval(() => setNow(Date.now()), 1000, !!current?.deadline && !parked);

  const remaining = useMemo(
    () => (current && !current.parked ? formatRemaining(current.deadline, now) : null),
    [current, now],
  );

  const eyebrow = useMemo(() => {
    if (!current) return '';
    const tail = remaining ? `auto-cancel in ${remaining}` : null;
    return ['Question', tail].filter(Boolean).join(' · ');
  }, [current, remaining]);

  function toggle(label) {
    edit(({ picked: prev }) => ({ picked: prev.includes(label) ? prev.filter((p) => p !== label) : [...prev, label] }));
  }

  return (
    <Sheet
      open={!!current}
      itemKey={current?.request_id}
      onClose={parked ? () => { if (!busy) later(); } : cancel}
      maxHeight="78%"
      hideHeader
      dismissible={parked && !busy}
    >
      {current ? (
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ paddingHorizontal: space.s7, paddingTop: space.s1, paddingBottom: space.s8, gap: space.s6 }}>
          <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.s5 }}>
            <View style={{ flex: 1, gap: space.s2 }}>
              {current.profile ? <AskHead request={current} asker={asker} question /> : null}
              <Text
                style={{
                  fontFamily: fonts.sans.regular,
                  fontSize: fontSizes.sm,
                  color: colors.ink3,
                }}
              >
                {eyebrow}
              </Text>
              <Text
                style={{
                  fontFamily: fonts.sans.bold,
                  fontSize: fontSizes.lg,
                  lineHeight: fontSizes.lg * lineHeights.normal,
                  color: colors.ink,
                }}
              >
                {current.question}
              </Text>
              {parked ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * lineHeights.normal, color: colors.ink2 }}>
                  {parkedNote(current)}
                </Text>
              ) : null}
            </View>
          </View>

          {mode === 'multi' ? (
            <MultiChoices
              choices={current.choices}
              picked={picked}
              onToggle={toggle}
              busy={busy}
              colors={colors}
              fonts={fonts}
            />
          ) : mode === 'confirm' ? (
            <ConfirmChoices
              choices={current.choices}
              onPick={respond}
              busy={busy}
              colors={colors}
              fonts={fonts}
            />
          ) : (
            <SingleChoices
              choices={current.choices}
              allowOther={current.allow_other}
              otherMode={otherMode}
              setOtherMode={setOtherMode}
              otherText={otherText}
              setOtherText={setOtherText}
              onPick={respond}
              busy={busy}
              colors={colors}
              fonts={fonts}
            />
          )}

          {mode === 'multi' ? (
            <Footer
              picked={picked}
              busy={busy}
              onContinue={() => respond(JSON.stringify(picked))}
              colors={colors}
              fonts={fonts}
            />
          ) : null}

          {parked ? (
            <View style={{ flexDirection: 'row', gap: space.s5 }}>
              <View style={{ flex: 1 }}>
                <Button title="Skip" variant="ghost" size="lg" fullWidth disabled={busy} onPress={cancel} />
              </View>
              <View style={{ flex: 1 }}>
                <Button title="Decide later" variant="ghost" size="lg" fullWidth disabled={busy} onPress={later} />
              </View>
            </View>
          ) : null}

          {error ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.danger }}>
              {error}
            </Text>
          ) : null}
        </ScrollView>
      ) : null}
    </Sheet>
  );
}

function ChoiceRow({ children, onPress, disabled }) {
  return (
    <Pressable
      disabled={disabled}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ disabled: !!disabled }}
      style={({ pressed }) => ({
        minHeight: mobile.tap,
        justifyContent: 'center',
        paddingVertical: space.s4,
        opacity: disabled ? alpha.disabled : 1,
      })}
    >
      {children}
    </Pressable>
  );
}

function Radio({ filled, color }) {
  return (
    <View
      style={{
        width: 24,
        height: 24,
        borderRadius: radii.pill,
        borderWidth: 1.5,
        borderColor: color,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: filled ? color : 'transparent',
      }}
    >
      {filled ? (
        <View
          style={{
            width: 8, height: 8, borderRadius: radii.pill, backgroundColor: contrastText(color),
          }}
        />
      ) : null}
    </View>
  );
}

function Checkbox({ checked, color, fonts }) {
  const { fontSizes } = useTheme();
  return (
    <View
      style={{
        width: 24,
        height: 24,
        borderRadius: radii.xs,
        borderWidth: 1.5,
        borderColor: color,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: checked ? color : 'transparent',
      }}
    >
      {checked ? (
        <Text style={{ fontFamily: fonts.sans.regular, color: contrastText(color), fontSize: fontSizes.md, lineHeight: fontSizes.md }}>✓</Text>
      ) : null}
    </View>
  );
}

function OtherInline({ otherText, setOtherText, onSend, onCancel, busy, colors, fonts }) {
  const { fontSizes } = useTheme();
  const canSend = !busy && otherText.trim().length > 0;
  const [well, focus] = useWell(colors, false, false, true);
  return (
    <View
      style={{
        marginTop: space.s2,
        ...well,
        paddingHorizontal: space.s5,
        paddingTop: space.s4,
        paddingBottom: space.s3,
      }}
    >
      <TextInput
        value={otherText}
        onChangeText={setOtherText}
        placeholder="Type your answer…"
        placeholderTextColor={colors.ink3}
        {...focus}
        autoFocus
        multiline
        editable={!busy}
        style={{
          fontFamily: fonts.sans.regular,
          fontSize: fontSizes.lg,
          lineHeight: fontSizes.lg * lineHeights.normal,
          color: colors.ink,
          minHeight: 64,
          textAlignVertical: 'top',
          paddingVertical: 0,
        }}
      />
      <View style={{ flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', gap: space.s5, marginTop: space.s3 }}>
        <Pressable disabled={busy} onPress={onCancel} hitSlop={space.s5} accessibilityRole="button" accessibilityLabel="Cancel">
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink3 }}>
            Cancel
          </Text>
        </Pressable>
        <Pressable
          disabled={!canSend}
          onPress={onSend}
          hitSlop={space.s2}
          accessibilityRole="button"
          accessibilityLabel="Send"
          accessibilityState={{ disabled: !canSend }}
          style={{
            paddingVertical: space.s3,
            paddingHorizontal: space.s6,
            borderRadius: radii.pill,
            backgroundColor: colors.accent,
            opacity: canSend ? 1 : 0.35,
          }}
        >
          <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.md, color: colors.bgPane }}>
            Send
          </Text>
        </Pressable>
      </View>
    </View>
  );
}

function SingleChoices({
  choices, allowOther, otherMode, setOtherMode, otherText, setOtherText,
  onPick, busy, colors, fonts,
}) {
  const { fontSizes } = useTheme();
  return (
    <View>
      {choices.map((c) => (
        <ChoiceRow key={c.label} disabled={busy || otherMode} onPress={() => onPick(c.label)}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s5 }}>
            <Radio filled={false} color={colors.ink3} />
            <View style={{ flex: 1 }}>
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.lg, lineHeight: fontSizes.lg * lineHeights.normal, color: colors.ink }}>
                {c.label}
              </Text>
              {c.description ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                  {c.description}
                </Text>
              ) : null}
            </View>
          </View>
        </ChoiceRow>
      ))}
      {allowOther && !otherMode ? (
        <ChoiceRow disabled={busy} onPress={() => setOtherMode(true)}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s5 }}>
            <Icon name="edit" size="md" color={colors.ink3} />
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.lg, lineHeight: fontSizes.lg * lineHeights.normal, color: colors.ink3 }}>
              Type your own…
            </Text>
          </View>
        </ChoiceRow>
      ) : null}
      {allowOther && otherMode ? (
        <OtherInline
          otherText={otherText}
          setOtherText={setOtherText}
          onSend={() => onPick(otherText)}
          onCancel={() => { setOtherMode(false); setOtherText(''); }}
          busy={busy}
          colors={colors}
          fonts={fonts}
        />
      ) : null}
    </View>
  );
}

function MultiChoices({ choices, picked, onToggle, busy, colors, fonts }) {
  const { fontSizes } = useTheme();
  return (
    <View>
      {choices.map((c) => {
        const checked = picked.includes(c.label);
        return (
          <ChoiceRow key={c.label} disabled={busy} onPress={() => onToggle(c.label)}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s5 }}>
              <Checkbox checked={checked} color={checked ? colors.ink : colors.ink3} fonts={fonts} />
              <View style={{ flex: 1 }}>
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.lg, lineHeight: fontSizes.lg * lineHeights.normal, color: colors.ink }}>
                  {c.label}
                </Text>
                {c.description ? (
                  <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                    {c.description}
                  </Text>
                ) : null}
              </View>
            </View>
          </ChoiceRow>
        );
      })}
    </View>
  );
}

function ConfirmChoices({ choices, onPick, busy, colors, fonts }) {
  const { fontSizes } = useTheme();
  const [primary, secondary] = choices;
  return (
    <View style={{ gap: space.s4 }}>
      <Pressable
        disabled={busy}
        accessibilityRole="button"
        accessibilityLabel={primary.label}
        onPress={() => onPick(primary.label)}
        style={({ pressed }) => ({
          paddingVertical: space.s6,
          borderRadius: radii.pill,
          backgroundColor: pressed && !busy ? mixHex(colors.accent, buttonPressed.primary.amount, colors.bgPane) : colors.accent,
          alignItems: 'center',
          opacity: busy ? alpha.disabled : 1,
        })}
      >
        <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.bgPane }}>
          {primary.label}
        </Text>
      </Pressable>
      <Pressable
        disabled={busy}
        accessibilityRole="button"
        accessibilityLabel={secondary.label}
        onPress={() => onPick(secondary.label)}
        style={({ pressed }) => ({
          minHeight: mobile.tap,
          justifyContent: 'center',
          paddingVertical: space.s4,
          alignItems: 'center',
          opacity: busy ? alpha.disabled : 1,
        })}
      >
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.lg, color: colors.ink2 }}>
          {secondary.label}
        </Text>
      </Pressable>
    </View>
  );
}

function Footer({ picked, busy, onContinue, colors, fonts }) {
  const { fontSizes } = useTheme();
  const canContinue = picked.length > 0 && !busy;
  return (
    <View style={{ flexDirection: 'row', justifyContent: 'flex-end', alignItems: 'center', marginTop: space.s3 }}>
      <Pressable
        disabled={!canContinue}
        onPress={onContinue}
        hitSlop={space.s2}
        accessibilityRole="button"
        accessibilityState={{ disabled: !canContinue }}
        style={{
          paddingVertical: space.s4,
          paddingHorizontal: space.s7,
          borderRadius: radii.pill,
          backgroundColor: colors.accent,
          opacity: canContinue ? 1 : 0.4,
        }}
      >
        <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.md, color: colors.bgPane }}>
          {picked.length > 0 ? `Continue · ${picked.length}` : 'Continue'}
        </Text>
      </Pressable>
    </View>
  );
}
