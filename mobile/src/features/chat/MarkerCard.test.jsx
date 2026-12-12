import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(() => { cleanup(); themeMode.mode = undefined; });

const { fontOf, flatStyle } = vi.hoisted(() => ({
  fontOf: (style) => [style].flat(Infinity).filter(Boolean).reduce((f, s) => s.fontFamily ?? f, null),
  flatStyle: (style) => Object.assign({}, ...[style].flat(Infinity).filter(Boolean)),
}));

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) =>
    React.createElement('div', { ...p, 'data-style': JSON.stringify(flatStyle(style)) }, children);
  const Text = ({ children, style, ...p }) => {
    const flat = flatStyle(style);
    return React.createElement(
      'span',
      {
        ...p,
        'data-font': fontOf(style),
        'data-size': flat.fontSize,
        'data-lh': flat.lineHeight,
      },
      children,
    );
  };
  const Pressable = ({ children, style, onLongPress, ...p }) =>
    React.createElement('div', { ...p, 'data-pressable': '', 'data-style': JSON.stringify(flatStyle(style)), onContextMenu: onLongPress }, children);
  return { View, Text, Pressable, StyleSheet: { create: (s) => s } };
});

const themeMode = vi.hoisted(() => ({ mode: undefined }));
vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({
    mode: themeMode.mode,
    colors: { ink: '#000000', ink3: '#666666', bgPane: '#ffffff', warning: '#cc8800' },
    fonts: {
      sans: { regular: 'Geist_400Regular', medium: 'Geist_500Medium', semibold: 'Geist_600SemiBold' },
      monoMedium: 'GeistMono_500Medium',
      monoSemibold: 'GeistMono_600SemiBold',
    },
    shadow: { sm: { shadowOpacity: 0.06, shadowRadius: 2, elevation: 1 } },
    fontSizes: { md: 14, sm: 12, xs: 11 },
  }),
}));

vi.mock('../../components/Fold', () => ({ Fold: ({ shape, color, size, outlined }) => React.createElement('span', { 'data-shape': shape ?? 'diamond', 'data-color': color, 'data-size': size, 'data-outlined': String(!!outlined) }) }));
vi.mock('../../components/Dot', () => ({ Dot: () => React.createElement('span', { 'data-dot': 'true' }) }));
vi.mock('../../components/RichText', () => ({
  RichText: ({ children }) => React.createElement('span', { 'data-rich': 'true' }, children),
}));

import { BUBBLE_MAX_PANE } from '../../lib/panes';
import { ICONS } from '../../../../common/iconPaths.mjs';
import { mixHex } from '../../../../common/color.mjs';
import { accentTint } from '../../../../common/tint.mjs';
import { PaneContext } from '../../nav/PaneContext';
import { iconSizes, iconStrokeFor } from '../../theme/tokens';
import { MarkerCard } from './MarkerCard';

function caps(container) {
  return [...container.querySelectorAll('div')]
    .map((node) => JSON.parse(node.getAttribute('data-style') || '{}').maxWidth)
    .filter(Boolean);
}

describe('MarkerCard typography', () => {
  it('draws the done tick with the icon set, at the constant icon stroke', () => {
    const { container } = render(<MarkerCard variant="done" hubColor="#0af0af" seq={12} speakerName="scout" title="shipped" />);
    const tick = container.querySelector('svg');
    expect(tick.getAttribute('width')).toBe(String(iconSizes.xs));
    expect(Number(tick.getAttribute('stroke-width'))).toBeCloseTo(iconStrokeFor(iconSizes.xs), 5);
    expect(tick.querySelector('path').getAttribute('d')).toBe(ICONS.check[0][1].d);
  });

  it('keeps eyebrow, meta and title on their own tokens', () => {
    render(<MarkerCard variant="task" hubColor="#0af0af" seq={7} speakerName="scout" title="collect the brief" />);
    expect(screen.getByText('Task').getAttribute('data-font')).toBe('Geist_600SemiBold');
    expect(screen.getByText('#7').getAttribute('data-font')).toBe('Geist_500Medium');
    expect(screen.getByText('collect the brief').getAttribute('data-font')).toBe('Geist_600SemiBold');
  });
});

describe('MarkerCard speaker fold', () => {
  it('marks the speaker with their fold in the hub colour', () => {
    const { container } = render(<MarkerCard variant="task" hubColor="#0af0af" hubShape="shield" seq={7} speakerName="scout" title="collect" />);
    const fold = container.querySelector('[data-shape]');
    expect(fold.getAttribute('data-shape')).toBe('shield');
    expect(fold.getAttribute('data-color')).toBe('#0af0af');
  });

  it('keeps the diamond when the speaker has no fold', () => {
    const { container } = render(<MarkerCard variant="task" hubColor="#0af0af" seq={7} speakerName="scout" title="collect" />);
    expect(container.querySelector('[data-shape]').getAttribute('data-shape')).toBe('diamond');
  });
});

describe('MarkerCard descenders', () => {
  it('leaves the speaker name room for a descender, since profile names carry g and y', () => {
    render(<MarkerCard variant="task" hubColor="#0af0af" seq={7} speakerName="lingo" title="translate" />);
    const name = screen.getByText('lingo');
    expect(Number(name.getAttribute('data-lh'))).toBeGreaterThan(Number(name.getAttribute('data-size')));
  });
});

describe('MarkerCard surface', () => {
  it('stays flat like the rest of the transcript', () => {
    const { container } = render(
      <MarkerCard variant="done" hubColor="#0af0af" seq={12} speakerName="scout" title="shipped" />,
    );
    const styles = [...container.querySelectorAll('div')]
      .map((node) => JSON.parse(node.getAttribute('data-style') || '{}'));
    expect(styles.length).toBeGreaterThan(0);
    for (const style of styles) {
      expect(style.shadowOpacity).toBeUndefined();
      expect(style.elevation).toBeUndefined();
    }
  });
});

describe('MarkerCard cap by pane mode', () => {
  it('keeps the phone cap outside a pane provider', () => {
    const { container } = render(<MarkerCard variant="task" hubColor="#0af0af" title="collect the brief" />);
    expect(caps(container)).toEqual(['90%']);
  });

  it('follows the transcript bubbles to the desktop cap in two-pane mode', () => {
    const { container } = render(
      <PaneContext.Provider value={{ twoPane: true, side: 'detail' }}>
        <MarkerCard variant="task" hubColor="#0af0af" title="collect the brief" />
      </PaneContext.Provider>,
    );
    expect(caps(container)).toEqual([BUBBLE_MAX_PANE]);
  });
});

describe('MarkerCard chat floor', () => {
  it('keeps its eyebrow and meta at 12 pt or more', () => {
    render(<MarkerCard variant="task" hubColor="#0af0af" seq={7} speakerName="lingo" title="translate" />);
    expect(Number(screen.getByText('Task').getAttribute('data-size'))).toBeGreaterThanOrEqual(12);
    expect(Number(screen.getByText('lingo').getAttribute('data-size'))).toBeGreaterThanOrEqual(12);
  });
});


describe('MarkerCard long press', () => {
  it('is a plain card until a long press is wanted, then opens it from the card', () => {
    const { container, rerender } = render(<MarkerCard variant="done" speakerName="lingo">Finished.</MarkerCard>);
    expect(container.querySelector('[data-pressable]')).toBeNull();
    const onLongPress = vi.fn();
    rerender(<MarkerCard variant="done" speakerName="lingo" onLongPress={onLongPress}>Finished.</MarkerCard>);
    fireEvent.contextMenu(container.querySelector('[data-pressable]'));
    expect(onLongPress).toHaveBeenCalledTimes(1);
  });
});

describe('MarkerCard calm tint and lane', () => {
  const cardTint = (container) =>
    [...container.querySelectorAll('div')].map((n) => JSON.parse(n.getAttribute('data-style') || '{}')).find((st) => st.backgroundColor)?.backgroundColor;
  const lane = (container) => JSON.parse(container.firstChild.getAttribute('data-style'));

  it.each(['task', 'working', 'done'])('tints %s at 0.10 of the speaker accent over the pane', (variant) => {
    const { container } = render(<MarkerCard variant={variant} hubColor="#0af0af" title="x" />);
    expect(cardTint(container)).toBe(mixHex('#0af0af', 0.1, '#ffffff'));
  });

  it('tints skip at 0.12 of the warning colour', () => {
    const { container } = render(<MarkerCard variant="skip" hubColor="#0af0af" title="x" />);
    expect(cardTint(container)).toBe(mixHex('#cc8800', 0.12, '#ffffff'));
  });

  it.each(['task', 'working', 'done', 'skip'])('puts %s on the one left lane, whoever spoke', (variant) => {
    const { container } = render(<MarkerCard variant={variant} hubColor="#0af0af" isFromHub side="right" title="x" />);
    expect(lane(container)).toMatchObject({ alignItems: 'flex-start', paddingHorizontal: 16 });
  });

  it('carries the state in the eyebrow word', () => {
    render(<MarkerCard variant="done" hubColor="#0af0af" title="x" />);
    expect(screen.getByText('Done')).toBeTruthy();
  });
});

describe('MarkerCard lift tint', () => {
  const cardTint = (container) =>
    [...container.querySelectorAll('div')].map((n) => JSON.parse(n.getAttribute('data-style') || '{}')).find((st) => st.backgroundColor)?.backgroundColor;

  it.each([['task', 0.1], ['working', 0.1], ['done', 0.1]])('tints %s from the hub\'s lift in light', (variant, amount) => {
    themeMode.mode = 'light';
    const { container } = render(<MarkerCard variant={variant} hubColor="#3899e2" title="x" />);
    expect(cardTint(container)).toBe(accentTint('#3899e2', '#ffffff', amount, 'light'));
    expect(cardTint(container)).not.toBe(mixHex('#3899e2', amount, '#ffffff'));
  });

  it('keeps today\'s mix in dark', () => {
    themeMode.mode = 'dark';
    const { container } = render(<MarkerCard variant="task" hubColor="#3899e2" title="x" />);
    expect(cardTint(container)).toBe(mixHex('#3899e2', 0.1, '#ffffff'));
  });

  it('keeps skip on the warning colour whatever the theme', () => {
    themeMode.mode = 'light';
    const { container } = render(<MarkerCard variant="skip" hubColor="#3899e2" title="x" />);
    expect(cardTint(container)).toBe(mixHex('#cc8800', 0.12, '#ffffff'));
  });
});
