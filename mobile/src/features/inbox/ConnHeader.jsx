import { Text, View } from 'react-native';
import { Swap } from '../../components/Swap';
import { Pressable } from '../../components/Pressable';
import { lineHeights, mobile, radii, space } from '../../theme/tokens';

import { dotShape } from '../../components/dotShape';
import { Icon } from '../../components/Icon';
import { CHROME_BTN, CONN_EDGE_NUDGE, tapSlop } from '../../lib/panes';
import { RATE_LIMITED_STATUS } from '../../lib/rateLimit';
import { usePane } from '../../nav/PaneContext';
import { useTheme } from '../../theme/ThemeContext';

export const CONN_BAR_H = 52;

export function statusWord(status) {
  if (status === 'online' || status === 'connected') return 'online';
  if (status === 'offline') return 'offline · retrying…';
  if (status === 'auth-failed') return 'sign-in failed';
  if (status === 'disabled') return 'disabled';
  if (status === 'ended') return 'ended';
  return 'connecting…';
}

export function ConnHeader({
  name = 'Local',
  host = 'host.sock',
  status = 'online',
  searchOpen = false,
  onToggleSearch,
  onConnPress,
  onCollapse,
}) {
  const { colors, fonts, fontSizes } = useTheme();
  const { twoPane } = usePane();
  const word = statusWord(status);
  const online = word === 'online';
  const [statusColor, statusInk] =
    status === 'online' || status === 'connected'
      ? [colors.success, colors.successText ?? colors.ink2]
      : status === 'offline' || status === 'auth-failed'
        ? [colors.danger, colors.dangerText ?? colors.ink2]
        : status === RATE_LIMITED_STATUS
          ? [colors.warning, colors.warningText ?? colors.ink2]
          : [colors.ink3, colors.ink3];
  const titleSize = twoPane ? fontSizes.lg : fontSizes.xl;

  const chrome = (icon, label, onPress, on = false) => (
    <Pressable
      onPress={onPress}
      hitSlop={tapSlop(CHROME_BTN)}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => ({
        width: CHROME_BTN,
        height: CHROME_BTN,
        borderRadius: radii.pill,
        alignItems: 'center',
        justifyContent: 'center',
        backgroundColor: pressed ? colors.pressed : on ? colors.selected : 'transparent',
      })}
    >
      <Icon name={icon} size="md" color={colors.ink2} />
    </Pressable>
  );

  const trailing = onCollapse
    ? chrome('panel-left', 'Hide sidebar', onCollapse)
    : onToggleSearch
      ? chrome(searchOpen ? 'x' : 'search', searchOpen ? 'Close filter' : 'Filter profiles and workgroups', onToggleSearch, searchOpen)
      : null;

  return (
    <View
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        minHeight: CONN_BAR_H,
        paddingTop: space.s2,
        paddingLeft: space.s1,
        paddingRight: space.s5,
        backgroundColor: twoPane ? colors.bgSide : colors.bg,
      }}
    >
      <Pressable
        onPress={onConnPress}
        accessibilityRole="button"
        accessibilityLabel={`Connection ${name}, ${host}, ${word}`}
        style={({ pressed }) => ({
          flexShrink: 1,
          flexDirection: 'row',
          alignItems: 'center',
          gap: space.s2,
          minHeight: mobile.tap,
          paddingHorizontal: space.s4,
          borderRadius: radii.pill,
          backgroundColor: pressed ? colors.pressed : 'transparent',
        })}
      >
        <Text
          numberOfLines={1}
          style={{ flexShrink: 1, fontFamily: fonts.sans.semibold, fontSize: titleSize, lineHeight: Math.round(titleSize * lineHeights.cozy), color: colors.ink }}
        >
          {name}
        </Text>
        <Swap k={word}>
          <View testID="conn-status-dot" style={{ ...dotShape('md'), backgroundColor: statusColor }} />
        </Swap>
        {online ? null : (
          <Swap k={word}>
            <Text
              numberOfLines={1}
              style={{ flexShrink: 1, fontFamily: fonts.sans.medium ?? fonts.sans.semibold, fontSize: fontSizes.sm, color: statusInk }}
            >
              {word}
            </Text>
          </Swap>
        )}
        <Icon name="chevron-down" size="xs" color={colors.ink3} />
      </Pressable>
      <View style={{ flex: 1 }} />
      {trailing ? <View style={{ paddingRight: CONN_EDGE_NUDGE }}>{trailing}</View> : null}
    </View>
  );
}
