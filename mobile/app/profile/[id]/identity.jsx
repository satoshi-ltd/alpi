import { useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { KeyboardPane } from '../../../src/components/KeyboardPane';
import { SafeAreaView } from 'react-native-safe-area-context';
import { space } from '../../../src/theme/tokens';

import { Button } from '../../../src/components/Button';
import { Field } from '../../../src/components/Field';
import { ScreenHeader } from '../../../src/components/ScreenHeader';
import { useToast } from '../../../src/components/Toast';
import { useBack } from '../../../src/hooks/useBack';
import { useDirtyBack } from '../../../src/hooks/useDirtyBack';
import { useProfile } from '../../../src/hooks/useSubject';
import { useEndpoint } from '../../../src/lib/EndpointContext';
import { canDraftIdentity, draftIdentity, saveIdentity } from '../../../src/features/settings/identityDraft';
import { useTheme } from '../../../src/theme/ThemeContext';
import { profileLabel } from '../../../src/lib/profileName';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export default function EditIdentity() {
  const { id } = useLocalSearchParams();
  const goBack = useBack();
  const toast = useToast();
  const { colors, fonts, fontSizes } = useTheme();
  const { call } = useEndpoint();
  const { profile } = useProfile(id);
  const [text, setText] = useState('');
  const [drafting, setDrafting] = useState(false);

  useEffect(() => {
    if (profile?.bio != null) setText(profile.bio);
  }, [profile?.bio]);

  const dirty = text !== (profile?.bio ?? '');
  const askBack = useDirtyBack(dirty, goBack);

  const save = async () => {
    try {
      await saveIdentity(call, id, text);
      toast({ title: 'Identity saved', kind: 'success', subject: id });
      goBack();
    } catch (e) {
      toast(toastFailed('Couldn’t save the identity', e, { subject: id }));
    }
  };

  const draft = async () => {
    if (drafting) return;
    if (!canDraftIdentity(profile)) {
      toast({ title: 'Set a model first', hint: 'Drafting needs a model', kind: 'warning' });
      return;
    }
    setDrafting(true);
    try {
      const bio = await draftIdentity(call, id);
      if (bio) {
        setText(bio);
        toast({ title: 'Identity drafted', hint: 'From AGENT.md', kind: 'success', subject: id });
      } else {
        toast({ title: 'Nothing to draft from', hint: 'AGENT.md may be missing or too short', kind: 'warning' });
      }
    } catch (e) {
      toast(toastFailed('Couldn’t draft the identity', e, { subject: id }));
    } finally {
      setDrafting(false);
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Identity"
        subtitle={`@${profileLabel(id)} · public bio`}
        onBack={askBack}
        right={<Button title="Save" size="md" onPress={save} />}
      />
      <KeyboardPane>
        <ScrollView contentContainerStyle={{ padding: space.s8, gap: space.s6 }} keyboardShouldPersistTaps="handled">
          <Field
            value={text}
            onChangeText={setText}
            multiline
            rows={12}
            placeholder="one-line public identity — visible to peers"
            autoCapitalize="sentences"
          />
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s5 }}>
            <View style={{ flex: 1 }}>
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, lineHeight: fontSizes.xs * 1.6 }}>
                Need a starting point? Tap Draft — the agent reads <Text style={{ color: colors.ink2 }}>AGENT.md</Text> and writes a one-liner.
              </Text>
            </View>
            <Button title="Draft" size="md" variant="ghost" onPress={draft} loading={drafting} disabled={drafting} />
          </View>
        </ScrollView>
      </KeyboardPane>
    </SafeAreaView>
  );
}
