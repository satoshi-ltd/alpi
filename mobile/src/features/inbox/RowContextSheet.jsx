import { useRouter } from 'expo-router';
import { useEffect } from 'react';

import { ActionSheet } from '../../components/ActionSheet';
import { LiftedMenu } from '../../components/LiftedMenu';
import { useExitSnapshot } from '../../components/useExitSnapshot';
import { Icon } from '../../components/Icon';
import { useToast } from '../../components/Toast';
import { useCanAdminEarly } from '../../hooks/useActiveRole';
import { seedCache } from '../../hooks/useDaemonData';
import { useEndpoint } from '../../lib/EndpointContext';
import { tap } from '../../lib/haptics';
import { useTheme } from '../../theme/ThemeContext';
import { profileLabel } from '../../lib/profileName';
import { isDefaultProfile } from '../../../../common/rosterOrder.mjs';
import { InboxRow } from './InboxRow';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export function RowContextSheet({ target, onClose, onPin, onOpenSettings }) {
  const { colors } = useTheme();
  const router = useRouter();
  const toast = useToast();
  const { call, endpoint } = useEndpoint();
  const canAdmin = useCanAdminEarly();
  const open = !!target;
  const title = target
    ? (target.kind === 'profile'
        ? `@${profileLabel(target.id)}`
        : `#${target.name || target.label || target.id}`)
    : '';
  const subtitle = target ? (target.kind === 'profile' ? 'profile' : 'workgroup') : '';

  const togglePause = async (row) => {
    try {
      await call('host.config.set_field', {
        profile: row.id,
        key: 'paused',
        value: row.paused ? 'false' : 'true',
      });
      toast({ title: `${profileLabel(row.id)} ${row.paused ? 'resumed' : 'paused'}`, subject: { name: row.id, shape: row.shape, accent: row.accent } });
      const fresh = await call('host.profile.summaries', {});
      seedCache(endpoint?.id, 'host.profile.summaries', {}, fresh);
    } catch (e) {
      toast(toastFailed(`Couldn’t ${row.paused ? 'resume' : 'pause'} ${profileLabel(row.id)}`, e, { subject: { name: row.id, shape: row.shape, accent: row.accent } }));
    }
  };

  const settingsPath = (row, intent) =>
    `${row.kind === 'workgroup' ? `/wg/${row.id}` : `/profile/${row.id}`}/settings${intent ? `?intent=${intent}` : ''}`;

  const pinnable = !!target && !(target.kind === 'profile' && isDefaultProfile(target.raw ?? target));

  const actions = target
    ? [
        ...(pinnable
          ? [
              {
                id: 'pin',
                label: target.pinned ? 'Unpin' : 'Pin',
                icon: <Icon name="pin" size="md" color={colors.ink2} />,
                onPress: () => {
                  tap();
                  onPin?.(target);
                },
              },
              ...(canAdmin ? [{ id: 'sep-actions', divider: true }] : []),
            ]
          : []),
        ...(canAdmin && target.kind === 'profile'
          ? [
              {
                id: 'pause',
                label: target.paused ? 'Resume profile' : 'Pause profile',
                icon: (
                  <Icon name={target.paused ? 'power' : 'pause'} size="md" color={colors.ink2} />
                ),
                onPress: () => togglePause(target),
              },
            ]
          : []),
        ...(onOpenSettings
          ? [
              {
                id: 'settings',
                label: 'Open settings',
                icon: <Icon name="gear" size="md" color={colors.ink2} />,
                onPress: () => onOpenSettings(target),
              },
            ]
          : []),
        ...(canAdmin && pinnable
          ? [
              { id: 'sep-danger', divider: true },
              {
                id: 'delete',
                label: target.kind === 'workgroup' ? 'Delete workgroup…' : 'Delete profile…',
                danger: true,
                icon: <Icon name="trash" size="md" color={colors.danger} />,
                onPress: () => router.push(settingsPath(target, 'delete')),
              },
            ]
          : []),
      ]
    : [];

  const empty = open && actions.length === 0;
  useEffect(() => {
    if (empty) onClose?.();
  }, [empty, onClose]);

  const shown = open && actions.length > 0;
  const held = useExitSnapshot(shown, target);
  const lift = held?.lift ?? null;
  if (lift) {
    return (
      <LiftedMenu
        open={shown}
        onClose={onClose}
        anchor={lift}
        label={`${title}, ${subtitle}`}
        actions={actions}
        renderLifted={() => (
          <InboxRow
            item={held}
            tile={lift.tile}
            full={lift.full}
            showState={lift.showState}
            offline={lift.offline}
            selected={lift.selected}
          />
        )}
      />
    );
  }
  return <ActionSheet open={shown} onClose={onClose} title={title} subtitle={subtitle} actions={actions} />;
}
