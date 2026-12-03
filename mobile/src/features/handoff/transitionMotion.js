import { createContext, useEffect, useMemo } from 'react';
import { useNavigation } from 'expo-router';
import { useTransitionProgress } from 'react-native-screens';

import { endHandoff, flyBack, landHandoff } from './handoff';

export const HandoffScreen = createContext(null);

function useScreenMotion() {
  try {
    return useTransitionProgress();
  } catch {
    return null;
  }
}

export function leaving(navigation, key) {
  const routes = navigation?.getState?.()?.routes;
  if (!routes || !key) return false;
  return routes.length > 0 && routes[routes.length - 1].key === key;
}

export function useHandoffScreen(name, enabled) {
  const motion = useScreenMotion();
  const navigation = useNavigation();
  useEffect(() => {
    if (!enabled || !navigation?.addListener) return undefined;
    const subs = [
      navigation.addListener('transitionStart', (e) => {
        if (!e?.data?.closing) return;
        if (leaving(navigation, e.target)) flyBack(name, motion);
        else endHandoff(name);
      }),
      navigation.addListener('transitionEnd', (e) => { if (e?.data?.closing) endHandoff(name); else landHandoff(name); }),
      navigation.addListener('gestureCancel', () => landHandoff(name)),
    ];
    return () => {
      for (const off of subs) off?.();
      endHandoff(name);
    };
  }, [navigation, name, motion, enabled]);
  return useMemo(() => (enabled && motion ? { name, motion } : null), [enabled, motion, name]);
}
