import { useEffect, useRef, useState } from 'react';
import { Pressable } from '../../components/Pressable';
import Animated, { useAnimatedStyle } from 'react-native-reanimated';

import { Icon } from '../../components/Icon';
import { usePresence } from '../../lib/usePresence';
import { mobile, radii, space } from '../../theme/tokens';
import { useTheme } from '../../theme/ThemeContext';

const POST_ANCHOR = { minIndexForVisible: 0 };

// Anchor above the growing turn, including the footer when it is the only turn.
const TURN_ANCHOR = { minIndexForVisible: 1 };

export function useHistoryScroll(onReading, inset = 0) {
  const [anchored, setAnchored] = useState(false);
  const [visible, setVisible] = useState(false);
  const position = useRef({ y: 0, height: 0, anchored: false, visible: false, reading: false, dragging: false, coasting: false });
  const state = position.current;
  function update(y, height, gesture = false) {
    state.y = Math.max(0, y);
    state.height = height;
    const away = state.y > 12 && (!onReading || state.anchored || gesture);
    if (away !== state.anchored) {
      state.anchored = away;
      setAnchored(away);
    }
    const viewport = height - inset;
    const show = away && viewport > 0 && state.y >= viewport * (state.visible ? 0.5 : 1);
    if (show !== state.visible) {
      state.visible = show;
      setVisible(show);
    }
    const reading = state.reading ? state.y > 12 : gesture && state.y >= 64;
    if (reading !== state.reading) {
      state.reading = reading;
      onReading?.(reading);
    }
  }
  useEffect(() => { update(state.y, state.height); }, [inset]);
  function scroll({ nativeEvent }) {
    update(nativeEvent.contentOffset.y, nativeEvent.layoutMeasurement?.height ?? state.height, state.dragging);
  }
  return {
    visible,
    events: {
      maintainVisibleContentPosition: anchored ? (onReading ? TURN_ANCHOR : POST_ANCHOR) : undefined,
      onLayout: ({ nativeEvent }) => update(state.y, nativeEvent.layout.height),
      onScrollBeginDrag: () => { state.dragging = true; },
      onMomentumScrollBegin: () => { state.dragging = state.coasting; },
      onMomentumScrollEnd: (event) => {
        scroll(event);
        state.dragging = false;
        state.coasting = false;
      },
      onScroll: scroll,
      onScrollEndDrag: ({ nativeEvent }) => {
        scroll({ nativeEvent });
        state.coasting = state.y > 0;
        state.dragging = false;
      },
      scrollEventThrottle: 64,
    },
  };
}

const JUMP_RISE = space.s3;

export function JumpToLatest({ visible, onPress }) {
  const { colors, shadow } = useTheme();
  const { mounted, progress } = usePresence(visible);
  const fade = useAnimatedStyle(() => ({
    opacity: progress.value,
    transform: [{ translateY: JUMP_RISE * (1 - progress.value) }],
  }));
  if (!mounted) return null;
  return (
    <Animated.View
      testID="jump-to-latest"
      pointerEvents={visible ? 'box-none' : 'none'}
      style={[{ position: 'absolute', left: '50%', marginLeft: -mobile.tap / 2, bottom: space.s7 }, fade]}
    >
      <Pressable
        onPress={onPress}
        accessibilityRole="button"
        accessibilityLabel="Jump to latest"
        style={({ pressed }) => ({
          justifyContent: 'center',
          alignItems: 'center',
          width: mobile.tap,
          height: mobile.tap,
          borderRadius: radii.pill,
          backgroundColor: pressed ? colors.selected : colors.bgElev,
          ...shadow.popover,
        })}
      >
        <Icon name="chev-down" size="xs" color={colors.ink2} />
      </Pressable>
    </Animated.View>
  );
}
