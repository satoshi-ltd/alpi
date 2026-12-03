// Daemon: host.peers.pending_accept({profile, id, pubkey, address?, allow}).
// `id` is the LOCAL handle the current profile assigns the peer.

import { useLocalSearchParams } from 'expo-router';
import { useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { KeyboardPane } from '../../../../src/components/KeyboardPane';
import { SafeAreaView } from 'react-native-safe-area-context';
import { space } from '../../../../src/theme/tokens';

import { Button } from '../../../../src/components/Button';
import { Field } from '../../../../src/components/Field';
import { Eyebrow } from '../../../../src/components/Eyebrow';
import { ScreenHeader } from '../../../../src/components/ScreenHeader';
import { useToast } from '../../../../src/components/Toast';
import { useBack } from '../../../../src/hooks/useBack';
import { useDirtyBack } from '../../../../src/hooks/useDirtyBack';
import { useEndpoint } from '../../../../src/lib/EndpointContext';
import { useTheme } from '../../../../src/theme/ThemeContext';
import { ScopeToggles } from '../../../../src/features/peers/ScopeToggles';
import { code } from '../../../../src/theme/code';
import { profileLabel } from '../../../../src/lib/profileName';
import { toastFailed } from '../../../../../common/toastSpec.mjs';

export default function AcceptPendingPeer() {
  const { id, pubkey, address, suggested } = useLocalSearchParams();
  const goBack = useBack();
  const toast = useToast();
  const { call } = useEndpoint();
  const { colors, fonts, fontSizes } = useTheme();

  const [handle, setHandle] = useState(String(suggested ?? '').replace(/[^a-z0-9_-]/g, ''));
  const [scopes, setScopes] = useState(new Set(['link.ping', 'link.ask']));
  const [busy, setBusy] = useState(false);
  const initialHandle = String(suggested ?? '').replace(/[^a-z0-9_-]/g, '');
  const askBack = useDirtyBack(handle !== initialHandle || scopes.size !== 2 || !scopes.has('link.ping') || !scopes.has('link.ask'), goBack);

  const pubkeyStr = String(pubkey ?? '');
  const addressStr = String(address ?? '');
  const validHandle = useMemo(() => /^[a-z0-9_-]{2,}$/.test(handle), [handle]);
  const ready = validHandle && !busy && scopes.size > 0;

  const toggleScope = (s) => {
    const next = new Set(scopes);
    if (next.has(s)) next.delete(s);
    else next.add(s);
    setScopes(next);
  };

  const accept = async () => {
    if (!ready) return;
    setBusy(true);
    try {
      await call('host.peers.pending_accept', {
        profile: id,
        id: handle,
        pubkey: pubkeyStr,
        address: addressStr || undefined,
        allow: Array.from(scopes),
      });
      toast({ title: `@${handle} added`, kind: 'success' });
      askBack.leave();
    } catch (e) {
      toast(toastFailed('Couldn’t accept the peer', e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Accept peer"
        subtitle={`@${profileLabel(id)} · name · scopes`}
        onBack={askBack}
        right={<Button title="Accept" size="md" disabled={!ready} loading={busy} onPress={accept} />}
      />
      <KeyboardPane>
        <ScrollView contentContainerStyle={{ padding: space.s8, gap: space.s8 }} keyboardShouldPersistTaps="handled">
          <View style={{ gap: space.s2 }}>
            <Eyebrow>Pubkey</Eyebrow>
            <Text
              style={{ ...code(fonts, fontSizes.sm), color: colors.ink2 }}
              numberOfLines={2}
            >
              {pubkeyStr}
            </Text>
            {addressStr ? (
              <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}>
                {addressStr}
              </Text>
            ) : null}
          </View>

          <Field
            label="Handle (this profile)"
            value={handle}
            onChangeText={(t) => setHandle(t.replace(/[^a-zA-Z0-9_-]/g, '').toLowerCase())}
            placeholder="ledger · workshop"
            mono
            autoCapitalize="none"
            autoCorrect={false}
            helper={
              handle && !validHandle
                ? 'min 2 chars · a–z, 0–9, _, -'
                : `how this profile refers to the peer — visible only to you`
            }
          />

          <View style={{ gap: space.s3 }}>
            <Eyebrow>Allow scopes</Eyebrow>
            <ScopeToggles value={scopes} onToggle={toggleScope} />
          </View>
        </ScrollView>
      </KeyboardPane>
    </SafeAreaView>
  );
}
