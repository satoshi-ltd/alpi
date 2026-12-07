import { useCallback, useEffect, useRef, useState } from 'react';
import { Keyboard, ScrollView, Text, TextInput, View } from 'react-native';
import { Modal } from '../lib/lockedModal';
import { Pressable } from './Pressable';
import Animated, {
  useAnimatedStyle,
  useSharedValue,
  withSpring,
} from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { radii, space, lineHeights, tracking, typography, veil } from '../theme/tokens';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';

import { selection, warning } from '../lib/haptics';
import { liftShadow, liftWithFade } from '../lib/lift';
import { useReduceMotion } from '../lib/reduceMotion';
import { useTheme } from '../theme/ThemeContext';
import { Button } from './Button';
import { useExitSnapshot } from './useExitSnapshot';
import { recess, useWell } from './well';
import { code } from '../theme/code';
import { ToastHost } from './ToastHost';
const CLOSED_SCALE = 0.94;
export function Code({ children }) {
  const { colors, fonts, fontSizes } = useTheme();
  return (
    <Text
      style={{
        ...code(fonts, fontSizes.sm, 'medium'),
        color: colors.ink,
        backgroundColor: recess(colors),
        borderRadius: radii.xs,
        paddingHorizontal: space.s2,
      }}
    >
      {children}
    </Text>
  );
}

export function Bold({ children }) {
  const { colors, fonts } = useTheme();
  return (
    <Text style={{ fontFamily: fonts.sans.semibold, color: colors.ink }}>{children}</Text>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  title,
  body,
  expected,
  confirmLabel = 'Delete',
  onConfirm,
  tone = 'danger',
  typed = true,
  cancelLabel = 'Cancel',
  alternateLabel = null,
  onAlternate,
}) {
  const { colors, fonts, fontSizes, shadow } = useTheme();
  const [well, focus] = useWell(colors, false, false, true);
  const [value, setValue] = useState('');
  const [kbHeight, setKbHeight] = useState(0);
  const danger = tone === 'danger';
  const typedField = typed && expected != null;
  const ready = typedField ? value.trim() === String(expected ?? '').trim() : true;
  const confirm = () => {
    if (!ready) return;
    setValue('');
    if (danger) warning();
    else selection();
    onConfirm?.();
  };

  useEffect(() => {
    const showSub = Keyboard.addListener('keyboardDidShow', (e) => setKbHeight(e.endCoordinates.height));
    const hideSub = Keyboard.addListener('keyboardDidHide', () => setKbHeight(0));
    return () => { showSub.remove(); hideSub.remove(); };
  }, []);
  const view = useExitSnapshot(open, { title, body, expected, confirmLabel, cancelLabel, alternateLabel });
  const [mounted, setMounted] = useState(open);
  const openRef = useRef(open);
  openRef.current = open;
  const settleClosed = useCallback(() => {
    if (!openRef.current) setMounted(false);
  }, []);
  const opacity = useSharedValue(0);
  const scale = useSharedValue(CLOSED_SCALE);
  const reduceMotion = useReduceMotion();

  useEffect(() => {
    if (!open) setValue('');
    if (open) {
      setMounted(true);
      opacity.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      scale.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      return;
    }
    if (reduceMotion) {
      opacity.value = 0;
      scale.value = CLOSED_SCALE;
      setMounted(false);
      return;
    }
    opacity.value = withSpring(0, EXIT_SPRING, (finished) => {
      if (finished) scheduleOnRN(settleClosed);
    });
    scale.value = withSpring(CLOSED_SCALE, EXIT_SPRING);
  }, [open, opacity, scale, settleClosed, reduceMotion]);

  const backdropStyle = useAnimatedStyle(() => ({ opacity: opacity.value }));
  const lifted = shadow.dialog;
  const dialogStyle = useAnimatedStyle(() => ({
    opacity: opacity.value,
    transform: [{ scale: scale.value }],
    ...liftShadow(lifted, liftWithFade(opacity.value, open)),
  }), [lifted, open]);

  return (
    <Modal
      visible={mounted}
      transparent
      animationType="none"
      statusBarTranslucent
      supportedOrientations={['portrait', 'landscape-left', 'landscape-right']}
      onRequestClose={onClose}
    >
      <Animated.View style={[{ flex: 1, backgroundColor: veil(colors), paddingBottom: kbHeight }, backdropStyle]}>
        <Pressable
          onPress={onClose}
          accessible={false}
          style={{
            flex: 1,
            alignItems: 'center',
            justifyContent: 'center',
            padding: space.s9,
          }}
        >
          <Animated.View
            pointerEvents={open ? 'auto' : 'none'}
            style={[
              {
                width: '100%',
                maxWidth: 420,
                maxHeight: '100%',
                backgroundColor: colors.bgElev,
                borderRadius: radii.sheet,
                ...shadow.dialog,
              },
              dialogStyle,
            ]}
          >
            <ScrollView keyboardShouldPersistTaps="handled" bounces={false}>
              <Pressable
                onPress={() => {}}
                accessible={false}
                style={{
                  padding: space.s9,
                  gap: space.s7,
                }}
              >
            <Text
              style={{
                fontFamily: fonts.sans.semibold,
                fontSize: fontSizes[typography.dialogTitle.size],
                color: danger ? colors.dangerText : colors.ink,
                letterSpacing: fontSizes[typography.dialogTitle.size] * tracking.snug,
              }}
            >
              {view.title}
            </Text>
            <Text
              style={{
                fontFamily: fonts.sans.regular,
                fontSize: fontSizes.md,
                color: colors.ink2,
                lineHeight: fontSizes[typography.body.size] * lineHeights[typography.body.leading],
              }}
            >
              {view.body}
            </Text>
            {typedField ? <View style={{ gap: space.s3 }}>
              <Text
                style={{
                  fontFamily: fonts.sans.regular,
                  fontSize: fontSizes.sm,
                  color: colors.ink3,
                }}
              >
                Type <Code>{view.expected}</Code> to confirm
              </Text>
              <TextInput
                value={value}
                onChangeText={setValue}
                placeholder={String(view.expected ?? '')}
                placeholderTextColor={colors.ink3}
                autoFocus
                accessibilityLabel={`Type ${view.expected} to confirm`}
                returnKeyType="done"
                onSubmitEditing={confirm}
                autoCapitalize="none"
                autoCorrect={false}
                spellCheck={false}
                {...focus}
                style={{
                  ...well,
                  paddingHorizontal: space.s5,
                  minHeight: 44,
                  fontFamily: fonts.sans.regular,
                  fontSize: fontSizes.md,
                  color: colors.ink,
                }}
              />
            </View> : null}
            <View style={{ gap: space.s3, marginTop: space.s1 }}>
              <Button
                title={view.confirmLabel}
                variant={danger ? 'danger' : 'primary'}
                onPress={confirm}
                disabled={!ready}
                fullWidth
              />
              {view.alternateLabel ? <Button title={view.alternateLabel} variant="secondary" onPress={onAlternate} fullWidth /> : null}
              <Button title={cancelLabel} variant="ghost" onPress={onClose} fullWidth />
            </View>
              </Pressable>
            </ScrollView>
          </Animated.View>
        </Pressable>
      </Animated.View>
      <ToastHost />
    </Modal>
  );
}
