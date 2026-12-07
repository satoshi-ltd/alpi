import { Modal as NativeModal, StyleSheet, View } from 'react-native';

import { useLockState } from './lockState';

export function Modal({ visible, children, ...rest }) {
  const { locked, covered, coverColor } = useLockState();
  return (
    <NativeModal {...rest} visible={!!visible && !locked}>
      {children}
      {covered ? <View pointerEvents="none" style={[StyleSheet.absoluteFill, { backgroundColor: coverColor }]} /> : null}
    </NativeModal>
  );
}
