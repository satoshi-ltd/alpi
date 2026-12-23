import { useEffect, useMemo, useState } from 'react';
import { AccessibilityInfo, Platform, ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { ACCENTS, pairName, selectedAccent } from '../../../../common/accents.mjs';
import { LINE_UP_LABEL, alikeWords, lineUp, lineUpWords, lookAlike } from '../../../../common/lookAlike.mjs';
import { orderedProfiles } from '../../../../common/rosterOrder.mjs';
import { DEFAULT_SHAPE, FALLBACK_ACCENT, SHAPE_IDS, shapeOf } from '../../../../common/shapes.mjs';
import { radii, space } from '../../theme/tokens';

import { Eyebrow } from '../../components/Eyebrow';
import { Field } from '../../components/Field';
import { Fold } from '../../components/Fold';
import { Sheet } from '../../components/Sheet';
import { useToast } from '../../components/Toast';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { useEndpoint } from '../../lib/EndpointContext';
import { usePins } from '../../lib/pins';
import { useTheme } from '../../theme/ThemeContext';
import { profileLabel } from '../../lib/profileName';
import { toastFailed } from '../../../../common/toastSpec.mjs';

const HEX = /^#[0-9a-f]{6}$/i;

export function AppearanceSheet({ open, onClose, profileName, initialValue, initialShape, onSave }) {
  const { colors, fonts, fontSizes } = useTheme();
  const toast = useToast();
  const { endpoint } = useEndpoint();
  const summaries = useProfileSummaries();
  const { isProfilePinned } = usePins(endpoint?.id);
  const startShape = shapeOf(initialShape);
  const [picked, setPicked] = useState(String(initialValue ?? ACCENTS[0][1]));
  const [pickedShape, setPickedShape] = useState(startShape);
  const error = HEX.test(picked.trim()) ? null : 'Use a 6-digit #hex colour';
  const tint = error ? String(initialValue ?? ACCENTS[0][1]) : picked.trim().toLowerCase();
  const pair = pairName(pickedShape, tint);

  const team = useMemo(() => {
    const byRecency = orderedProfiles(summaries.data?.profiles);
    return orderedProfiles(byRecency, byRecency.map((p) => p.name).filter(isProfilePinned));
  }, [summaries.data, isProfilePinned]);
  const look = { shape: pickedShape, accent: tint };
  const row = lineUp(team, profileName, look);
  const alike = lookAlike(team, profileName, look);
  const [before, after] = alike ? alikeWords(alike) : [];
  const warning = open && alike ? `${before}${alike.name}${after}` : '';

  useEffect(() => {
    if (warning && Platform.OS === 'ios') AccessibilityInfo.announceForAccessibility?.(warning);
  }, [warning]);

  useEffect(() => {
    if (open && initialValue) setPicked(String(initialValue));
  }, [open, initialValue]);

  useEffect(() => {
    if (open) setPickedShape(startShape);
  }, [open, startShape]);

  const handleSave = async () => {
    if (error) return;
    const accent = picked.trim().toLowerCase();
    const changes = {};
    if (pickedShape !== startShape) changes.shape = pickedShape;
    if (accent !== String(initialValue ?? '').trim().toLowerCase()) changes.accent = accent;
    if (!Object.keys(changes).length) {
      onClose?.();
      return;
    }
    let saved;
    try {
      saved = Promise.resolve(onSave?.(changes));
    } catch (e) {
      saved = Promise.reject(e);
    }
    onClose?.();
    try {
      await saved;
      toast({ title: 'Appearance saved', kind: 'success' });
    } catch (e) {
      toast(toastFailed('Couldn’t save the appearance', e));
    }
  };

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Appearance"
      subtitle={`@${profileLabel(profileName ?? '')} · shape and colour`}
      primaryAction={{ label: 'Save appearance', onPress: handleSave, disabled: !!error }}
    >
      <ScrollView keyboardShouldPersistTaps="handled">
        <View style={{ paddingHorizontal: space.s7, paddingTop: space.s3, gap: space.s3 }}>
          <Eyebrow>Shape</Eyebrow>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {SHAPE_IDS.map((id) => {
              const sel = pickedShape === id;
              return (
                <Pressable
                  key={id}
                  accessibilityRole="button"
                  accessibilityLabel={id}
                  accessibilityState={{ selected: sel }}
                  onPress={() => setPickedShape(id)}
                  style={{ width: `${100 / 6}%`, minHeight: 56, alignItems: 'center', justifyContent: 'center' }}
                >
                  <View
                    style={{
                      width: 48,
                      height: 48,
                      borderRadius: radii.control,
                      alignItems: 'center',
                      justifyContent: 'center',
                      backgroundColor: sel ? colors.selected : 'transparent',
                    }}
                  >
                    <Fold shape={id} color={tint} size={28} />
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
        <View style={{ paddingHorizontal: space.s7, paddingTop: space.s5, gap: space.s3 }}>
          <Eyebrow>Colour</Eyebrow>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap' }}>
            {ACCENTS.map(([name, hex]) => {
              const sel = selectedAccent(picked) === hex.toLowerCase();
              return (
                <Pressable
                  key={hex}
                  accessibilityRole="button"
                  accessibilityLabel={name}
                  accessibilityState={{ selected: sel }}
                  onPress={() => setPicked(hex)}
                  style={{ width: `${100 / 6}%`, minHeight: 56, alignItems: 'center', justifyContent: 'center' }}
                >
                  <View
                    style={{
                      width: 48,
                      height: 48,
                      borderRadius: radii.control,
                      alignItems: 'center',
                      justifyContent: 'center',
                      backgroundColor: sel ? colors.selected : 'transparent',
                    }}
                  >
                    <View style={{ width: 28, height: 28, borderRadius: radii.pill, backgroundColor: hex }} />
                  </View>
                </Pressable>
              );
            })}
          </View>
        </View>
        <View
          style={{
            paddingHorizontal: space.s7,
            paddingTop: space.s4,
            flexDirection: 'row',
            alignItems: 'center',
            gap: space.s6,
          }}
        >
          <Fold shape={pickedShape} color={tint} size={40} />
          <Text style={{ flex: 1, fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.ink }}>
            {pair.charAt(0).toUpperCase() + pair.slice(1)}
          </Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Reset to ${DEFAULT_SHAPE}`}
            onPress={() => setPickedShape(DEFAULT_SHAPE)}
            style={{ minHeight: 44, minWidth: 44, justifyContent: 'center', paddingHorizontal: space.s3 }}
          >
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink2 }}>
              {`Reset to ${DEFAULT_SHAPE}`}
            </Text>
          </Pressable>
        </View>
        {row ? (
          <View style={{ paddingHorizontal: space.s7, paddingTop: space.s5, gap: space.s3 }}>
            <Eyebrow>{LINE_UP_LABEL}</Eyebrow>
            <View
              accessible
              accessibilityRole="image"
              accessibilityLabel={lineUpWords(row, profileLabel)}
              style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 2 }}
            >
              {row.map((p) => (
                <View
                  key={p.name}
                  testID={p.mine ? 'line-up-mine' : 'line-up-other'}
                  style={{
                    width: 32,
                    height: 32,
                    borderRadius: radii.control,
                    alignItems: 'center',
                    justifyContent: 'center',
                    backgroundColor: p.mine ? colors.selected : 'transparent',
                  }}
                >
                  <Fold shape={p.shape} color={p.accent ?? FALLBACK_ACCENT} size="row" still />
                </View>
              ))}
            </View>
            <View accessibilityLiveRegion="polite">
              {alike ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink2 }}>
                  {before}
                  <Text style={{ fontFamily: fonts.sans.semibold, color: colors.ink }}>{alike.name}</Text>
                  {after}
                </Text>
              ) : null}
            </View>
          </View>
        ) : null}
        <View style={{ paddingHorizontal: space.s7, paddingTop: space.s5, paddingBottom: space.s7, gap: space.s3 }}>
          <Field
            label="Custom hex"
            helper="6-digit #hex — overrides the curated set"
            value={picked}
            onChangeText={setPicked}
            mono
            autoCapitalize="none"
            autoCorrect={false}
            error={error}
          />
        </View>
      </ScrollView>
    </Sheet>
  );
}
