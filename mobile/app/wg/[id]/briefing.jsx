import { useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView } from 'react-native';
import { KeyboardPane } from '../../../src/components/KeyboardPane';
import { SafeAreaView } from 'react-native-safe-area-context';
import { space } from '../../../src/theme/tokens';

import { Button } from '../../../src/components/Button';
import { Field } from '../../../src/components/Field';
import { ScreenHeader } from '../../../src/components/ScreenHeader';
import { useToast } from '../../../src/components/Toast';
import { useBack } from '../../../src/hooks/useBack';
import { useDirtyBack } from '../../../src/hooks/useDirtyBack';
import { useWorkgroup } from '../../../src/hooks/useSubject';
import { useEndpoint } from '../../../src/lib/EndpointContext';
import { useTheme } from '../../../src/theme/ThemeContext';
import { AdminGuard } from '../../../src/components/AdminGuard';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export default function EditBriefingRoute() {
  return (
    <AdminGuard>
      <EditBriefing />
    </AdminGuard>
  );
}

function EditBriefing() {
  const { id } = useLocalSearchParams();
  const goBack = useBack();
  const toast = useToast();
  const { call } = useEndpoint();
  const { colors } = useTheme();
  const { workgroup: wg } = useWorkgroup(id);
  const [text, setText] = useState('');

  useEffect(() => {
    if (wg?.briefing != null) setText(wg.briefing);
  }, [wg?.briefing]);

  const dirty = text !== (wg?.briefing ?? '');
  const askBack = useDirtyBack(dirty, goBack);

  const save = async () => {
    if (!wg) return;
    try {
      // host.workgroup.update accepts briefing; _action handles only pause/resume/leave.
      await call('host.workgroup.update', {
        profile: wg.profile,
        wg_id: id,
        briefing: text,
      });
      toast({ title: 'Briefing saved', kind: 'success' });
      goBack();
    } catch (e) {
      toast(toastFailed('Couldn’t save the briefing', e));
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title="Briefing"
        subtitle={`#${id} · what this decides`}
        onBack={askBack}
        right={<Button title="Save" size="md" onPress={save} />}
      />
      <KeyboardPane>
        <ScrollView contentContainerStyle={{ padding: space.s8 }}>
          <Field
            value={text}
            onChangeText={setText}
            multiline
            rows={14}
            placeholder="What kind of decisions does this workgroup own…"
          />
        </ScrollView>
      </KeyboardPane>
    </SafeAreaView>
  );
}
