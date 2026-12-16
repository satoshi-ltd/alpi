import { useContext, useEffect, useRef } from 'react';
import { View } from 'react-native';

import { aimHandoff, currentHandoff, endHandoff, reaimHandoff, useMarkAway } from './handoff';
import { HandoffScreen } from './transitionMotion';

export function HandoffSlot({ children, track = null }) {
  const screen = useContext(HandoffScreen);
  const ref = useRef(null);
  const away = useMarkAway(screen?.name ?? null);
  const aimRef = useRef(null);
  useEffect(() => {
    if (!away) aimRef.current?.(true);
  }, [away, track]);
  if (!screen) return children;
  const { name, motion } = screen;

  const aim = (landed) => {
    const node = ref.current;
    const f = currentHandoff();
    if (landed === true && f?.phase !== 'rest') return;
    if (!motion || f?.name !== name || (f.phase !== 'lift' && f.phase !== 'rest') || typeof node?.measureInWindow !== 'function') return;
    const lift = f.phase === 'lift';
    node.measureInWindow((x, y, width, height) => {
      const ok = [x, y, width, height].every(Number.isFinite) && width > 0;
      if (lift && ok) aimHandoff(name, { x, y, width, height }, motion);
      else if (lift) endHandoff(name);
      else if (ok) reaimHandoff(name, { x, y, width, height });
    });
  };

  aimRef.current = aim;

  return (
    <View ref={ref} testID="handoff-slot" collapsable={false} onLayout={aim} style={{ opacity: away ? 0 : 1 }}>
      {children}
    </View>
  );
}
