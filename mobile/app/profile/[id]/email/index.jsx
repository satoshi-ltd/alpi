import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../../../src/components/Pressable';
import { SafeAreaView } from 'react-native-safe-area-context';

import { ActionSheet } from '../../../../src/components/ActionSheet';
import { Button } from '../../../../src/components/Button';
import { Icon } from '../../../../src/components/Icon';
import { Pill } from '../../../../src/components/Pill';
import { Row, RowGroup, RowSeparator } from '../../../../src/components/Row';
import { ScreenHeader } from '../../../../src/components/ScreenHeader';
import { useBack } from '../../../../src/hooks/useBack';
import { useEmailAccounts } from '../../../../src/hooks/useDaemonData';
import { usePullRefresh } from '../../../../src/hooks/usePullRefresh';
import { useEventEffect } from '../../../../src/hooks/useEvents';
import { EMAIL_TYPE_LABELS } from '../../../../src/lib/emailAccounts';
import { space } from '../../../../src/theme/tokens';
import { useTheme } from '../../../../src/theme/ThemeContext';
import { LoadFailed } from '../../../../src/components/LoadFailed';
import { EMPTY } from '../../../../../common/emptyCopy.mjs';
import { ListSkeleton } from '../../../../src/components/ListSkeleton';
import { profileLabel } from '../../../../src/lib/profileName';
import { PullRefresh } from '../../../../src/components/PullRefresh';

export default function EmailList() {
  const { id } = useLocalSearchParams();
  const router = useRouter();
  const goBack = useBack();
  const { colors, fonts, fontSizes } = useTheme();
  const pull = usePullRefresh(() => accounts.refresh?.());
  const accounts = useEmailAccounts(id);
  const [chooser, setChooser] = useState(false);

  useEventEffect('email_changed', (ev) => {
    if (ev?.data?.profile && ev.data.profile !== id) return;
    accounts.refresh?.();
  });

  const list = accounts.data?.accounts ?? [];

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Email"
        subtitle={`@${profileLabel(id)} · ${list.length} account${list.length === 1 ? '' : 'S'}`}
        onBack={goBack}
        right={<Button title="+ Add" size="md" variant="ghost" onPress={() => setChooser(true)} />}
      />
      <ScrollView refreshControl={<PullRefresh refreshing={pull.refreshing} onRefresh={pull.onRefresh} />}>
        {accounts.loading && !accounts.data ? (
          <ListSkeleton rows={2} label="Loading email accounts" style={{ marginTop: space.s5 }} />
        ) : accounts.error && !accounts.data ? (
          <LoadFailed inline label="email accounts" error={accounts.error} onRetry={() => accounts.refresh?.()} />
        ) : (
          <RowGroup style={{ marginTop: space.s5 }}>
            {list.length === 0 ? (
              <Row label={EMPTY.email.title} helper={EMPTY.email.hint} chevron={false} />
            ) : (
              list.map((a, i) => {
                const type = EMAIL_TYPE_LABELS[a.type] ?? a.type;
                return (
                  <View key={a.id}>
                    {i > 0 ? <RowSeparator /> : null}
                    <Pressable
                      onPress={() => router.push(`/profile/${id}/email/${a.id}`)}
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
                        <Text
                          numberOfLines={1}
                          ellipsizeMode="middle"
                          style={{ flex: 1, fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.ink }}
                        >
                          {a.address}
                        </Text>
                        {a.configured ? <Pill tone="on">on</Pill> : <Pill off>off</Pill>}
                      </View>
                      <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>
                        {type}
                      </Text>
                    </Pressable>
                  </View>
                );
              })
            )}
          </RowGroup>
        )}
      </ScrollView>
      <ActionSheet
        open={chooser}
        onClose={() => setChooser(false)}
        title="Add email account"
        description="Gmail accounts are added by completing the OAuth grant on the alpi desktop app — here you can add an IMAP / SMTP account."
        actions={[
          {
            id: 'imap',
            label: 'IMAP / SMTP',
            icon: <Icon name="server" size="md" color={colors.ink} />,
            onPress: () => {
              setChooser(false);
              router.push(`/profile/${id}/email/new`);
            },
          },
        ]}
      />
    </SafeAreaView>
  );
}
