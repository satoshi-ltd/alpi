import { Animated, View } from 'react-native';

import { Fold } from '../../components/Fold';
import { MARK_SIZES } from '../../../../common/agentMarks.mjs';
import { flightPath, landingSize, useHandoff } from './handoff';

export function travel({ progress, closing }) {
  return Animated.add(closing, Animated.multiply(progress, Animated.subtract(1, Animated.multiply(closing, 2))));
}

export function HandoffLayer() {
  const flight = useHandoff();
  if (!flight || !flight.to || !flight.motion || (flight.phase !== 'open' && flight.phase !== 'back')) return null;
  const { from, to } = flight;
  const size = MARK_SIZES.list;
  const { left, top, dx, dy, scale } = flightPath(from, to, size, landingSize(to));
  const t = travel(flight.motion);
  return (
    <View testID="handoff-layer" pointerEvents="none" style={{ position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, zIndex: 10 }}>
      <Animated.View
        testID="handoff-mark"
        style={{
          position: 'absolute',
          left,
          top,
          width: size,
          height: size,
          alignItems: 'center',
          justifyContent: 'center',
          transform: [
            { translateX: t.interpolate({ inputRange: [0, 1], outputRange: [0, dx] }) },
            { translateY: t.interpolate({ inputRange: [0, 1], outputRange: [0, dy] }) },
            { scale: t.interpolate({ inputRange: [0, 1], outputRange: [1, scale] }) },
          ],
        }}
      >
        <Fold shape={flight.shape} color={flight.accent} size={size} seed={flight.name} />
      </Animated.View>
    </View>
  );
}
