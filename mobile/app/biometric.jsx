import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../src/components/Pressable';
import { SafeAreaView } from 'react-native-safe-area-context';
import { radii, space } from '../src/theme/tokens';

import { Pill } from '../src/components/Pill';
import { Row, RowGroup, RowSeparator, SectionHeader } from '../src/components/Row';
import { ScreenHeader } from '../src/components/ScreenHeader';
import { useToast } from '../src/components/Toast';
import { useBack } from '../src/hooks/useBack';
import { authenticate, biometricCapabilities, getBiometricPref, setBiometricPref } from '../src/lib/biometric';
import { useTheme } from '../src/theme/ThemeContext';

export default function BiometricSettings() {
  const goBack = useBack();
  const toast = useToast();
  const { colors, fonts, fontSizes } = useTheme();
  const [caps, setCaps] = useState({ hasHardware: false, enrolled: false, label: 'Biometric' });
  const [on, setOn] = useState(false);

  useEffect(() => {
    biometricCapabilities().then(setCaps);
    getBiometricPref().then(setOn);
  }, []);

  const toggle = async () => {
    if (!caps.hasHardware) {
      toast({ title: 'Not available', hint: 'This device has no biometric hardware', kind: 'warning' });
      return;
    }
    if (!caps.enrolled) {
      toast({ title: 'Not set up', hint: `Set up ${caps.label} in your OS settings`, kind: 'warning' });
      return;
    }
    if (!on) {
      const ok = await authenticate(`Enable ${caps.label} unlock`);
      if (!ok) return;
      await setBiometricPref(true);
      setOn(true);
      toast({ title: `${caps.label} on`, hint: 'Asked at start, after five minutes away and before a notification answers', kind: 'success' });
    } else {
      await setBiometricPref(false);
      setOn(false);
    }
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader title="Biometric unlock" subtitle="This phone · at start and after five minutes away" onBack={goBack} />
      <ScrollView>
        <SectionHeader>Capability</SectionHeader>
        <RowGroup>
          <Row
            label="Hardware"
            value={<Pill tone={caps.hasHardware ? 'on' : undefined} off={!caps.hasHardware}>{caps.hasHardware ? 'detected' : 'none'}</Pill>}
            chevron={false}
          />
          <RowSeparator />
          <Row
            label={caps.label}
            value={<Pill tone={caps.enrolled ? 'on' : undefined} off={!caps.enrolled}>{caps.enrolled ? 'enrolled' : 'not enrolled'}</Pill>}
            chevron={false}
          />
        </RowGroup>

        <SectionHeader>Unlock</SectionHeader>
        <RowGroup>
          <Pressable
            onPress={toggle}
            accessibilityRole="switch"
            accessibilityLabel={`Require ${caps.label} on cold start`}
            accessibilityState={{ checked: !!on }}
            android_ripple={{ color: colors.pressed }}
            style={({ pressed }) => ({
              paddingHorizontal: space.s7,
              paddingVertical: space.s6,
              flexDirection: 'row',
              alignItems: 'center',
              backgroundColor: pressed ? colors.pressed : 'transparent',
            })}
          >
            <View style={{ flex: 1, gap: space.s1 }}>
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.lg, color: colors.ink }}>
                Require {caps.label} on cold start
              </Text>
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>
                {on ? 'on' : 'off'}
              </Text>
            </View>
            <View
              style={{
                width: 44,
                height: 28,
                borderRadius: radii.pill,
                backgroundColor: on ? colors.ink : colors.line,
                padding: space.s1,
                alignItems: on ? 'flex-end' : 'flex-start',
                justifyContent: 'center',
              }}
            >
              <View style={{ width: 20, height: 20, borderRadius: radii.pill, backgroundColor: colors.bgPane }} />
            </View>
          </Pressable>
        </RowGroup>
      </ScrollView>
    </SafeAreaView>
  );
}
