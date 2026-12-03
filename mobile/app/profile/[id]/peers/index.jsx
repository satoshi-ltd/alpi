import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../../../src/components/Pressable';
import { SafeAreaView } from 'react-native-safe-area-context';
import { radii, space } from '../../../../src/theme/tokens';

import { Button } from '../../../../src/components/Button';
import { Fold } from '../../../../src/components/Fold';
import { Pill } from '../../../../src/components/Pill';
import { Row, RowGroup, RowSeparator, SectionHeader } from '../../../../src/components/Row';
import { ScreenHeader } from '../../../../src/components/ScreenHeader';
import { useToast } from '../../../../src/components/Toast';
import { useBack } from '../../../../src/hooks/useBack';
import { usePeersPending, useProfileSummaries } from '../../../../src/hooks/useDaemonData';
import { useProfile } from '../../../../src/hooks/useSubject';
import { useEndpoint } from '../../../../src/lib/EndpointContext';
import { accentForPubkey, shapeForPubkey } from '../../../../src/lib/localShape';
import { useTheme } from '../../../../src/theme/ThemeContext';
import { EMPTY } from '../../../../../common/emptyCopy.mjs';
import { ListSkeleton } from '../../../../src/components/ListSkeleton';
import { PendingPeerActions } from '../../../../src/features/peers/PendingPeerActions';
import { code } from '../../../../src/theme/code';
import { profileLabel } from '../../../../src/lib/profileName';
import { toastFailed } from '../../../../../common/toastSpec.mjs';

function shortPubkey(pk) {
  if (!pk) return '—';
  return `${pk.slice(0, 6)}…${pk.slice(-4)}`;
}

export default function PeersList() {
  const { id } = useLocalSearchParams();
  const router = useRouter();
  const goBack = useBack();
  const toast = useToast();
  const summaries = useProfileSummaries();
  const { call } = useEndpoint();
  const { colors, fonts, fontSizes } = useTheme();
  const { profile, loading, refreshDetail } = useProfile(id);
  const pendingQ = usePeersPending(id);

  useFocusEffect(useCallback(() => {
    refreshDetail?.();
    pendingQ.refresh?.();
  }, [refreshDetail, pendingQ.refresh]));

  // Peer shape: {id, pubkey, address, alias, allow}. No liveness — host.peers.ping is separate, skipped for cost.
  const peers = profile?.peers ?? [];
  const pending = pendingQ.data?.pending ?? [];

  const discard = async (pubkey) => {
    try {
      await call('host.peers.pending_discard', { profile: id, pubkey });
      toast({ title: 'Request discarded', hint: shortPubkey(pubkey), kind: 'success' });
      pendingQ.refresh?.();
      refreshDetail?.();
    } catch (e) {
      toast(toastFailed('Couldn’t discard the request', e));
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Peers"
        subtitle={`@${profileLabel(id)} · ${peers.length} trusted${pending.length ? ` · ${pending.length} pending` : ''}`}
        onBack={goBack}
        right={<Button title="+ Add" size="md" variant="ghost" onPress={() => router.push(`/profile/${id}/peers/new`)} />}
      />
      <ScrollView contentContainerStyle={{ paddingBottom: space.s9 }}>
        {/* Pending pairing requests — show first when present so the user sees them before the trusted list. Tap → accept screen with handle + scopes form. Discard kills the request immediately. */}
        {pending.length > 0 ? (
          <>
            <SectionHeader>Pending requests · {pending.length}</SectionHeader>
            <RowGroup>
              {pending.map((p, i) => (
                <View key={p.pubkey}>
                  {i > 0 ? <RowSeparator /> : null}
                  <View
                    style={{
                      flexDirection: 'row',
                      alignItems: 'center',
                      gap: space.s4,
                      paddingHorizontal: space.s7,
                      paddingVertical: space.s6,
                    }}
                  >
                    <Fold shape={shapeForPubkey(summaries, p.pubkey)} color={accentForPubkey(summaries, p.pubkey)} size="md" />
                    <View style={{ flex: 1, gap: space.s1 }}>
                      <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink }} numberOfLines={1}>
                        {p.local_profile ? `@${p.local_profile}` : shortPubkey(p.pubkey)}
                      </Text>
                      <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }} numberOfLines={1}>
                        {p.address ?? p.pubkey}
                      </Text>
                    </View>
                    <PendingPeerActions
                      onDiscard={() => discard(p.pubkey)}
                      onAccept={() =>
                        router.push({
                          pathname: `/profile/${id}/peers/accept`,
                          params: { pubkey: p.pubkey, address: p.address ?? '', suggested: p.local_profile ?? '' },
                        })
                      }
                    />
                  </View>
                </View>
              ))}
            </RowGroup>
          </>
        ) : null}

        <SectionHeader>Trusted</SectionHeader>
        {loading && peers.length === 0 ? (
          <ListSkeleton rows={3} label="Loading trusted peers" />
        ) : (
          <RowGroup>
            {peers.length === 0 ? (
              <Row label={EMPTY.peers.title} helper={EMPTY.peers.hint} chevron={false} />
            ) : (
              peers.map((p, i) => (
                <View key={p.id ?? i}>
                  {i > 0 ? <RowSeparator /> : null}
                  <Row
                    leading={<Fold shape={shapeForPubkey(summaries, p.pubkey)} color={accentForPubkey(summaries, p.pubkey)} size="md" />}
                    label={`@${p.id}`}
                    helper={p.alias || p.address || 'intra-machine'}
                    value={
                      // Scope count as proxy for reach — no liveness in daemon summary.
                      <Pill tone={(p.allow ?? []).includes('link.ask') ? 'on' : undefined} off={!(p.allow ?? []).includes('link.ask')}>
                        {(p.allow ?? []).length} scope{(p.allow ?? []).length === 1 ? '' : 's'}
                      </Pill>
                    }
                    onPress={() => router.push(`/profile/${id}/peers/${p.id}`)}
                  />
                </View>
              ))
            )}
          </RowGroup>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}
