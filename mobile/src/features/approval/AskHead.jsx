import { Text, View } from 'react-native';

import { Fold } from '../../components/Fold';
import { profileLabel } from '../../lib/profileName';
import { space } from '../../theme/tokens';
import { useTheme } from '../../theme/ThemeContext';
import { askTail, clockAt } from '../../../../common/approval.mjs';

export function AskHead({ request, asker, state = 'needs', question = false, timing = null }) {
  const { colors, fonts, fontSizes } = useTheme();
  const right = request.parked ? (request.askedAt ? `since ${clockAt(request.askedAt)}` : null) : timing;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3 }}>
      {request.profile ? (
        <>
          <Fold shape={asker?.shape} color={asker?.accent ?? undefined} state={state} seed={request.profile} />
          <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: fonts.sans.semibold, fontSize: fontSizes.md, color: colors.ink }}>
            {profileLabel(request.profile)}
          </Text>
        </>
      ) : null}
      <Text numberOfLines={1} style={{ flex: 1, minWidth: 0, fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
        {askTail(request, question)}
      </Text>
      {right ? (
        <Text style={{ flexShrink: 0, fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>{right}</Text>
      ) : null}
    </View>
  );
}
