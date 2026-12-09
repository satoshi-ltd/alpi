import { useMemo } from 'react';
import { ScrollView } from 'react-native';
import { PickerRow } from '../../components/PickerRow';
import { Sheet } from '../../components/Sheet';
import { useTheme } from '../../theme/ThemeContext';
import { endChoices } from '../../../../common/connectionEnd.mjs';

export function ConnectionEndSheet({ open, onClose, subtitle, current = null, onPick }) {
  const { colors } = useTheme();
  const choices = useMemo(() => endChoices(), [open]);
  return (
    <Sheet open={open} onClose={onClose} title="Access ends" subtitle={subtitle}>
      <ScrollView>
        {choices.map((choice) => (
          <PickerRow
            key={choice.value}
            label={choice.label}
            helper={choice.value === 'never' ? choice.detail : undefined}
            meta={choice.value === 'never' ? undefined : choice.detail}
            selected={current === choice.value}
            accent={colors.ink}
            onPress={() => onPick?.(choice)}
          />
        ))}
      </ScrollView>
    </Sheet>
  );
}
