import { useEffect, useState } from 'react';
import * as ReactNative from 'react-native';

export const A11Y_TEXT = 1.35;

export function compactHeader({ keyboard = false, width = 0, height = 0, fontScale = 1 }) {
  return keyboard || (width > 0 && height > 0 && width > height) || fontScale > A11Y_TEXT;
}

function rn(name) {
  try {
    return ReactNative[name] ?? null;
  } catch {
    return null;
  }
}

function keyboardShown() {
  try {
    return !!rn('Keyboard')?.isVisible?.();
  } catch {
    return false;
  }
}

export function useCompactHeader(textScale = 1) {
  const dims = rn('useWindowDimensions')?.() ?? {};
  const [keyboard, setKeyboard] = useState(keyboardShown);
  useEffect(() => {
    const kb = rn('Keyboard');
    if (!kb?.addListener) return undefined;
    const ios = rn('Platform')?.OS === 'ios';
    const sync = () => setKeyboard(keyboardShown());
    const subs = [
      kb.addListener(ios ? 'keyboardWillShow' : 'keyboardDidShow', () => setKeyboard(true)),
      kb.addListener(ios ? 'keyboardWillHide' : 'keyboardDidHide', () => setKeyboard(false)),
      ios ? kb.addListener('keyboardDidShow', () => setKeyboard(true)) : null,
      ios ? kb.addListener('keyboardDidHide', () => setKeyboard(false)) : null,
      rn('AppState')?.addEventListener?.('change', (s) => s === 'active' && sync()),
      rn('Dimensions')?.addEventListener?.('change', sync),
    ];
    return () => subs.forEach((s) => s?.remove?.());
  }, []);
  return compactHeader({ keyboard, width: dims.width, height: dims.height, fontScale: (dims.fontScale ?? 1) * textScale });
}
