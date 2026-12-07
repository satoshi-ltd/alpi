import { useCallback, useEffect, useRef, useState } from 'react';
import { Dimensions, ScrollView, Text, useWindowDimensions, View } from 'react-native';
import { Modal } from '../lib/lockedModal';
import { Gesture, GestureDetector, GestureHandlerRootView } from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withDelay, withSpring } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { scheduleOnRN } from 'react-native-worklets';

import { selection } from '../lib/haptics';
import { liftShadow, liftWithFade } from '../lib/lift';
import { useReduceMotion } from '../lib/reduceMotion';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';
import { usePane } from '../nav/PaneContext';
import { alpha, nestInset, radii, space } from '../theme/tokens';
import { useTheme } from '../theme/ThemeContext';
import { PICKER_GAP } from './PickerLead';
import { Pressable } from './Pressable';
import { POPOVER_EDGE, POPOVER_GAP, POPOVER_W } from './sheetStyles';
import { useExitSnapshot } from './useExitSnapshot';
import { ToastHost } from './ToastHost';

export const MENU_FROM = 0.9;
export const LIFT_TO = 1.02;
export const ROW_STAGGER_MS = 18;
export const ROW_STAGGER_CAP_MS = 90;
export const DIM_TO = 0.65;
export const SWIPE_CLOSE = 12;

export function liftedMenuPlacement(anchor, width, height, insets = { top: 0, bottom: 0 }) {
  const left = Math.min(
    Math.max(anchor.x + space.s5, POPOVER_EDGE),
    Math.max(POPOVER_EDGE, width - POPOVER_W - POPOVER_EDGE),
  );
  const roomBelow = height - insets.bottom - POPOVER_EDGE - (anchor.y + anchor.height + POPOVER_GAP);
  const roomAbove = anchor.y - POPOVER_GAP - insets.top - POPOVER_EDGE;
  const list = (room) => Math.max(0, room - 2 * nestInset);
  const above = anchor.y > (height * 2) / 3 || (roomBelow < roomAbove && roomBelow < height / 3);
  return above
    ? { left, bottom: height - anchor.y + POPOVER_GAP, maxHeight: list(roomAbove), above: true }
    : { left, top: anchor.y + anchor.height + POPOVER_GAP, maxHeight: list(roomBelow), above: false };
}

function MenuRow({ action, index, reduceMotion, onChoose }) {
  const { colors, fonts, fontSizes } = useTheme();
  const shown = useSharedValue(reduceMotion ? 1 : 0);
  useEffect(() => {
    if (reduceMotion) return;
    shown.value = withDelay(Math.min(index * ROW_STAGGER_MS, ROW_STAGGER_CAP_MS), withSpring(1, SURFACE_SPRING));
  }, []);
  const rowIn = useAnimatedStyle(() => ({
    opacity: shown.value,
    transform: [{ translateY: (1 - shown.value) * -2 }],
  }));
  return (
    <Animated.View style={rowIn}>
      <Pressable
        accessibilityRole="menuitem"
        accessibilityLabel={action.label}
        accessibilityState={{ disabled: !!action.disabled }}
        disabled={!!action.disabled}
        onPress={() => onChoose(action)}
        android_ripple={{ color: colors.pressed }}
        style={({ pressed }) => ({
          flexDirection: 'row',
          alignItems: 'center',
          gap: PICKER_GAP,
          paddingHorizontal: space.s7 - nestInset,
          paddingVertical: space.s6,
          borderRadius: radii.control,
          backgroundColor: pressed ? colors.selected : 'transparent',
          opacity: action.disabled ? alpha.disabled : 1,
        })}
      >
        {action.icon ? <View style={{ width: 24 }}>{action.icon}</View> : null}
        <Text style={{ flex: 1, fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: action.danger ? colors.dangerText : colors.ink }}>
          {action.label}
        </Text>
      </Pressable>
    </Animated.View>
  );
}

export function LiftedMenu({ open, onClose, anchor, label, actions = [], renderLifted }) {
  const { colors, shadow } = useTheme();
  const { twoPane } = usePane();
  const insets = useSafeAreaInsets();
  const { width, height } = useWindowDimensions();
  const reduceMotion = useReduceMotion();
  const view = useExitSnapshot(open, { anchor, label, actions, renderLifted });
  const [mounted, setMounted] = useState(open);
  const openRef = useRef(open);
  openRef.current = open;
  const settleClosed = useCallback(() => {
    if (!openRef.current) setMounted(false);
  }, []);
  const progress = useSharedValue(0);

  useEffect(() => {
    if (open) {
      setMounted(true);
      selection();
      progress.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      return;
    }
    if (reduceMotion) {
      progress.value = 0;
      setMounted(false);
      return;
    }
    progress.value = withSpring(0, EXIT_SPRING, (finished) => {
      if (finished) scheduleOnRN(settleClosed);
    });
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const subscription = Dimensions.addEventListener('change', () => onClose?.());
    return () => subscription.remove();
  }, [open, onClose]);

  const swipe = Gesture.Pan()
    .minDistance(SWIPE_CLOSE)
    .onStart(() => {
      if (onClose) scheduleOnRN(onClose);
    });

  const dimStyle = useAnimatedStyle(() => ({ opacity: progress.value * DIM_TO }));
  const float = shadow.popover;
  const liftStyle = useAnimatedStyle(() => ({
    transform: [{ scale: reduceMotion ? 1 : 1 + (LIFT_TO - 1) * progress.value }],
    ...liftShadow(float, reduceMotion ? 1 : progress.value),
  }), [float, reduceMotion]);
  const menuStyle = useAnimatedStyle(() => ({
    opacity: progress.value,
    transform: [{ scale: reduceMotion ? 1 : MENU_FROM + (1 - MENU_FROM) * progress.value }],
    ...liftShadow(float, reduceMotion ? 1 : liftWithFade(progress.value, open)),
  }), [float, reduceMotion, open]);

  const box = view.anchor;
  if (!box) return null;
  const place = liftedMenuPlacement(box, width, height, insets);
  const { above, maxHeight, ...edges } = place;

  const choose = (action) => {
    if (action.disabled) return;
    onClose?.();
    action.onPress?.();
  };

  let row = 0;
  return (
    <Modal
      visible={mounted}
      transparent
      animationType="none"
      statusBarTranslucent
      supportedOrientations={['portrait', 'landscape-left', 'landscape-right']}
      onRequestClose={onClose}
    >
      <GestureHandlerRootView style={{ flex: 1 }}>
        <View style={{ flex: 1 }} pointerEvents={open ? 'auto' : 'none'} onAccessibilityEscape={onClose}>
          <Animated.View
            testID="lifted-dim"
            pointerEvents="none"
            style={[{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: twoPane ? colors.bgSide : colors.bg }, dimStyle]}
          />
          <GestureDetector gesture={swipe}>
            <Pressable
              testID="lifted-veil"
              style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 }}
              onPress={onClose}
              accessible={false}
            />
          </GestureDetector>
          {view.renderLifted ? (
            <Animated.View
              testID="lifted-row"
              pointerEvents="none"
              accessibilityElementsHidden
              importantForAccessibility="no-hide-descendants"
              style={[
                {
                  position: 'absolute',
                  left: box.x,
                  top: box.y,
                  width: box.width,
                  height: box.height,
                  borderRadius: radii.control,
                  backgroundColor: colors.bgElev,
                  ...shadow.popover,
                },
                liftStyle,
              ]}
            >
              {view.renderLifted()}
            </Animated.View>
          ) : null}
          <Animated.View
            testID="lifted-menu"
            accessibilityRole="menu"
            accessibilityLabel={view.label}
            accessibilityViewIsModal
            style={[
              {
                position: 'absolute',
                ...edges,
                width: POPOVER_W,
                padding: nestInset,
                borderRadius: radii.surface,
                backgroundColor: colors.bgElev,
                transformOrigin: above ? 'bottom left' : 'top left',
                ...shadow.popover,
              },
              menuStyle,
            ]}
          >
            <ScrollView style={{ maxHeight }} bounces={false}>
              {view.actions.map((action, i) => {
                if (action.divider) return <View key={action.id ?? `gap-${i}`} testID="action-group-gap" style={{ height: space.s3 }} />;
                const index = row++;
                return <MenuRow key={action.id ?? i} action={action} index={index} reduceMotion={reduceMotion} onChoose={choose} />;
              })}
            </ScrollView>
          </Animated.View>
        </View>
      </GestureHandlerRootView>
      <ToastHost />
    </Modal>
  );
}
