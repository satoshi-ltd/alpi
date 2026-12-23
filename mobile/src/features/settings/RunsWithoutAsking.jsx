import { useState } from 'react';

import { Button } from '../../components/Button';
import { Row, RowGroup, SectionHeader } from '../../components/Row';
import { useToast } from '../../components/Toast';
import { useRunsWithoutAsking } from '../../hooks/useDaemonData';
import { useEndpoint } from '../../lib/EndpointContext';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export function RunsWithoutAsking({ profile }) {
  const { call } = useEndpoint();
  const toast = useToast();
  const { rows, invalidate } = useRunsWithoutAsking(profile);
  const [busy, setBusy] = useState(null);

  const askAgain = async (entry) => {
    setBusy(entry);
    try {
      await call('host.approval.ask_again', { profile, entry });
      toast({ title: `alpi asks again before ${entry}`, kind: 'success', subject: profile });
    } catch (e) {
      toast(toastFailed(`Couldn’t change ${entry}`, e, { subject: profile }));
    } finally {
      await invalidate();
      setBusy(null);
    }
  };

  if (!rows.length) return null;
  return (
    <>
      <SectionHeader>Runs without asking</SectionHeader>
      <RowGroup>
        {rows.map((row) => (
          <Row
            key={row.entry}
            label={row.entry}
            labelLines={2}
            helper={row.note || undefined}
            value={
              <Button
                title="Ask again"
                size="sm"
                loading={busy === row.entry}
                disabled={!!busy}
                accessibilityLabel={`Ask again before ${row.entry}`}
                onPress={() => askAgain(row.entry)}
              />
            }
            chevron={false}
          />
        ))}
      </RowGroup>
    </>
  );
}
