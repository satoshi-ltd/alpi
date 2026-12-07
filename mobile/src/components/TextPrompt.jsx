import { useCallback, useEffect, useRef, useState } from 'react';
import { Keyboard, Text, TextInput, View } from 'react-native';
import { Modal } from '../lib/lockedModal';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { Pressable } from './Pressable';
import { radii, space, tracking, typography, veil } from '../theme/tokens';
import { liftShadow, liftWithFade } from '../lib/lift';
import { useReduceMotion } from '../lib/reduceMotion';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';

import { useTheme } from '../theme/ThemeContext';
import { Button } from './Button';
import { useWell } from './well';
import { ToastHost } from './ToastHost';

const CLOSED_SCALE = 0.94;

export function TextPrompt({
  open,
  onClose,
  title,
  label,
  initialValue = '',
  placeholder = '',
  maxLength = 64,
  confirmLabel = 'Save',
  onSubmit,
  allowEmpty = false,
  keyboardType = 'default',
}) {
  const { colors, fonts, fontSizes, shadow } = useTheme();
  const [well, focus] = useWell(colors, false, false, true);
  const [value, setValue] = useState(initialValue);
  const [kbHeight, setKbHeight] = useState(0);
  useEffect(() => {
    if (open) setValue(initialValue);
  }, [open, initialValue]);
  useEffect(() => {
    const showSub = Keyboard.addListener('keyboardDidShow', (e) => setKbHeight(e.endCoordinates.height));
    const hideSub = Keyboard.addListener('keyboardDidHide', () => setKbHeight(0));
    return () => { showSub.remove(); hideSub.remove(); };
  }, []);
  const [mounted, setMounted] = useState(open);
  const openRef = useRef(open);
  openRef.current = open;
  const settleClosed = useCallback(() => {
    if (!openRef.current) setMounted(false);
  }, []);
  const opacity = useSharedValue(0);
  const scale = useSharedValue(CLOSED_SCALE);
  const reduceMotion = useReduceMotion();
  const wasOpen = useRef(false);
  const input = useRef(null);
  const shown = useRef(mounted);
  shown.current = mounted;
  useEffect(() => {
    if (open) {
      if (shown.current && !wasOpen.current) input.current?.focus();
      wasOpen.current = true;
      setMounted(true);
      opacity.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      scale.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      return;
    }
    if (wasOpen.current) Keyboard.dismiss();
    wasOpen.current = false;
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
  const lifted = shadow.dialog;
  const backdropStyle = useAnimatedStyle(() => ({ opacity: opacity.value }));
  const dialogStyle = useAnimatedStyle(() => ({
    opacity: opacity.value,
    transform: [{ scale: scale.value }],
    ...liftShadow(lifted, liftWithFade(opacity.value, open)),
  }), [lifted, open]);
  const clean = value.trim();
  const ready = (allowEmpty || clean.length > 0) && clean !== String(initialValue ?? '').trim();

  return (
    <Modal
      visible={mounted}
      transparent
      animationType="none"
      statusBarTranslucent
      supportedOrientations={['portrait', 'landscape-left', 'landscape-right']}
      onRequestClose={onClose}
    >
      <Animated.View pointerEvents={open ? 'auto' : 'none'} style={[{ flex: 1, backgroundColor: veil(colors) }, backdropStyle]}>
        <Pressable
          onPress={onClose}
          accessible={false}
          style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: space.s9, paddingBottom: space.s9 + kbHeight }}
        >
          <Animated.View
            testID="prompt-card"
            style={[
              {
                width: '100%',
                maxWidth: 420,
                backgroundColor: colors.bgElev,
                ...shadow.dialog,
                borderRadius: radii.sheet,
              },
              dialogStyle,
            ]}
          >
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
                  color: colors.ink,
                  letterSpacing: fontSizes[typography.dialogTitle.size] * tracking.snug,
                }}
              >
                {title}
              </Text>
              <View style={{ gap: space.s3 }}>
                {label ? (
                  <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>
                    {label}
                  </Text>
                ) : null}
                <TextInput
                  value={value}
                  onChangeText={setValue}
                  placeholder={placeholder}
                  placeholderTextColor={colors.ink3}
                  maxLength={maxLength}
                  keyboardType={keyboardType}
                  autoFocus
                  autoCapitalize="none"
                  autoCorrect={false}
                  spellCheck={false}
                  {...focus}
                  returnKeyType="done"
                  ref={input}
              editable={open}
              onSubmitEditing={() => { if (open && ready) onSubmit?.(clean); }}
                  style={{
                    ...well,
                    paddingHorizontal: space.s5,
                    height: 44,
                    fontFamily: fonts.sans.regular,
                    fontSize: fontSizes.md,
                    color: colors.ink,
                  }}
                />
              </View>
              <View style={{ gap: space.s3, marginTop: space.s1 }}>
                <Button title={confirmLabel} onPress={() => { if (open) onSubmit?.(clean); }} disabled={!ready} fullWidth />
                <Button title="Cancel" variant="ghost" onPress={onClose} fullWidth />
              </View>
            </Pressable>
          </Animated.View>
        </Pressable>
      </Animated.View>
      <ToastHost />
    </Modal>
  );
}
