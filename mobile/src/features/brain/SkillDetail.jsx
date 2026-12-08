import { useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { lineHeights, radii, space } from '../../theme/tokens';

import { AlertBanner } from '../../components/AlertBanner';
import { useAttention } from '../../hooks/useAttention';
import { skillBanner, skillItem } from '../../../../common/attention.mjs';
import { Icon } from '../../components/Icon';
import { RichText } from '../../components/RichText';
import { PanelHeader } from '../profile/PanelHeader';
import { useEndpoint } from '../../lib/EndpointContext';
import { flattenTree, skillVersion, statusLabel } from '../../lib/skillDetail';
import { sizeLabel } from '../../../../common/panelRow.mjs';
import { DetailHead } from '../../components/DetailHead';
import { FactCode, FactTable } from '../../components/FactTable';
import { skillFileIcon } from '../../../../common/fileKind.mjs';
import { useTheme } from '../../theme/ThemeContext';
import { Busy } from '../../components/Busy';
import { useBusyVisible } from '../../hooks/useBusyVisible';
import { code } from '../../theme/code';
import { Button } from '../../components/Button';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useToast } from '../../components/Toast';
import { useSkills } from '../../hooks/useDaemonData';
import { toastFailed } from '../../../../common/toastSpec.mjs';
import { SKILL_OFF_REASON, skillSwitch } from '../../../../common/toolSwitchRules.mjs';
import { useEventEffect } from '../../hooks/useEvents';

function idList(names, missing = () => false) {
  return names.flatMap((n, i) => [
    i > 0 ? ', ' : null,
    <FactCode key={n} quiet={missing(n)}>{n}</FactCode>,
    missing(n) ? ' missing' : null,
  ]).filter(Boolean);
}

export function SkillDetail({ profile: id, name, category, embedded = false, onBack }) {
  const router = useRouter();
  const theme = useTheme();
  const { colors, fonts, fontSizes } = theme;
  const { call } = useEndpoint();
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const holding = useBusyVisible(loading);
  const { att } = useAttention(id);
  const skills = useSkills(id);
  const toast = useToast();
  const [confirming, setConfirming] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [reload, setReload] = useState(0);
  useEventEffect(['config_changed'], (ev) => {
    if (id && ev?.data?.profile === String(id)) setReload((n) => n + 1);
  });
  const row = (skills.data?.skills ?? []).find((s) => s.name === String(name) && (s.category ?? '') === String(category ?? '')) ?? null;
  const sw = skillSwitch(row);
  const apply = async (disabled) => {
    setConfirming(false);
    setSwitching(true);
    try {
      await call('host.skills.set_disabled', { profile: String(id), name: String(name), disabled });
      toast({ title: `${String(name)} ${disabled ? 'off' : 'on'} — applies from the next turn`, kind: 'success', subject: String(id) });
    } catch (e) {
      toast(toastFailed(`Could not turn ${String(name)} ${disabled ? 'off' : 'on'}`, e?.message ?? e, { subject: String(id) }));
    } finally {
      setSwitching(false);
      (skills.invalidate ?? skills.refresh)?.();
      setReload((n) => n + 1);
    }
  };

  useEffect(() => {
    if (!id || !name) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    const params = { profile: String(id), name: String(name) };
    if (category) params.category = String(category);
    call('host.skill.read', params)
      .then((r) => {
        if (cancelled) return;
        setDetail(r?.skill ?? null);
        setLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        if (!reload) setDetail(null);
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [id, name, category, call, reload]);

  const flag = skillItem(att, detail?.category || (category ? String(category) : null), String(name));
  const banner = flag ? skillBanner(flag) : null;
  const staleOff = detail?.reason === SKILL_OFF_REASON && row?.disabled === false;
  const status = !detail ? null : detail.status === 'invalid' ? 'invalid' : sw.word === 'off' ? 'off' : staleOff ? 'active' : statusLabel(detail.status);
  const reason = detail?.reason ?? '';
  const requires = Array.isArray(detail?.requires) ? detail.requires : [];
  const tools = Array.isArray(detail?.tools) ? detail.tools : [];
  const files = useMemo(() => flattenTree(detail?.tree).filter((f) => f.path !== 'SKILL.md'), [detail?.tree]);
  const meta = { fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 };

  return (
    <View style={{ flex: 1 }}>
      {embedded ? null : <PanelHeader profile={id} section={category ? `Skills · ${String(category)}` : 'Skills'} onBack={onBack} />}
      {loading || holding ? (
        <Busy fill visible={holding} label="Opening the skill" />
      ) : !detail ? (
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: space.s8 }}>
          <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.ink2 }}>
            Skill not found
          </Text>
        </View>
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.s8, gap: space.s6, paddingBottom: space.s10 }}>
          {banner ? <AlertBanner {...banner} /> : null}
          <DetailHead
            title={detail.name ?? String(name)}
            state={status}
            stateTone={status === 'invalid' ? 'danger' : null}
            id={detail.category ? `${detail.category}/${detail.name ?? String(name)}` : detail.name ?? String(name)}
          />
          {sw.action ? (
            <Button
              title={sw.action}
              accessibilityLabel={`${sw.action} ${String(name)}`}
              variant={sw.turningOff ? 'secondary' : 'primary'}
              fullWidth
              loading={switching}
              onPress={() => (sw.turningOff && sw.jobs > 0 ? setConfirming(true) : apply(sw.turningOff))}
            />
          ) : null}

          {status !== 'active' && status !== 'off' && reason && !banner ? (
            <Text
              accessibilityRole="alert"
              style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * lineHeights.normal, color: status === 'invalid' ? colors.dangerText : colors.ink2 }}
            >
              {reason}
            </Text>
          ) : null}

          <FactTable
            rows={[
              { label: 'About', value: detail.description || null },
              status === 'off' ? { label: 'State', value: 'Off: left out of the skills index and refused when run. Applies from the next turn.' } : null,
              status === 'off' && sw.jobs ? { label: 'Jobs', value: `${sw.jobs} scheduled ${sw.jobs === 1 ? 'job uses' : 'jobs use'} it` } : null,
              { label: 'Requires', value: requires.length ? idList(requires.map((r) => r.name), (n) => requires.some((r) => r.name === n && !r.resolved)) : null },
              { label: 'Tools', value: tools.length ? idList(tools.map((t) => String(t).replace('__', '.'))) : null },
              { label: 'Keywords', value: Array.isArray(detail.keywords) && detail.keywords.length ? detail.keywords.join(', ') : null },
              { label: 'Version', value: skillVersion(detail) },
            ]}
          />

          {files.length > 0 ? (
            <View style={{ borderRadius: radii.surface, backgroundColor: colors.bgPane ?? colors.hover, overflow: 'hidden' }}>
              {files.map((f, i) => {
                const openable = f.kind === 'file';
                const Wrapper = openable ? Pressable : View;
                return (
                  <Wrapper
                    key={f.path}
                    accessibilityRole={openable ? 'button' : undefined}
                    accessibilityLabel={f.path}
                    onPress={openable ? () => router.push({
                      pathname: `/profile/${id}/brain/skill-file`,
                      params: { name: String(name), category: category ? String(category) : '', file: f.path },
                    }) : undefined}
                    style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3, minHeight: 44, paddingHorizontal: space.s5 }}
                  >
                    <Icon name={skillFileIcon(f)} size="xs" color={colors.ink2} />
                    <Text style={{ flex: 1, ...code(fonts, fontSizes.sm), color: colors.ink }} numberOfLines={1}>{f.path}</Text>
                    <Text style={meta}>{f.locked ? `${f.count} · ${f.mode ?? ''}` : f.kind === 'file' ? sizeLabel(f.size) : ''}</Text>
                    {openable ? <Icon name="chevron-right" size="xs" color={colors.ink4 ?? colors.ink3} /> : null}
                  </Wrapper>
                );
              })}
            </View>
          ) : null}

          {detail.body ? (
            <RichText size={fontSizes.md} color={colors.ink}>{detail.body}</RichText>
          ) : (
            <Text style={meta}>(empty)</Text>
          )}
        </ScrollView>
      )}
      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        title={`Turn off ${String(name)}?`}
        body={`${sw.jobs} scheduled ${sw.jobs === 1 ? 'job uses' : 'jobs use'} this skill. While it is off, their runs that call it fail. It applies from the next turn.`}
        typed={false}
        confirmLabel="Turn off"
        onConfirm={() => apply(true)}
      />
    </View>
  );
}
