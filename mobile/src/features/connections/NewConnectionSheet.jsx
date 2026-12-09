import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { space } from '../../theme/tokens';

import { Field, FieldLabel } from '../../components/Field';
import { OnOff } from '../../components/OnOff';
import { PickerRow } from '../../components/PickerRow';
import { Pill } from '../../components/Pill';
import { Row } from '../../components/Row';
import { Sheet } from '../../components/Sheet';
import { useToast } from '../../components/Toast';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { useEndpoint } from '../../lib/EndpointContext';
import { useTheme } from '../../theme/ThemeContext';
import { EMPTY } from '../../../../common/emptyCopy.mjs';
import { profileLabel } from '../../lib/profileName';
import { toastFailed } from '../../../../common/toastSpec.mjs';
import { endChoices } from '../../../../common/connectionEnd.mjs';

const ROLES = [
  ['member', 'Member', 'chat + settings of scoped profiles'],
  ['admin', 'Admin', 'full control: can run commands where alpi runs'],
];

export function ProfilePicker({ profiles, selected, onToggle }) {
  const { colors, fonts, fontSizes } = useTheme();
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.s3 }}>
      {profiles.map((name) => {
        const on = selected.includes(name);
        return (
          <Pressable key={name} onPress={() => onToggle(name)} accessibilityRole="button" accessibilityLabel={`${on ? 'Exclude' : 'Include'} @${profileLabel(name)}`}>
            <Pill tone={on ? 'on' : undefined} off={!on}>@{profileLabel(name)}</Pill>
          </Pressable>
        );
      })}
      {!profiles.length ? (
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>{EMPTY.profiles.title}</Text>
      ) : null}
    </View>
  );
}

export function NewConnectionSheet({ open, onClose, onCreated, supportsEnd = false }) {
  const toast = useToast();
  const { call } = useEndpoint();
  const summaries = useProfileSummaries();
  const [label, setLabel] = useState('');
  const [role, setRole] = useState('member');
  const [scope, setScope] = useState([]);
  const [perDevice, setPerDevice] = useState(false);
  const [endChoice, setEndChoice] = useState('never');
  const ends = useMemo(() => endChoices(), [open]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLabel('');
    setRole('member');
    setScope([]);
    setPerDevice(false);
    setEndChoice('never');
    setBusy(false);
  }, [open]);

  const profiles = useMemo(
    () => (summaries.data?.profiles ?? []).map((p) => p.name).filter(Boolean),
    [summaries.data],
  );

  const ready = label.trim().length > 0 && !busy;

  const create = async () => {
    if (!ready) return;
    setBusy(true);
    try {
      const payload = await call('host.connections.create', {
        label: label.trim(),
        role,
        profiles: role === 'admin' ? [] : scope,
        session_scope: role === 'member' && perDevice ? 'device' : 'connection',
        ...(supportsEnd && endChoice !== 'never' ? { expires_at: ends.find((c) => c.value === endChoice)?.expiresAt } : {}),
      });
      toast({ title: 'Connection created', hint: label.trim(), kind: 'success' });
      onClose?.();
      onCreated?.(payload);
    } catch (e) {
      toast(toastFailed('Couldn’t create the connection', e?.data?.detail ?? e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="New connection"
      subtitle="one identity · several devices"
      primaryAction={{ label: 'Create + pair', onPress: create, disabled: !ready, loading: busy }}
    >
      <ScrollView contentContainerStyle={{ paddingHorizontal: space.s7, paddingVertical: space.s5, gap: space.s7 }} keyboardShouldPersistTaps="handled">
        <Field label="Label" value={label} onChangeText={setLabel} placeholder="Javi, Support, agora-web…" autoCapitalize="none" autoCorrect={false} />
        <View style={{ gap: space.s2 }}>
          <FieldLabel>Role</FieldLabel>
          <View style={{ marginHorizontal: -space.s7 }}>
            {ROLES.map(([id, title, helper]) => (
              <PickerRow key={id} label={title} helper={helper} selected={role === id} onPress={() => setRole(id)} />
            ))}
          </View>
        </View>
        {role === 'member' ? (
          <>
            <View style={{ gap: space.s2 }}>
              <FieldLabel>Profiles · none selected = all</FieldLabel>
              <ProfilePicker
                profiles={profiles}
                selected={scope}
                onToggle={(name) => setScope((cur) => (cur.includes(name) ? cur.filter((n) => n !== name) : [...cur, name]))}
              />
            </View>
            <View style={{ marginHorizontal: -space.s7 }}>
              <Row
                label="Sessions private per device"
                helper="for one connection shared by several people"
                value={<OnOff on={perDevice} />}
                onPress={() => setPerDevice((v) => !v)}
                chevron={false}
              />
            </View>
          </>
        ) : null}
        {supportsEnd ? (
          <View style={{ gap: space.s2 }}>
            <FieldLabel>Access ends</FieldLabel>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.s2 }}>
              {ends.map((choice) => {
                const on = choice.value === endChoice;
                const short = choice.value === 'never' ? 'Never' : choice.label.replace('In ', '');
                return (
                  <Pressable
                    key={choice.value}
                    onPress={() => setEndChoice(choice.value)}
                    accessibilityRole="button"
                    accessibilityState={{ selected: on }}
                    accessibilityLabel={choice.value === 'never' ? 'Access never ends' : `Access ends ${choice.label.toLowerCase()}, ${choice.detail}`}
                  >
                    <Pill tone={on ? 'on' : undefined} off={!on}>{short}</Pill>
                  </Pressable>
                );
              })}
            </View>
            {endChoice !== 'never' ? (
              <EndHint text={`ends ${ends.find((c) => c.value === endChoice)?.detail} · every device stops then, sessions and spend stay`} />
            ) : null}
          </View>
        ) : null}
      </ScrollView>
    </Sheet>
  );
}

function EndHint({ text }) {
  const { colors, fonts, fontSizes } = useTheme();
  return <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>{text}</Text>;
}
