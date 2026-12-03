import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../../../src/components/Pressable';
import { SafeAreaView } from 'react-native-safe-area-context';
import { space } from '../../../../src/theme/tokens';

import { Button } from '../../../../src/components/Button';
import { Pill } from '../../../../src/components/Pill';
import { Row, RowGroup, RowSeparator, SectionHeader } from '../../../../src/components/Row';
import { LoadFailed } from '../../../../src/components/LoadFailed';
import { Sheet } from '../../../../src/components/Sheet';
import { ScreenHeader } from '../../../../src/components/ScreenHeader';
import { useToast } from '../../../../src/components/Toast';
import { Bold, Code, ConfirmDialog } from '../../../../src/components/ConfirmDialog';
import { useBack } from '../../../../src/hooks/useBack';
import { useProfile } from '../../../../src/hooks/useSubject';
import { useEndpoint } from '../../../../src/lib/EndpointContext';
import { describeError } from '../../../../src/lib/rpc';
import { useTheme } from '../../../../src/theme/ThemeContext';
import { usePullRefresh } from '../../../../src/hooks/usePullRefresh';
import { EMPTY } from '../../../../../common/emptyCopy.mjs';
import { ListSkeleton } from '../../../../src/components/ListSkeleton';
import { Busy } from '../../../../src/components/Busy';
import { code } from '../../../../src/theme/code';
import { profileLabel } from '../../../../src/lib/profileName';
import { toastFailed } from '../../../../../common/toastSpec.mjs';
import { PullRefresh } from '../../../../src/components/PullRefresh';

export default function McpList() {
  const { id } = useLocalSearchParams();
  const router = useRouter();
  const goBack = useBack();
  const toast = useToast();
  const { call } = useEndpoint();
  const { colors, fonts, fontSizes } = useTheme();
  const pull = usePullRefresh(() => refresh?.());
  const { profile, loading, error, refresh } = useProfile(id);
  const [target, setTarget] = useState(null);
  const [confirmRemove, setConfirmRemove] = useState(null);
  const [tools, setTools] = useState(null);
  const [toolsError, setToolsError] = useState(null);
  const [toolsAttempt, setToolsAttempt] = useState(0);

  // Daemon profile summary uses `mcps` (alpi/host/device_state.py::_mcp_servers). Each entry: {name, command, args[], env_keys[]}.
  const servers = profile?.mcps ?? [];

  useEffect(() => {
    if (!target) return undefined;
    const name = target.name;
    let cancelled = false;
    setTools(null);
    setToolsError(null);
    call('host.mcp.tools', { profile: id, name })
      .then((res) => { if (!cancelled) setTools(res?.tools ?? []); })
      .catch((e) => { if (!cancelled) { setToolsError(describeError(e)); setTools([]); } });
    return () => { cancelled = true; };
  }, [target?.name, id, call, toolsAttempt]);

  const remove = async (name) => {
    try {
      await call('host.mcp.remove', { profile: id, name });
      toast({ title: 'MCP server removed', hint: name, kind: 'success' });
      refresh();
    } catch (e) {
      toast(toastFailed('Couldn’t remove the MCP server', e));
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="MCP servers"
        subtitle={`@${profileLabel(id)} · ${servers.length} registered`}
        onBack={goBack}
        right={<Button title="+ Add" size="md" variant="ghost" onPress={() => router.push(`/profile/${id}/mcp/new`)} />}
      />
      <ScrollView refreshControl={<PullRefresh refreshing={pull.refreshing} onRefresh={pull.onRefresh} />}>
        {loading && servers.length === 0 ? (
          <ListSkeleton rows={3} label="Loading MCP servers" style={{ marginTop: space.s5 }} />
        ) : error && !profile ? (
          <LoadFailed inline label="MCP servers" error={error} onRetry={() => refresh?.()} />
        ) : (
          <RowGroup style={{ marginTop: space.s5 }}>
            {servers.length === 0 ? (
              <Row label={EMPTY.mcp.title} helper={EMPTY.mcp.hint} chevron={false} />
            ) : (
              servers.map((s, i) => {
                const argLine = (s.args ?? []).join(' ');
                return (
                  <View key={s.name}>
                    {i > 0 ? <RowSeparator /> : null}
                    <Pressable
                      onPress={() => setTarget(s)}
                      accessibilityRole="button"
                      android_ripple={{ color: colors.pressed }}
                      style={({ pressed }) => ({
                        paddingHorizontal: space.s7,
                        paddingVertical: space.s6,
                        gap: space.s1,
                        backgroundColor: pressed ? colors.pressed : 'transparent',
                      })}
                    >
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3 }}>
                        <Text style={{ flex: 1, fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.ink }}>
                          {s.name}
                        </Text>
                        {(s.env_keys ?? []).length > 0 ? (
                          <Pill tone="on">{s.env_keys.length} env</Pill>
                        ) : null}
                      </View>
                      <Text
                        numberOfLines={1}
                        ellipsizeMode="tail"
                        style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}
                      >
                        {s.command} {argLine}
                      </Text>
                    </Pressable>
                  </View>
                );
              })
            )}
          </RowGroup>
        )}
      </ScrollView>
      <Sheet
        open={!!target}
        onClose={() => setTarget(null)}
        title={target?.name ?? ''}
        subtitle={target ? `${target.command} ${(target.args ?? []).join(' ')}` : ''}
        primaryAction={
          target
            ? {
                label: 'Remove server',
                variant: 'danger',
                onPress: () => {
                  const name = target.name;
                  setTarget(null);
                  setConfirmRemove(name);
                },
              }
            : undefined
        }
      >
        <ScrollView contentContainerStyle={{ paddingBottom: space.s6 }}>
          {(target?.env_keys ?? []).length > 0 ? (
            <View
              style={{
                flexDirection: 'row',
                flexWrap: 'wrap',
                gap: space.s2,
                paddingHorizontal: space.s7,
                paddingBottom: space.s5,
              }}
            >
              {target.env_keys.map((k) => (
                <Pill key={k} tone="on">{k}</Pill>
              ))}
            </View>
          ) : null}
          <SectionHeader bare>
            {`tools${Array.isArray(tools) && tools.length ? ` · ${tools.length}` : ''}`}
          </SectionHeader>
          {tools === null ? (
            <Busy size={18} label="Handshaking with the server" style={{ paddingHorizontal: space.s7, paddingVertical: space.s4 }} />
          ) : toolsError ? (
            <LoadFailed inline showDetail label="tools" error={toolsError} onRetry={() => setToolsAttempt((n) => n + 1)} />
          ) : tools.length === 0 ? (
            <Text
              style={{
                fontFamily: fonts.sans.regular,
                color: colors.ink3,
                fontSize: fontSizes.sm,
                paddingHorizontal: space.s7,
                paddingVertical: space.s3,
              }}
            >
              {EMPTY.mcpTools.title}
            </Text>
          ) : (
            tools.map((t) => (
              <View key={t.name} style={{ paddingHorizontal: space.s7, paddingVertical: space.s3, gap: 2 }}>
                <Text style={{ ...code(fonts, fontSizes.sm), color: colors.ink }}>{t.name}</Text>
                {t.description ? (
                  <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, lineHeight: fontSizes.xs * 1.4 }}>
                    {t.description}
                  </Text>
                ) : null}
              </View>
            ))
          )}
        </ScrollView>
      </Sheet>
      <ConfirmDialog
        open={!!confirmRemove}
        onClose={() => setConfirmRemove(null)}
        title={`Remove MCP ${confirmRemove ?? ''}`}
        body={
          <>
            Detaches <Code>{confirmRemove}</Code> from this profile. The daemon stops launching it as a subprocess and the tools it exposed disappear. <Bold>Re-add manually to bring it back.</Bold>
          </>
        }
        expected={confirmRemove ?? ''}
        confirmLabel="Remove server"
        onConfirm={() => {
          const name = confirmRemove;
          setConfirmRemove(null);
          remove(name);
        }}
      />
    </SafeAreaView>
  );
}
