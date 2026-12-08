import { useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { DeadEnd } from '../../components/DeadEnd';
import { radii, space } from '../../theme/tokens';

import { Pill } from '../../components/Pill';
import { Eyebrow } from '../../components/Eyebrow';
import { ScreenHeader } from '../../components/ScreenHeader';
import { PanelHeader } from '../profile/PanelHeader';
import { useTools } from '../../hooks/useDaemonData';
import { useTheme } from '../../theme/ThemeContext';
import { Busy } from '../../components/Busy';
import { useBusyVisible } from '../../hooks/useBusyVisible';
import { SubtitleSkeleton } from '../../components/SubtitleSkeleton';
import { DetailHead } from '../../components/DetailHead';
import { FactTable } from '../../components/FactTable';
import { code } from '../../theme/code';
import { Button } from '../../components/Button';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { useToast } from '../../components/Toast';
import { useEndpoint } from '../../lib/EndpointContext';
import { toastFailed } from '../../../../common/toastSpec.mjs';
import { toolSwitch, toolSwitchNeedsConfirm } from '../../../../common/toolSwitchRules.mjs';

function formatType(schema) {
  if (!schema) return '—';
  if (schema.type) return Array.isArray(schema.type) ? schema.type.join('|') : schema.type;
  if (schema.enum) return 'enum';
  return 'any';
}

export function ToolDetail({ profile: id, name, embedded = false, onBack }) {
  const { colors, fonts, fontSizes } = useTheme();
  const tools = useTools(id);
  const { call } = useEndpoint();
  const toast = useToast();
  const [confirming, setConfirming] = useState(false);
  const [switching, setSwitching] = useState(false);
  const tool = useMemo(
    () => (tools.data?.tools ?? []).find((t) => t.name === String(name)) ?? null,
    [tools.data, name],
  );
  const opening = tools.loading && !tools.data;
  const holding = useBusyVisible(opening);

  if (opening || holding) {
    return (
      <View style={{ flex: 1 }}>
        {embedded ? null : <ScreenHeader title={String(name ?? '')} subtitle={<SubtitleSkeleton />} onBack={onBack} />}
        <Busy fill visible={holding} label="Opening the tool" />
      </View>
    );
  }

  if (!tool) {
    return (
      <View style={{ flex: 1 }}>
        {embedded ? null : <ScreenHeader title={String(name ?? '')} subtitle="Tool · not found" onBack={onBack} />}
        <DeadEnd copy="missingTool" error={tools.error} onRetry={tools.refresh} label="this tool" />
      </View>
    );
  }

  const props = tool.parameters?.properties || {};
  const required = new Set(tool.parameters?.required || []);
  const params = Object.entries(props);
  const sw = toolSwitch(tool);
  const apply = async () => {
    setConfirming(false);
    setSwitching(true);
    try {
      await call('host.tools.set_denied', { profile: String(id), name: tool.name, denied: sw.turningOff });
      toast({ title: `${tool.name} ${sw.turningOff ? 'off' : 'on'} — applies from the next turn`, kind: 'success', subject: String(id) });
    } catch (e) {
      toast(toastFailed(`Could not turn ${tool.name} ${sw.turningOff ? 'off' : 'on'}`, e?.message ?? e, { subject: String(id) }));
    } finally {
      setSwitching(false);
      (tools.invalidate ?? tools.refresh)?.();
    }
  };

  return (
    <View style={{ flex: 1 }}>
      {embedded ? null : <PanelHeader profile={id} section={tool.category ? `Tools · ${String(tool.category)}` : 'Tools'} onBack={onBack} />}
      <ScrollView contentContainerStyle={{ padding: space.s8, gap: space.s6, paddingBottom: space.s10 }}>
        <DetailHead
          title={tool.name}
          state={sw.word}
          id={tool.name}
        />
        {sw.action ? (
          <Button
            title={sw.action}
            accessibilityLabel={`${sw.action} ${tool.name}`}
            variant={sw.turningOff ? 'secondary' : 'primary'}
            fullWidth
            loading={switching}
            onPress={() => (toolSwitchNeedsConfirm(tool.name, sw.turningOff) ? setConfirming(true) : apply())}
          />
        ) : null}
        <FactTable
          rows={[
            { label: 'About', value: tool.description || null },
            { label: 'Category', value: tool.category || null },
            sw.word === 'off' ? { label: 'State', value: 'Off for this profile. Applies from the next turn.' } : null,
            sw.word === 'denied' ? { label: 'State', value: `Denied by ${sw.deniedBy.length ? sw.deniedBy.join(', ') : 'tools.deny'} in config.yaml; change it there.` } : null,
          ]}
        />
        <Eyebrow style={{ marginTop: space.s3 }}>Parameters</Eyebrow>
        {params.length === 0 ? (
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
            No parameters
          </Text>
        ) : (
          params.map(([key, schema]) => (
            <View
              key={key}
              style={{
                padding: space.s5,
                gap: space.s2,
                backgroundColor: colors.field,
                borderRadius: radii.surface,
              }}
            >
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3 }}>
                <Text style={{ ...code(fonts, fontSizes.md, 'medium'), color: colors.ink }}>
                  {key}
                </Text>
                <Pill>{formatType(schema)}</Pill>
                {required.has(key) ? <Pill tone="on">required</Pill> : null}
              </View>
              {schema.description ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink2 }}>
                  {schema.description}
                </Text>
              ) : null}
            </View>
          ))
        )}
      </ScrollView>
      <ConfirmDialog
        open={confirming}
        onClose={() => setConfirming(false)}
        title={`Turn ${tool.name} ${sw.turningOff ? 'off' : 'on'} for this profile?`}
        body={sw.turningOff ? `The agent stops seeing ${tool.name} from its next turn.` : `The agent can use ${tool.name} from its next turn.`}
        typed={false}
        confirmLabel={sw.turningOff ? 'Turn off' : 'Turn on'}
        onConfirm={apply}
      />
    </View>
  );
}
