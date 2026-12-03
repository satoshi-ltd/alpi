import { Keyboard } from 'react-native';
import { Pressable } from './Pressable';

export function KeyboardDismissArea({ children }) {
  return (
    <Pressable sink={false} style={{ flex: 1 }} onPress={Keyboard.dismiss} accessible={false} focusable={false}>
      {children}
    </Pressable>
  );
}
