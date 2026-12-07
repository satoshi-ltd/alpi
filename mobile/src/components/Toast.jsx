import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AccessibilityInfo, Animated as Beat, BackHandler, Keyboard, Platform, Text, View } from 'react-native';
import { Gesture, GestureDetector, GestureHandlerRootView } from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { SafeAreaView } from 'react-native-safe-area-context';
import { FullWindowOverlay } from 'react-native-screens';
import { scheduleOnRN } from 'react-native-worklets';

import { WORKGROUP_SHAPE } from '../../../common/shapes.mjs';
import { TOAST, TOAST_MS, addToast, leadState, pileHeight, pileLayout, pileOrder, toastLabel, toastSpec } from '../../../common/toastSpec.mjs';
import { liftShadow, liftWithFade } from '../lib/lift';
import { getLockState, useAppHidden } from '../lib/lockState';
import { pulseSteps } from '../lib/pulse';
import { useReduceMotion } from '../lib/reduceMotion';
import { EXIT_SPRING, SPRING_MS, SURFACE_SPRING, UNMOUNT_BUFFER } from '../lib/springs';
import { mobile, radii, space, typeLeading } from '../theme/tokens';
import { useTheme } from '../theme/ThemeContext';
import { dotShape } from './dotShape';
import { Fold } from './Fold';
import { Icon } from './Icon';
import { Pressable } from './Pressable';
import { ToastSubjectsContext } from './ToastSubjects';
import { PileContext, useHosts } from './ToastHost';

export { useToastSubjects } from './ToastSubjects';
export { ToastHost, _resetToastHostsForTests } from './ToastHost';

export const TOAST_CLEARANCE = 72;
export const TOAST_RISE = 24;
export const SWIPE_DISMISS = 80;
export const SWIPE_VELOCITY = 800;
export const FAN_IDLE_MS = TOAST_MS.action;
export const REMOVE_AFTER_MS = SPRING_MS.exit + UNMOUNT_BUFFER;
const DISMISS_ACTION = 'dismiss';

const ToastContext = createContext(null);
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const itemsRef = useRef(items);
  const seq = useRef(0);
  const resolvers = useRef([]);
  const resolver = useMemo(() => ({
    add(fn) {
      resolvers.current = [...resolvers.current, fn];
      return () => { resolvers.current = resolvers.current.filter((f) => f !== fn); };
    },
    resolve(subject) {
      for (let i = resolvers.current.length - 1; i >= 0; i -= 1) {
        const found = resolvers.current[i]?.(subject);
        if (found) return found;
      }
      return null;
    },
  }), []);
  const removals = useRef(new Map());
  const entered = useRef(new Map());

  const commit = useCallback((next) => {
    itemsRef.current = next;
    setItems(next);
  }, []);

  const remove = useCallback((key) => {
    clearTimeout(removals.current.get(key));
    removals.current.delete(key);
    if (!itemsRef.current.some((x) => x.key === key && x.leaving)) return;
    entered.current.delete(key);
    commit(itemsRef.current.filter((x) => x.key !== key));
  }, [commit]);

  const leave = useCallback((key) => {
    if (!itemsRef.current.some((x) => x.key === key)) return;
    commit(itemsRef.current.map((x) => (x.key === key ? { ...x, leaving: true } : x)));
    clearTimeout(removals.current.get(key));
    removals.current.set(key, setTimeout(() => remove(key), REMOVE_AFTER_MS));
  }, [commit, remove]);

  const show = useCallback((input) => {
    const spec = toastSpec(input);
    if (!spec.title || getLockState().locked) return null;
    seq.current += 1;
    const { items: next, key, announce } = addToast(itemsRef.current, spec, { now: Date.now(), seq: seq.current });
    clearTimeout(removals.current.get(key));
    removals.current.delete(key);
    commit(next);
    for (const k of entered.current.keys()) if (!next.some((x) => x.key === k)) entered.current.delete(k);
    if (announce) AccessibilityInfo.announceForAccessibility?.(toastLabel({ ...spec, count: 1 }));
    return key;
  }, [commit]);

  useEffect(() => () => {
    for (const t of removals.current.values()) clearTimeout(t);
  }, []);

  const hidden = useAppHidden();
  const pile = useMemo(
    () => (items.length && !hidden ? <ToastPile items={items} resolver={resolver} entered={entered.current} onLeave={leave} onRemove={remove} /> : null),
    [items, hidden, resolver, leave, remove],
  );

  return (
    <ToastSubjectsContext.Provider value={resolver}>
      <ToastContext.Provider value={show}>
        <PileContext.Provider value={Platform.OS === 'android' ? pile : null}>
          {children}
          {pile ? <ToastLayer>{pile}</ToastLayer> : null}
        </PileContext.Provider>
      </ToastContext.Provider>
    </ToastSubjectsContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext) ?? (() => null);
}

const nominal = (item) => (item.hint ? TOAST.hintH : TOAST.lineH);

function ToastPile({ items, resolver, entered, onLeave, onRemove }) {
  const reduceMotion = useReduceMotion();
  const order = pileOrder(items);
  const [fanned, setFanned] = useState(false);
  const [openKey, setOpenKey] = useState(null);
  const [heights, setHeights] = useState({});
  const [kbHeight, setKbHeight] = useState(() => Keyboard.metrics?.()?.height ?? 0);
  const spread = fanned && order.length > 0;

  useEffect(() => {
    const showSub = Keyboard.addListener('keyboardDidShow', (e) => setKbHeight(e.endCoordinates.height));
    const hideSub = Keyboard.addListener('keyboardDidHide', () => setKbHeight(0));
    return () => { showSub.remove(); hideSub.remove(); };
  }, []);

  useEffect(() => {
    if (!spread) return undefined;
    const t = setTimeout(() => {
      setFanned(false);
      setOpenKey(null);
    }, FAN_IDLE_MS);
    return () => clearTimeout(t);
  }, [spread, openKey, order.length]);

  const measure = useCallback((key, height) => {
    setHeights((prev) => (prev[key] === height ? prev : { ...prev, [key]: height }));
  }, []);

  const tap = useCallback((key) => {
    if (!spread && order.length > 1) {
      setFanned(true);
      return;
    }
    if (openKey === key) {
      setOpenKey(null);
      setFanned(false);
      return;
    }
    setFanned(true);
    setOpenKey(key);
  }, [spread, order.length, openKey]);

  const sizes = order.map((item) => heights[item.key] ?? nominal(item));
  const layout = pileLayout(sizes, spread);
  const front = order.find((item) => !item.leaving);
  const frontKey = front?.key ?? null;

  useEffect(() => {
    if (Platform.OS !== 'android' || !frontKey) return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      onLeave(frontKey);
      return true;
    });
    return () => sub.remove();
  }, [frontKey, onLeave]);

  return (
      <View pointerEvents="box-none" style={FILL}>
        <SafeAreaView
          pointerEvents="box-none"
          edges={['bottom']}
          style={{ position: 'absolute', left: 0, right: 0, bottom: kbHeight, alignItems: 'center', paddingHorizontal: space.s7 }}
        >
          <View
            testID="toast-pile"
            pointerEvents="box-none"
            style={{
              width: '100%',
              maxWidth: TOAST.phoneMax,
              height: pileHeight(sizes, spread),
              marginBottom: kbHeight > 0 ? space.s7 : TOAST_CLEARANCE,
            }}
          >
            {order.map((item, depth) => (
              <ToastCard
                key={item.key}
                item={item}
                depth={depth}
                total={order.length}
                layout={layout[depth]}
                paused={spread}
                open={spread && openKey === item.key}
                reduceMotion={reduceMotion}
                entered={entered}
                resolver={resolver}
                onTap={tap}
                onMeasure={measure}
                onLeave={onLeave}
                onRemove={onRemove}
              />
            ))}
          </View>
        </SafeAreaView>
      </View>
  );
}

const FILL = { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 };

function ToastLayer({ children }) {
  const list = useHosts();
  const [raise, setRaise] = useState(0);
  useEffect(() => {
    if (Platform.OS !== 'ios' || !list.length) return undefined;
    const frame = requestAnimationFrame(() => setRaise((n) => n + 1));
    return () => cancelAnimationFrame(frame);
  }, [list.length]);
  if (Platform.OS === 'ios') {
    return (
      // FullWindowOverlay adds its view to the window once, on mount: remounting after a Modal presents puts it back on top.
      <FullWindowOverlay key={raise}>
        <GestureHandlerRootView testID="toast-layer" pointerEvents="box-none" style={{ flex: 1 }}>{children}</GestureHandlerRootView>
      </FullWindowOverlay>
    );
  }
  if (list.length) return null;
  return <View testID="toast-inline" pointerEvents="box-none" style={FILL}>{children}</View>;
}

function Lead({ item, resolver }) {
  const { colors } = useTheme();
  const reduceMotion = useReduceMotion();
  const pulse = useRef(new Beat.Value(1)).current;
  const pulsing = !item.subject && item.kind !== 'info' && !reduceMotion;
  useEffect(() => {
    if (!pulsing) return undefined;
    const loop = Beat.loop(Beat.sequence(pulseSteps(pulse)));
    loop.start();
    return () => loop.stop();
  }, [pulsing, pulse]);

  if (item.subject) {
    const subject = item.subject;
    const found = !subject.shape || !subject.accent ? resolver.resolve(subject) : null;
    const shape = subject.kind === 'workgroup' ? WORKGROUP_SHAPE : subject.shape ?? found?.shape;
    const accent = subject.accent ?? found?.accent ?? colors.ink3;
    return (
      <View testID="toast-lead-mark" style={{ width: TOAST.lead, height: TOAST.lead, alignItems: 'center', justifyContent: 'center' }}>
        <Fold shape={shape} color={accent} size={TOAST.lead} state={leadState(item.kind)} seed={subject.name} still />
      </View>
    );
  }
  const tint = { success: colors.success, warning: colors.warning, danger: colors.danger }[item.kind] ?? colors.ink3;
  return (
    <View testID="toast-lead-dot" style={{ width: TOAST.lead, height: TOAST.lead, alignItems: 'center', justifyContent: 'center' }}>
      <Beat.View style={{ ...dotShape('md'), backgroundColor: tint, opacity: pulse }} />
    </View>
  );
}

function ToastCard({ item, depth, total, layout, paused, open, reduceMotion, entered, resolver, onTap, onMeasure, onLeave, onRemove }) {
  const { colors, fonts, fontSizes, shadow } = useTheme();
  const shown = entered.get(item.key);
  const enter = useSharedValue(reduceMotion || shown ? 1 : 0);
  const resumeIn = useRef(shown && shown.rev === item.rev ? Math.max(1000, item.duration - (Date.now() - shown.at)) : null);
  const y = useSharedValue(layout.y);
  const s = useSharedValue(layout.scale);
  const dx = useSharedValue(0);
  const latest = useRef(item);
  latest.current = item;
  const held = useRef(false);

  useEffect(() => {
    if (!shown || shown.rev !== item.rev) entered.set(item.key, { at: Date.now(), rev: item.rev });
    if (!reduceMotion && enter.value < 1) enter.value = withSpring(1, SURFACE_SPRING);
  }, []);

  useEffect(() => {
    if (!item.leaving) {
      if (enter.value < 1) enter.value = reduceMotion ? 1 : withSpring(1, SURFACE_SPRING);
      return;
    }
    if (reduceMotion) {
      onRemove(item.key);
      return;
    }
    enter.value = withSpring(0, EXIT_SPRING, (finished) => {
      if (finished) scheduleOnRN(onRemove, item.key);
    });
  }, [item.leaving]);

  useEffect(() => {
    y.value = reduceMotion ? layout.y : withSpring(layout.y, SURFACE_SPRING);
    s.value = reduceMotion ? layout.scale : withSpring(layout.scale, SURFACE_SPRING);
  }, [layout.y, layout.scale, reduceMotion]);

  useEffect(() => {
    if (item.leaving || item.persistent || paused) return undefined;
    const wait = resumeIn.current ?? item.duration;
    resumeIn.current = null;
    entered.set(item.key, { at: Date.now() - (item.duration - wait), rev: item.rev });
    const t = setTimeout(() => onLeave(item.key), wait);
    return () => clearTimeout(t);
  }, [item.leaving, item.persistent, item.duration, item.key, item.rev, paused, onLeave]);

  useEffect(() => {
    if (paused && !held.current) {
      held.current = true;
      latest.current.onPause?.();
    } else if (!paused && held.current) {
      held.current = false;
      latest.current.onResume?.();
    }
  }, [paused]);

  useEffect(() => {
    if (item.rev > 0 && held.current) latest.current.onPause?.();
  }, [item.rev]);

  useEffect(() => () => {
    if (held.current) latest.current.onResume?.();
  }, []);

  const dismiss = useCallback(() => onLeave(item.key), [onLeave, item.key]);
  const entering = !item.leaving;
  const float = shadow.toast;
  const moving = useAnimatedStyle(() => ({
    opacity: enter.value,
    transform: [
      { translateY: y.value + (1 - enter.value) * TOAST_RISE },
      { translateX: dx.value },
      { scale: s.value },
    ],
    ...liftShadow(float, reduceMotion ? 1 : liftWithFade(enter.value, entering)),
  }), [float, reduceMotion, entering]);

  const swipe = Gesture.Pan()
    .activeOffsetX([-12, 12])
    .failOffsetY([-12, 12])
    .onUpdate((e) => {
      dx.value = e.translationX;
    })
    .onEnd((e) => {
      if (Math.abs(e.translationX) > SWIPE_DISMISS || Math.abs(e.velocityX) > SWIPE_VELOCITY) {
        dx.value = withSpring(Math.sign(e.translationX || e.velocityX) * 480, { ...EXIT_SPRING, velocity: e.velocityX });
        scheduleOnRN(dismiss);
      } else {
        dx.value = withSpring(0, { ...SURFACE_SPRING, velocity: e.velocityX });
      }
    });

  const label = toastLabel({ ...item, count: 1 });
  const textButton = (title, onPress) => (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={title}
      style={({ pressed }) => ({
        minHeight: mobile.tap,
        minWidth: mobile.tap,
        paddingHorizontal: space.s4,
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: radii.pill,
        backgroundColor: pressed ? colors.pressed : 'transparent',
      })}
    >
      <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.sm, color: colors.ink }}>{title}</Text>
    </Pressable>
  );

  return (
    <GestureDetector gesture={swipe}>
      <Animated.View
        testID="toast-card"
        pointerEvents={item.leaving ? 'none' : 'box-none'}
        accessibilityRole={item.kind === 'danger' ? 'alert' : undefined}
        style={[
          {
            position: 'absolute',
            left: 0,
            right: 0,
            bottom: 0,
            zIndex: total - depth,
            transformOrigin: 'top',
            backgroundColor: colors.bgElev,
            borderRadius: radii.surface,
            ...shadow.toast,
          },
          moving,
        ]}
      >
        <View pointerEvents={layout.clip ? 'none' : 'auto'} style={layout.clip ? { height: layout.clip, overflow: 'hidden' } : null}>
          <View
            testID="toast-row"
            onLayout={(e) => onMeasure(item.key, Math.round(e.nativeEvent.layout.height))}
            style={{
              minHeight: item.hint ? TOAST.hintH : TOAST.lineH,
              flexDirection: 'row',
              alignItems: 'center',
              gap: space.s3,
              paddingLeft: space.s5,
              paddingRight: space.s2,
              paddingVertical: space.s2,
            }}
          >
            <Pressable
              sink={false}
              onPress={() => onTap(item.key)}
              accessibilityLabel={label}
              accessibilityHint="Shows the whole toast"
              accessibilityActions={[{ name: 'activate' }, { name: DISMISS_ACTION, label: 'Dismiss' }]}
              onAccessibilityAction={(e) => {
                if (e.nativeEvent.actionName === DISMISS_ACTION) dismiss();
                else onTap(item.key);
              }}
              style={{ flex: 1, minHeight: mobile.tap, flexDirection: 'row', alignItems: 'center', gap: space.s3 }}
            >
              <Lead item={item} resolver={resolver} />
              <View style={{ flex: 1, minWidth: 0 }}>
                <Text
                  numberOfLines={open ? undefined : 1}
                  style={{ fontFamily: item.hint ? fonts.sans.semibold : fonts.sans.regular, fontSize: fontSizes.md, lineHeight: Math.round(fontSizes.md * typeLeading.ui), color: colors.ink }}
                >
                  {item.title}
                  {item.count > 1 ? <Text style={{ fontFamily: fonts.sans.regular, color: colors.ink3 }}>{` ×${item.count}`}</Text> : null}
                </Text>
                {item.hint ? (
                  <Text numberOfLines={open ? undefined : 1} style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, lineHeight: Math.round(fontSizes.sm * typeLeading.small), color: colors.ink3 }}>
                    {item.hint}
                  </Text>
                ) : null}
              </View>
            </Pressable>
            {item.action ? textButton(item.action, () => {
              item.onAction?.();
              dismiss();
            }) : null}
            {item.persistent ? (
              <Pressable
                onPress={dismiss}
                accessibilityRole="button"
                accessibilityLabel="Dismiss"
                style={({ pressed }) => ({
                  width: mobile.tap,
                  height: mobile.tap,
                  alignItems: 'center',
                  justifyContent: 'center',
                  borderRadius: radii.pill,
                  backgroundColor: pressed ? colors.pressed : 'transparent',
                })}
              >
                <Icon name="x" size="md" color={colors.ink2} />
              </Pressable>
            ) : null}
          </View>
        </View>
        {layout.clip ? (
          <Pressable
            testID="toast-behind"
            sink={false}
            accessible={false}
            onPress={() => onTap(item.key)}
            style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 }}
          />
        ) : null}
      </Animated.View>
    </GestureDetector>
  );
}
