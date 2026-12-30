import { ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { Modal } from '../../lib/lockedModal';
import { Pressable } from '../../components/Pressable';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Meter } from '../../components/Meter';
import { POPOVER_EDGE, POPOVER_GAP } from '../../components/sheetStyles';
import { code } from '../../theme/code';
import { useTheme } from '../../theme/ThemeContext';
import { mobile, radii, space } from '../../theme/tokens';
import { ToastHost } from '../../components/ToastHost';

export const DETAILS_W = 360;

export function detailsPosition(anchor, window, insets) {
  const start = insets.left + POPOVER_EDGE;
  const end = window.width - insets.right - POPOVER_EDGE;
  const width = Math.min(DETAILS_W, end - start);
  const centre = anchor ? anchor.x + anchor.width / 2 : window.width / 2;
  const left = Math.min(Math.max(centre - width / 2, start), end - width);
  const bottom = window.height - insets.bottom - POPOVER_EDGE;
  const below = anchor ? anchor.y + anchor.height + POPOVER_GAP : 0;
  const top = Math.max(insets.top + POPOVER_EDGE, Math.min(below, bottom - 2 * mobile.tap));
  return { top, left, width, maxHeight: bottom - top };
}

function Row({ label, stacked, children }) {
  const { colors, fonts, fontSizes } = useTheme();
  const layout = stacked
    ? { paddingVertical: space.s2, gap: space.s2 }
    : {
        minHeight: mobile.tap, flexDirection: 'row', flexWrap: 'wrap', alignContent: 'center',
        alignItems: 'center', justifyContent: 'space-between', columnGap: space.s5, rowGap: space.s1,
      };
  return (
    <View style={layout}>
      <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.md, color: colors.ink2 }}>{label}</Text>
      {children}
    </View>
  );
}

export function ProfileDetails({ open, details, ...rest }) {
  return open && details ? <DetailsPopover details={details} {...rest} /> : null;
}

function DetailsPopover({ anchor, onClose, name, accent, details }) {
  const { colors, fonts, fontSizes, shadow } = useTheme();
  const insets = useSafeAreaInsets();
  const place = detailsPosition(anchor, useWindowDimensions(), insets);
  const mono = { ...code(fonts, fontSizes.xs), color: colors.ink2 };
  return (
    <Modal visible transparent statusBarTranslucent animationType="none" onRequestClose={onClose} supportedOrientations={['portrait', 'landscape-left', 'landscape-right']}>
      <Pressable testID="details-backdrop" accessible={false} onPress={onClose} style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 }} />
      <View
        accessibilityViewIsModal
        onAccessibilityEscape={onClose}
        accessibilityLabel={`${name} details`}
        style={{
          position: 'absolute',
          ...place,
          borderRadius: radii.surface,
          backgroundColor: colors.bgElev,
          ...shadow?.popover,
        }}
      >
        <ScrollView
          style={{ borderRadius: radii.surface }}
          contentContainerStyle={{ paddingHorizontal: space.s7, paddingTop: space.s4, paddingBottom: space.s6 }}
        >
          {details.model ? (
            <Row label="Model" stacked>
              <Text style={mono}>{details.model}</Text>
            </Row>
          ) : null}
          {details.provider ? (
            <Row label="Provider">
              <Text testID="details-provider" style={{ ...mono, flexShrink: 1 }}>{details.provider}</Text>
            </Row>
          ) : null}
          {details.context ? (
            <Row label="Context" stacked>
              <Meter label="Context window" stretch color={accent} {...details.context} />
            </Row>
          ) : null}
          {details.hub ? (
            <Row label="Hub">
              <View style={{ flexShrink: 1, flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>
                {details.hubMark ?? null}
                <Text numberOfLines={1} style={{ ...mono, flexShrink: 1 }}>{`@${details.hub}`}</Text>
              </View>
            </Row>
          ) : null}
          {Number.isFinite(details.members) ? (
            <Row label="Members">
              <Text style={mono}>{String(details.members)}</Text>
            </Row>
          ) : null}
          {details.status ? (
            <Row label="Status">
              <Text numberOfLines={1} style={{ ...mono, flexShrink: 1 }}>{details.status}</Text>
            </Row>
          ) : null}
          {details.budget ? (
            <Row label="Budget" stacked>
              <Meter label="Workgroup budget" stretch color={accent} {...details.budget} />
            </Row>
          ) : null}
          {details.cost ? (
            <Row label="Cost today" stacked>
              <Meter label="Daily budget" stretch color={accent} {...details.cost} />
            </Row>
          ) : null}
        </ScrollView>
      </View>
      <ToastHost />
    </Modal>
  );
}
