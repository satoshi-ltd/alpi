import React from 'react';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';

afterEach(cleanup);

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) =>
    React.createElement('div', { ...p, 'data-style': JSON.stringify(style ?? {}) }, children);
  const Text = ({ children, style, numberOfLines, ...p }) =>
    React.createElement('span', { ...p, 'data-style': JSON.stringify(style ?? {}) }, children);
  const Pressable = ({ children, onPress, style, accessibilityLabel, hitSlop, ...p }) =>
    React.createElement(
      'button',
      {
        type: 'button',
        onClick: onPress,
        'aria-label': accessibilityLabel,
        'data-hitslop': hitSlop === undefined ? undefined : String(hitSlop),
        'data-style': JSON.stringify((typeof style === 'function' ? style({ pressed: false }) : style) ?? {}),
      },
      children,
    );
  return { View, Text, Pressable };
});

vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      ink: '#000',
      ink2: '#333',
      ink3: '#666',
      bg: '#fff',
      bgElev: '#ffffff',
      bgSide: '#f5f6f8',
      field: '#f4f4f4',
      line: '#e6e6e6',
      line2: '#dcdcdc',
      selected: '#eee',
      pressed: '#ddd',
      success: '#0f0',
      warning: '#ff0',
      danger: '#f00',
    },
    fonts: { sans: { semibold: 'Geist_600SemiBold', medium: 'Geist_500Medium' }, mono: 'GeistMono_400Regular' },
    fontSizes: { xxs: 9, xs: 11, sm: 14, base: 13, lg: 16, xl: 20 },
    mobile: { tap: 44 },
  }),
}));

vi.mock('../../components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', {}, name) }));

import { CHROME_BTN, CONN_EDGE_NUDGE, tapSlop } from '../../lib/panes';
import { PaneContext } from '../../nav/PaneContext';
import { iconSizes, space } from '../../theme/tokens';
import { ConnHeader } from './ConnHeader';

const rootStyleOf = (container) => JSON.parse(container.querySelector('[data-style]').getAttribute('data-style'));
const styleOf = (node) => JSON.parse(node.getAttribute('data-style') || '{}');

const inSidebar = (ui) =>
  render(<PaneContext.Provider value={{ twoPane: true, side: 'list' }}>{ui}</PaneContext.Provider>);

describe('ConnHeader bar', () => {
  it('is one 52 pt row on the phone and in the sidebar', () => {
    for (const mount of [render, inSidebar]) {
      const { container } = mount(<ConnHeader name="casa" host="h" onConnPress={() => {}} />);
      const root = rootStyleOf(container);
      expect(root.flexDirection).toBe('row');
      expect(root.minHeight).toBe(52);
      cleanup();
    }
  });

  it('closes the header with space, never a hairline', () => {
    const { container } = render(<ConnHeader name="Local" host="host.sock" />);
    expect(rootStyleOf(container).borderBottomWidth).toBeUndefined();
    expect(rootStyleOf(container).borderBottomColor).toBeUndefined();
  });

  it('drops the Connection eyebrow, the cpu icon and the host line from the screen', () => {
    for (const mount of [render, inSidebar]) {
      mount(<ConnHeader name="casa" host="100.99.29.84" onConnPress={() => {}} />);
      expect(screen.queryByText('Connection')).toBeNull();
      expect(screen.queryByText('cpu')).toBeNull();
      expect(screen.queryByText('100.99.29.84')).toBeNull();
      expect(screen.getByText('casa')).toBeTruthy();
      cleanup();
    }
  });

  it('keeps the host in the trigger label for a screen reader', () => {
    render(<ConnHeader name="casa" host="100.99.29.84" onConnPress={() => {}} />);
    expect(screen.getByLabelText('Connection casa, 100.99.29.84, online')).toBeTruthy();
  });

  it('titles the phone at 20 pt and the sidebar at 16 pt, both on the type ladder', () => {
    render(<ConnHeader name="casa" host="h" onConnPress={() => {}} />);
    expect(styleOf(screen.getByText('casa')).fontSize).toBe(20);
    cleanup();
    inSidebar(<ConnHeader name="casa" host="h" onConnPress={() => {}} />);
    expect(styleOf(screen.getByText('casa')).fontSize).toBe(16);
  });

  it('opens the connection sheet from the title', () => {
    const onConnPress = vi.fn();
    render(<ConnHeader name="casa" host="h" onConnPress={onConnPress} />);
    screen.getByLabelText(/^Connection casa/).click();
    expect(onConnPress).toHaveBeenCalledTimes(1);
  });
});

describe('ConnHeader in the sidebar', () => {
  it('sits on the sidebar surface, never on the white pane background', () => {
    const { container } = inSidebar(<ConnHeader name="Local" host="host.sock" />);
    const style = rootStyleOf(container);
    expect(style.backgroundColor).toBe('#f5f6f8');
    expect(style.backgroundColor).not.toBe('#fff');
  });

  it('draws the same title button on the phone as in the sidebar', () => {
    const shapeOf = () => styleOf(screen.getByLabelText(/^Connection /));
    render(<ConnHeader name="Local" host="host.sock" onConnPress={() => {}} />);
    const phone = shapeOf();
    cleanup();
    inSidebar(<ConnHeader name="Local" host="host.sock" onConnPress={() => {}} />);
    const tablet = shapeOf();
    for (const key of ['borderRadius', 'backgroundColor', 'paddingHorizontal', 'gap', 'minHeight']) {
      expect(phone[key]).toBe(tablet[key]);
    }
  });

  it('draws the search toggle as a 44 pt round button, the touch target itself', () => {
    inSidebar(<ConnHeader name="Local" host="host.sock" onToggleSearch={() => {}} />);
    const style = styleOf(screen.getByLabelText('Filter profiles and workgroups'));
    expect(style.height).toBe(CHROME_BTN);
    expect(style.height).toBe(44);
    expect(style.borderRadius).toBe(999);
    expect(style.height + tapSlop(CHROME_BTN) * 2).toBe(44);
  });

  it('presses its trailing button with the pressed fill and marks an open filter with the selected fill', () => {
    const text = readFileSync(join(import.meta.dirname, 'ConnHeader.jsx'), 'utf8');
    expect(text).toMatch(/backgroundColor: pressed \? colors\.pressed : on \? colors\.selected : 'transparent'/);
    render(<ConnHeader name="Local" host="host.sock" searchOpen onToggleSearch={() => {}} />);
    expect(styleOf(screen.getByLabelText('Close filter')).backgroundColor).toBe('#eee');
  });

  it('shows hide-sidebar instead of search when the sidebar can collapse', () => {
    inSidebar(<ConnHeader name="Local" host="host.sock" onCollapse={() => {}} onToggleSearch={() => {}} />);
    expect(screen.getByLabelText('Hide sidebar')).toBeTruthy();
    expect(screen.queryByLabelText('Filter profiles and workgroups')).toBeNull();
  });
});

describe('ConnHeader job', () => {
  it.each([
    ['the phone', render],
    ['the sidebar', inSidebar],
  ])('leaves %s header with the connection and the search toggle, no bell and no gear', (_, mount) => {
    mount(<ConnHeader name="Local" host="host.sock" onConnPress={() => {}} onToggleSearch={() => {}} />);
    expect(screen.getByLabelText('Filter profiles and workgroups')).toBeTruthy();
    expect(screen.queryByText('bell')).toBeNull();
    expect(screen.queryByText('gear')).toBeNull();
  });

  it('takes no bell or gear handler at all — the footer owns both entries', () => {
    const text = readFileSync(join(import.meta.dirname, 'ConnHeader.jsx'), 'utf8');
    expect(text).not.toMatch(/onBellPress|onGearPress|unread/);
  });

  it('draws no activity entry — the footer beside the bell owns it, on phone and fold alike', () => {
    for (const mount of [render, inSidebar]) {
      mount(<ConnHeader name="Local" host="host.sock" onActivityPress={() => {}} needsYou={2} />);
      expect(screen.queryByLabelText(/^Activity/)).toBeNull();
      cleanup();
    }
    const text = readFileSync(join(import.meta.dirname, 'ConnHeader.jsx'), 'utf8');
    expect(text).not.toMatch(/onActivityPress|needsYou/);
  });
});

describe('ConnHeader status', () => {
  const dotOf = (container) => container.querySelector('[testID="conn-status-dot"]');

  it('draws no word for online, the dot says it, and still speaks it', () => {
    render(<ConnHeader name="casa" host="h" status="online" onConnPress={() => {}} />);
    expect(screen.queryByText('online')).toBeNull();
    expect(screen.getByLabelText('Connection casa, h, online')).toBeTruthy();
  });

  it('says the state in words beside the dot, in the label too', () => {
    const { rerender } = render(<ConnHeader name="casa" host="h" status="offline" onConnPress={() => {}} />);
    expect(screen.getByText('offline · retrying…')).toBeTruthy();
    expect(screen.getByLabelText('Connection casa, h, offline · retrying…')).toBeTruthy();
    rerender(<ConnHeader name="casa" host="h" status="auth-failed" onConnPress={() => {}} />);
    expect(screen.getByText('sign-in failed')).toBeTruthy();
    rerender(<ConnHeader name="casa" host="h" status="disabled" onConnPress={() => {}} />);
    expect(screen.getByText('disabled')).toBeTruthy();
    rerender(<ConnHeader name="casa" host="h" status="ended" onConnPress={() => {}} />);
    expect(screen.getByText('ended')).toBeTruthy();
    rerender(<ConnHeader name="casa" host="h" status="unknown" onConnPress={() => {}} />);
    expect(screen.getByText('connecting…')).toBeTruthy();
  });

  it('puts the dot right after the name inside the title button, from the dot scale', () => {
    const { container } = render(<ConnHeader name="casa" host="h" onConnPress={() => {}} />);
    const dot = dotOf(container);
    expect(dot).not.toBeNull();
    expect(dot.closest('button')).toBe(screen.getByLabelText(/^Connection casa/));
    expect(dot.previousElementSibling.textContent).toBe('casa');
    expect(styleOf(dot)).toMatchObject({ width: 8, height: 8, borderRadius: 4 });
    const text = readFileSync(join(import.meta.dirname, 'ConnHeader.jsx'), 'utf8');
    expect(text).toMatch(/\.\.\.dotShape\('md'\), backgroundColor: statusColor/);
  });

  it('colours the dot by state', () => {
    const { container, rerender } = render(<ConnHeader name="casa" host="h" status="online" onConnPress={() => {}} />);
    expect(styleOf(dotOf(container)).backgroundColor).toBe('#0f0');
    rerender(<ConnHeader name="casa" host="h" status="offline" onConnPress={() => {}} />);
    expect(styleOf(dotOf(container)).backgroundColor).toBe('#f00');
    rerender(<ConnHeader name="casa" host="h" status="unknown" onConnPress={() => {}} />);
    expect(styleOf(dotOf(container)).backgroundColor).toBe('#666');
  });

  it('keeps the title button at the 44 pt touch floor and lets a long name or word truncate', () => {
    render(<ConnHeader name="a-very-long-connection-name" host="h" status="offline" onConnPress={() => {}} />);
    const trigger = styleOf(screen.getByLabelText(/^Connection a-very/));
    expect(trigger.minHeight).toBe(44);
    expect(trigger.flexShrink).toBe(1);
  });
});

describe('ConnHeader right edge', () => {
  it('puts the trailing icon ink 24.5 pt from the screen edge', () => {
    const { container } = render(<ConnHeader name="Local" host="host.sock" onToggleSearch={() => {}} onConnPress={() => {}} />);
    const header = rootStyleOf(container);
    const wrap = styleOf(screen.getByLabelText('Filter profiles and workgroups').parentElement);
    const iconInk = header.paddingRight + wrap.paddingRight + (CHROME_BTN - iconSizes.md) / 2;
    expect(header.paddingRight).toBe(space.s5);
    expect(wrap.paddingRight).toBe(CONN_EDGE_NUDGE);
    expect(iconInk).toBe(24.5);
  });

  it('moves the hide-sidebar button with the same edge and keeps the 44 pt targets', () => {
    render(<ConnHeader name="Local" host="host.sock" onCollapse={() => {}} />);
    const hide = screen.getByLabelText('Hide sidebar');
    expect(styleOf(hide.parentElement).paddingRight).toBe(CONN_EDGE_NUDGE);
    expect(Number(hide.getAttribute('data-hitslop'))).toBe(tapSlop(CHROME_BTN));
  });
});

describe('ConnHeader status colour', () => {
  it('keeps orange for a rate limit and greys a connection that is only connecting', () => {
    const dot = (status) => {
      const html = render(<ConnHeader name="casa" host="h" status={status} onConnPress={() => {}} />).container.innerHTML;
      cleanup();
      return html.includes('#ff0&quot;') || html.includes('#ff0"') ? 'orange' : 'grey';
    };
    expect(['probing', 'unknown', 'rate-limited'].map(dot)).toEqual(['grey', 'grey', 'orange']);
  });
});
