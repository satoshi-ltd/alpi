// Daemon: host.peers.add. ALP scopes (peer.may_call): link.ping/ask/cancel. Alias set out-of-band in peers.yaml.

import { useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ScrollView, View } from 'react-native';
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
import { profileLabel } from '../../../../src/lib/profileName';
import { toastFailed } from '../../../../../common/toastSpec.mjs';

export default function AddPeer() {
  const { id } = useLocalSearchParams();
  const goBack = useBack();
  const toast = useToast();
  const { call } = useEndpoint();
  const { colors } = useTheme();

  const [handle, setHandle] = useState('');
  const [pubkey, setPubkey] = useState('');
  const [address, setAddress] = useState('');
  const [scopes, setScopes] = useState(new Set(['link.ping', 'link.ask']));
  const [busy, setBusy] = useState(false);
  const scopesChanged = scopes.size !== 2 || !scopes.has('link.ping') || !scopes.has('link.ask');
  const askBack = useDirtyBack(!!(handle.trim() || pubkey.trim() || address.trim()) || scopesChanged, goBack);

  const ready = handle.trim() && pubkey.trim() && scopes.size > 0 && !busy;

  const toggle = (sid) => {
    const next = new Set(scopes);
    if (next.has(sid)) next.delete(sid);
    else next.add(sid);
    setScopes(next);
  };

  const save = async () => {
    if (!ready) return;
    setBusy(true);
    try {
      await call('host.peers.add', {
        profile: id,
        id: handle.trim(),
        pubkey: pubkey.trim(),
        address: address.trim() || undefined,
        allow: Array.from(scopes),
      });
      toast({ title: `@${handle} added`, kind: 'success' });
      askBack.leave();
    } catch (e) {
      toast(toastFailed('Couldn’t add the peer', e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Add peer"
        subtitle={`@${profileLabel(id)} · trust another alpi`}
        onBack={askBack}
        right={<Button title="Add" size="md" disabled={!ready} loading={busy} onPress={save} />}
      />
      <KeyboardPane>
        <ScrollView contentContainerStyle={{ padding: space.s8, gap: space.s8 }} keyboardShouldPersistTaps="handled">
          <Field
            label="Handle"
            value={handle}
            onChangeText={(t) => setHandle(t.replace(/[^a-zA-Z0-9_-]/g, ''))}
            placeholder="doc · ledger"
            mono
            autoCapitalize="none"
            autoCorrect={false}
            helper="how this peer will appear in @mentions on this profile"
          />
          <Field
            label="Public key"
            value={pubkey}
            onChangeText={setPubkey}
            placeholder="base64 ed25519 pubkey"
            mono
            autoCapitalize="none"
            autoCorrect={false}
            multiline
            rows={3}
          />
          <Field
            label="Address (optional)"
            value={address}
            onChangeText={setAddress}
            placeholder="100.114.140.25:49200"
            mono
            autoCapitalize="none"
            autoCorrect={false}
            helper="empty for intra-machine peers · Tailscale/WireGuard/LAN IP:port"
          />

          <View style={{ gap: space.s3 }}>
            <Eyebrow>Allow scopes</Eyebrow>
            <ScopeToggles value={scopes} onToggle={toggle} />
          </View>
        </ScrollView>
      </KeyboardPane>
    </SafeAreaView>
  );
}
