import { useEffect, useState } from 'react';
import { View } from 'react-native';

import { Button } from '../../components/Button';
import { Field } from '../../components/Field';
import { Pill } from '../../components/Pill';
import { useToast } from '../../components/Toast';
import { space } from '../../theme/tokens';
import { canDraftIdentity, draftIdentity, saveIdentity } from './identityDraft';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export function IdentityEditor({ profileId, profile, call, onSaved }) {
  const toast = useToast();
  const baseline = profile?.bio ?? '';
  const [text, setText] = useState(baseline);
  const [busy, setBusy] = useState(null);

  useEffect(() => {
    setText(baseline);
  }, [baseline]);

  const dirty = text !== baseline;

  const save = async () => {
    setBusy('save');
    try {
      await saveIdentity(call, profileId, text);
      toast({ title: 'Identity saved', kind: 'success' });
      await onSaved?.();
    } catch (e) {
      toast(toastFailed('Couldn’t save the identity', e));
    } finally {
      setBusy(null);
    }
  };

  const draft = async () => {
    if (!canDraftIdentity(profile)) {
      toast({ title: 'Set a model first', hint: 'Drafting needs a model', kind: 'warning' });
      return;
    }
    setBusy('draft');
    try {
      const bio = await draftIdentity(call, profileId);
      if (bio) {
        setText(bio);
        toast({ title: 'Identity drafted', hint: 'From AGENT.md', kind: 'success' });
      } else {
        toast({ title: 'Nothing to draft from', hint: 'AGENT.md may be missing or too short', kind: 'warning' });
      }
    } catch (e) {
      toast(toastFailed('Couldn’t draft the identity', e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <View style={{ gap: space.s3 }}>
      <Field
        value={text}
        onChangeText={busy === 'save' ? () => {} : setText}
        multiline
        rows={3}
        placeholder="public identity — visible to peers"
      />
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s4 }}>
        {dirty ? (
          <>
            <Pill tone="warn">draft</Pill>
            <Button title="Discard" variant="ghost" size="sm" disabled={busy != null} onPress={() => setText(baseline)} />
            <Button title="Save" variant="primary" size="sm" loading={busy === 'save'} disabled={busy === 'draft'} onPress={save} />
          </>
        ) : null}
        <View style={{ flex: 1 }} />
        <Button title="Draft" variant="ghost" size="sm" loading={busy === 'draft'} disabled={busy === 'save'} onPress={draft} />
      </View>
    </View>
  );
}
