import { useContext, useRef } from 'react';
import { View } from 'react-native';

import { aimHandoff, currentHandoff, endHandoff, useMarkAway } from './handoff';
import { HandoffScreen } from './transitionMotion';

export function HandoffSlot({ children }) {
  const screen = useContext(HandoffScreen);
  const ref = useRef(null);
  const away = useMarkAway(screen?.name ?? null);
  if (!screen) return children;
  const { name, motion } = screen;

  const aim = () => {
    const node = ref.current;
    const f = currentHandoff();
    if (!motion || f?.name !== name || f.phase !== 'lift' || typeof node?.measureInWindow !== 'function') return;
    node.measureInWindow((x, y, width, height) => {
      if ([x, y, width, height].every(Number.isFinite) && width > 0) aimHandoff(name, { x, y, width, height }, motion);
      else endHandoff(name);
    });
  };

  return (
    <View ref={ref} testID="handoff-slot" collapsable={false} onLayout={aim} style={{ opacity: away ? 0 : 1 }}>
      {children}
    </View>
  );
}
