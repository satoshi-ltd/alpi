import React from 'react';
import * as RN from 'react-native';

export const state = { reducedMotion: false, keyboardHeight: 0, keyboardState: 0, timings: [], hold: false, pending: [], delays: [], mutables: [] };

const flat = (style) => Object.assign({}, ...[style].flat(Infinity).filter(Boolean));

const plain = ({ children, style, ...p }) => React.createElement('div', { ...p, 'data-style': JSON.stringify(flat(style)) }, children);

function hostFor(tag) {
  try {
    return RN[tag] ?? plain;
  } catch {
    return plain;
  }
}

function wrap(tag) {
  return function AnimatedHost({ entering, exiting, layout, style, ...props }) {
    const host = hostFor(tag);
    return React.createElement(host, {
      ...props,
      style: flat(style),
      'data-entering': entering ? String(entering.label ?? 'anim') : undefined,
      'data-layout': layout ? String(layout.label ?? 'anim').split(':')[0] : undefined,
    });
  };
}

function builder(label) {
  const b = { label, ms: undefined };
  b.duration = (ms) => ({ ...b, ms, label: `${label}:${ms}` });
  b.reduceMotion = () => b;
  return b;
}

const Animated = {
  View: wrap('View'),
  Text: wrap('Text'),
  ScrollView: wrap('ScrollView'),
  FlatList: function AnimatedFlatList(props) {
    const host = hostFor('FlatList');
    if (host !== plain) return React.createElement(host, props);
    const { data = [], renderItem, keyExtractor, ListEmptyComponent, ListFooterComponent } = props;
    const el = (c) => (typeof c === 'function' ? React.createElement(c) : c ?? null);
    return React.createElement(
      'div',
      { 'data-testid': props.testID },
      data.length ? data.map((item, index) => React.createElement(React.Fragment, { key: keyExtractor ? keyExtractor(item, index) : index }, renderItem({ item, index }))) : el(ListEmptyComponent),
      el(ListFooterComponent),
    );
  },
  createAnimatedComponent: (C) => function AnimatedComponent({ animatedProps, ...props }) {
    return React.createElement(C, { ...props, ...animatedProps });
  },
};

export default Animated;
export const FadeIn = builder('FadeIn');
function transition(label) {
  const t = { label };
  for (const key of ['springify', 'damping', 'stiffness', 'mass', 'duration', 'reduceMotion']) t[key] = () => t;
  return t;
}
export const LinearTransition = transition('LinearTransition');
export const LayoutAnimationConfig = ({ children }) => children;
export const FadeInDown = builder('FadeInDown');
export const FadeOut = builder('FadeOut');
export const Easing = { bezier: () => 'bezier', inOut: (e) => e, ease: 'ease', linear: 'linear' };
export const ReduceMotion = { System: 'system', Always: 'always', Never: 'never' };
export const useReducedMotion = () => state.reducedMotion;
export const KeyboardState = { UNKNOWN: 0, OPENING: 1, OPEN: 2, CLOSING: 3, CLOSED: 4 };
const keyboardState = { get value() { return state.keyboardState; } };
export const useAnimatedKeyboard = () => ({ height: { value: state.keyboardHeight }, state: keyboardState });
export const useAnimatedReaction = (prepare, react) => react(prepare());
export const useAnimatedStyle = (fn) => fn();
export const useAnimatedProps = (fn) => fn();
export const useSharedValue = (initial) => React.useRef({ value: initial }).current;
export const makeMutable = (initial) => {
  state.mutables.push(initial);
  return { value: initial };
};
export const useDerivedValue = (fn) => ({ value: fn() });
export const withTiming = (v, config, done) => {
  state.timings.push({ to: v, duration: config?.duration });
  if (done && state.hold) state.pending.push(done);
  else done?.(true);
  return v;
};
export const withSpring = (v, config, done) => {
  state.timings.push({ to: v, spring: config });
  if (done && state.hold) state.pending.push(done);
  else done?.(true);
  return v;
};
export function finishTimings(finished = true) {
  for (const done of state.pending.splice(0)) done(finished);
}
export const withDelay = (ms, v) => {
  state.delays.push(ms);
  return v;
};
export const withRepeat = (v) => v;
export const withSequence = (...v) => v[v.length - 1];
export const cancelAnimation = () => {};
export const runOnJS = (fn) => fn;
export const scheduleOnRN = (fn, ...args) => fn(...args);
