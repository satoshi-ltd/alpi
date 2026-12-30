import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  pathname: '/wg/alpha',
  canGoBack: vi.fn(() => true),
  flatStyle: (style) => Object.assign({}, ...[style].flat(Infinity).filter(Boolean)),
  compact: false,
  reduceMotion: false,
}));

vi.mock('../../hooks/useCompactHeader', async (orig) => ({ ...(await orig()), useCompactHeader: (scale) => { h.scale = scale; return h.compact; } }));
vi.mock('../../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduceMotion }));
vi.mock('../handoff/HandoffSlot', () => ({ HandoffSlot: ({ children, track }) => { h.track = track; return children; } }));

vi.mock('expo-router', () => ({
  usePathname: () => h.pathname,
  useRouter: () => ({ canGoBack: h.canGoBack }),
}));

vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, onLayout, onAccessibilityEscape, ...p }) =>
    React.createElement(
      'div',
      {
        ...p,
        onKeyDown: onAccessibilityEscape ? (e) => e.key === 'Escape' && onAccessibilityEscape() : undefined,
        ...(onLayout ? { onCopy: () => onLayout({ nativeEvent: { layout: { width: 120 } } }) } : {}),
        ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}),
        'data-style': JSON.stringify(h.flatStyle(style)),
      },
      children,
    );
  const Text = ({ children, style, numberOfLines, ...p }) =>
    React.createElement('span', { ...p, 'data-lines': numberOfLines, 'data-style': JSON.stringify(h.flatStyle(style)) }, children);
  const Pressable = ({ children, onPress, hitSlop, style, accessibilityLabel, accessibilityState, ...p }) => {
    const body = children instanceof Function ? children({ pressed: false }) : children;
    const resolved = style instanceof Function ? style({ pressed: false }) : style;
    return React.createElement(
      'button',
      {
        type: 'button',
        onClick: onPress,
        'aria-label': accessibilityLabel,
        'aria-expanded': accessibilityState?.expanded === undefined ? undefined : String(accessibilityState.expanded),
        'data-hitslop': hitSlop === undefined ? undefined : typeof hitSlop === 'object' ? JSON.stringify(hitSlop) : String(hitSlop),
        'data-style': JSON.stringify(h.flatStyle(resolved)),
        ...p,
      },
      body,
    );
  };
  const ScrollView = ({ children, horizontal, directionalLockEnabled, showsHorizontalScrollIndicator, style, contentContainerStyle, ...p }) =>
    React.createElement(
      'div',
      {
        ...p,
        'data-scroll': horizontal ? 'horizontal' : 'vertical',
        'data-locked': String(!!directionalLockEnabled),
        'data-indicator': String(showsHorizontalScrollIndicator !== false),
        'data-style': JSON.stringify(h.flatStyle(style)),
        'data-content-style': JSON.stringify(h.flatStyle(contentContainerStyle)),
      },
      children,
    );
  const Modal = ({ children, visible, onRequestClose }) => (visible ? React.createElement('div', {
    'data-modal': 'open', onKeyDown: (e) => e.target === e.currentTarget && onRequestClose(),
  }, children) : null);
  return { View, Text, Pressable, ScrollView, Modal, useWindowDimensions: () => h.window };
});

vi.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => h.insets }));

vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999',
      bg: '#fff', fill: '#f2f2f2', bgElev: '#fafafa', line: '#eee', line2: '#ddd', selected: '#eee', pressed: '#e0e0e0', accent: '#c90', warning: '#e08a3c', danger: '#c14545',
    },
    fonts: {
      sans: { regular: 'r', medium: 'm', semibold: 's' },
      mono: 'mono',
      monoMedium: 'monoMedium',
    },
    fontSizes: h.fontSizes ?? { xs: 12, sm: 14, md: 15, lg: 16, xl: 20, display: 28 },
    textScale: 1.15,
    shadow: { popover: { shadowOpacity: 0.1 } },
  }),
}));

vi.mock('../../components/Fold', () => ({ Fold: ({ shape, color, size, state, phase, active }) => React.createElement('span', { 'data-shape': shape ?? 'diamond', 'data-color': color, 'data-size': size, 'data-state': state ?? '', 'data-phase': phase ? phase.join('/') : '', 'data-active': active ?? '' }) }));
vi.mock('../../components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', {}, name) }));

import { PaneContext } from '../../nav/PaneContext';
import { BACK_BLEED, BACK_INK_INSET, CHROME_BTN, PANE_PAD_X, TOGGLE_BLEED, tapSlop } from '../../lib/panes';
import { fonts, iconSizes, mobile, motion, radii, space } from '../../theme/tokens';
import { MARK_SIZES } from '../../../../common/agentMarks.mjs';
import { nameTone } from '../../../../common/name.mjs';
import { CAPSULE_MAX_W, ChatHeader, HEADER_FADE, HERO_GAP, HERO_MARK, headerMenuActions, PILL_H, ROW_MARK } from './ChatHeader';
import { A11Y_TEXT, compactHeader } from '../../hooks/useCompactHeader';
import { MAX_TEXT_SCALE, scaleFontSizes } from '../../theme/textScale';
import { spaceMicro } from '../../../../common/tokens.mjs';

function inTwoPane(node) {
  return render(<PaneContext.Provider value={{ twoPane: true, side: 'detail' }}>{node}</PaneContext.Provider>);
}

function headerStyle(container) {
  return JSON.parse(container.firstChild.getAttribute('data-style'));
}

function styleOf(el) {
  return JSON.parse(el.getAttribute('data-style'));
}

function labels(actions) {
  return actions.filter((a) => !a.divider).map((a) => a.label);
}

beforeEach(() => {
  h.window = { width: 390, height: 800 };
  h.insets = { top: 0, bottom: 0, left: 0, right: 0 };
  h.fontSizes = null;
  h.compact = false;
  h.reduceMotion = false;
  h.pathname = '/wg/alpha';
  h.canGoBack.mockClear().mockReturnValue(true);
});

describe('ChatHeader profile fold', () => {
  it('leads the phone header with the profile fold at list size in the accent, and keeps header size under two panes', () => {
    const { container } = render(<ChatHeader kind="profile" accent="#3899e2" shape="shield" title="@doc" />);
    const fold = container.querySelector('[data-shape]');
    expect(fold.getAttribute('data-shape')).toBe('shield');
    expect(fold.getAttribute('data-color')).toBe('#3899e2');
    expect(HERO_MARK).toBe(MARK_SIZES.list);
    expect(fold.getAttribute('data-size')).toBe(String(MARK_SIZES.list));
    cleanup();
    const two = inTwoPane(<ChatHeader kind="profile" accent="#3899e2" shape="shield" title="@doc" />);
    expect(two.container.querySelector('[data-shape]').getAttribute('data-size')).toBe(String(MARK_SIZES.header));
  });

  it('draws the legacy diamond when the profile never chose a fold', () => {
    const { container } = render(<ChatHeader kind="profile" accent="#3899e2" title="@doc" />);
    expect(container.querySelector('[data-shape]').getAttribute('data-shape')).toBe('diamond');
  });

  it('draws the honeycomb in the hub colour for a workgroup, whatever fold the profile has', () => {
    const { container } = render(<ChatHeader kind="workgroup" shape="shield" accent="#6572e4" title="alpha" />);
    const fold = container.querySelector('[data-shape]');
    expect(fold.getAttribute('data-shape')).toBe('honeycomb');
    expect(fold.getAttribute('data-color')).toBe('#6572e4');
    expect(fold.getAttribute('data-state')).toBe('');
  });

  it('hands the run state and progress to the workgroup mark with the hub colour', () => {
    const { container } = render(<ChatHeader kind="workgroup" accent="#6572e4" title="alpha" mark={{ state: 'running', phase: [1, 3], owner: 'lingo' }} />);
    const fold = container.querySelector('[data-shape]');
    expect(fold.getAttribute('data-state')).toBe('running');
    expect(fold.getAttribute('data-phase')).toBe('1/3');
    expect(fold.getAttribute('data-color')).toBe('#6572e4');
  });

  it('lights the workgroup mark in the working profile colour when one is given, never a profile mark', () => {
    const wg = render(<ChatHeader kind="workgroup" accent="#6572e4" markColor="#3ec173" title="alpha" mark={{ state: 'running', phase: [1, 3], owner: 'lingo' }} />);
    expect(wg.container.querySelector('[data-shape]').getAttribute('data-color')).toBe('#3ec173');
    wg.unmount();
    const profile = render(<ChatHeader kind="profile" shape="heart" accent="#6572e4" markColor="#3ec173" title="doc" />);
    expect(profile.container.querySelector('[data-shape]').getAttribute('data-color')).toBe('#6572e4');
  });

  it('draws a paused mark as paused whatever state it is handed, and greys its name', () => {
    for (const kind of ['workgroup', 'profile']) {
      const { container } = render(<ChatHeader kind={kind} named accent="#6572e4" title="alpha" paused mark={{ state: 'working' }} />);
      expect(container.querySelector('[data-shape]').getAttribute('data-state')).toBe('paused');
      expect(styleOf(screen.getByText('alpha')).color).toBe('#666');
      cleanup();
    }
  });
});

describe('ChatHeader name title', () => {
  it('draws the phone name in the name face at the 16 pt read rung, toned against the pill it sits on', () => {
    render(<ChatHeader kind="profile" named accent="#3899e2" title="@doc" />);
    const name = styleOf(screen.getByText('@doc'));
    expect(name.fontFamily).toBe(fonts.name);
    expect(name.color).toBe(nameTone('#3899e2', '#f2f2f2'));
    expect(name.fontSize).toBe(16);
  });

  it('keeps the 20 pt title rung and the page-ground tone under two panes', () => {
    inTwoPane(<ChatHeader kind="profile" named accent="#3899e2" title="@doc" />);
    const name = styleOf(screen.getByText('@doc'));
    expect(name.color).toBe(nameTone('#3899e2', '#fff'));
    expect(name.fontSize).toBe(20);
  });

  it('draws a workgroup name in the name face in neutral ink, never the hub tone', () => {
    render(<ChatHeader kind="workgroup" named accent="#3899e2" title="alpha" />);
    const name = styleOf(screen.getByText('alpha'));
    expect(name.fontFamily).toBe(fonts.name);
    expect(name.color).toBe('#000');
  });

  it('keeps plain Geist for placeholder headers that are not named', () => {
    render(<ChatHeader kind="profile" accent="#666" title="@doc" meta="loading…" />);
    expect(styleOf(screen.getByText('@doc')).fontFamily).toBe('s');
  });

  it('keeps plain Geist when there is no accent', () => {
    render(<ChatHeader kind="workgroup" named title="#alpha" />);
    expect(styleOf(screen.getByText('#alpha')).fontFamily).toBe('s');
  });
});

describe('ChatHeader back chevron', () => {
  it('renders the chevron outside any pane provider', () => {
    render(<ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} />);
    expect(screen.getByText('back')).toBeTruthy();
    expect(screen.getByText('#alpha')).toBeTruthy();
  });

  it('drops the chevron at a pane root in two-pane mode', () => {
    inTwoPane(<ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} />);
    expect(screen.queryByText('back')).toBeNull();
    expect(screen.getByText('#alpha')).toBeTruthy();
  });

  it('keeps the chevron on a drilled screen in two-pane mode', () => {
    h.pathname = '/wg/alpha/settings';
    inTwoPane(<ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} />);
    expect(screen.getByText('back')).toBeTruthy();
  });

  it('keeps the chevron on a cold deep link with no history — useBack replaces its way out', () => {
    h.pathname = '/wg/alpha/settings';
    h.canGoBack.mockReturnValue(false);
    inTwoPane(<ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} />);
    expect(screen.getByText('back')).toBeTruthy();
    expect(h.canGoBack).not.toHaveBeenCalled();
  });

  it('fires onBack when the chevron is pressed on a phone', () => {
    const onBack = vi.fn();
    render(<ChatHeader kind="workgroup" title="#alpha" onBack={onBack} />);
    screen.getByText('back').parentElement.click();
    expect(onBack).toHaveBeenCalledTimes(1);
  });
});

describe('ChatHeader gutter', () => {
  it('keeps the pane edge on two panes and seats the phone discs 16 pt in, level with the mark row', () => {
    const two = inTwoPane(<ChatHeader kind="workgroup" title="#alpha" />);
    expect(headerStyle(two.container).paddingHorizontal).toBe(PANE_PAD_X);
    two.unmount();
    const { container } = render(<ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} onMore={() => {}} />);
    expect(headerStyle(container).paddingHorizontal).toBe(space.s6);
    const left = styleOf(container.querySelector('[testid="header-left"]'));
    const right = styleOf(container.querySelector('[testid="header-right"]'));
    expect(left.left).toBe(space.s6);
    expect(right.right).toBe(space.s6);
    expect(left.top).toBe(space.s1 + (HERO_MARK - CHROME_BTN) / 2);
    expect(right.top).toBe(left.top);
  });
});

describe('ChatHeader descenders', () => {
  it.each([
    ['two-pane', inTwoPane],
    ['the phone', render],
  ])('leaves the title room for a descender on %s — Android clips what web lets overflow', (_, mount) => {
    mount(<ChatHeader kind="profile" title="lingo" />);
    const style = JSON.parse(screen.getByText('lingo').getAttribute('data-style'));
    expect(style.lineHeight).toBeGreaterThan(style.fontSize);
  });
});

describe('ChatHeader title scale', () => {
  it('keeps the 20 pt title under two panes', () => {
    inTwoPane(<ChatHeader kind="workgroup" title="#alpha" />);
    expect(styleOf(screen.getByText('#alpha')).fontSize).toBe(20);
  });

  it('sets the phone title a rung lower, at 16 pt, centred under the mark', () => {
    const { container } = render(<ChatHeader kind="workgroup" title="#alpha" />);
    expect(styleOf(screen.getByText('#alpha')).fontSize).toBe(16);
    expect(headerStyle(container).alignItems).toBe('center');
  });
});

describe('ChatHeader phone anatomy', () => {
  const DETAILS = {
    model: 'deepseek-v4.1-flash',
    provider: 'OpenRouter',
    context: { value: '36K', tail: '/1.0M', pct: 0.04 },
    cost: { value: '$0.07', tail: '/$1.00', pct: 0.07 },
  };

  it('centres the mark and the name pill as one button, with Back in a disc and Sessions and More in one capsule', () => {
    const { container } = render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} onBack={() => {}} onPickSession={() => {}} onMore={() => {}} />);
    const centre = container.querySelector('[testid="header-centre"]');
    const left = container.querySelector('[testid="header-left"]');
    const right = container.querySelector('[testid="header-right"]');
    const hero = screen.getByLabelText('doc, profile details');
    expect(centre.contains(hero)).toBe(true);
    expect(centre.querySelector('[testid="hero-mark"] [data-size]').getAttribute('data-size')).toBe(String(HERO_MARK));
    expect(hero.contains(screen.getByText('doc'))).toBe(true);
    expect(left.contains(screen.getByLabelText('Back'))).toBe(true);
    expect(right.contains(screen.getByLabelText('Sessions'))).toBe(true);
    expect(right.contains(screen.getByLabelText('More'))).toBe(true);
    expect(right.querySelectorAll('[testid="header-disc"]')).toHaveLength(1);
    for (const disc of container.querySelectorAll('[testid="header-disc"]')) {
      expect(styleOf(disc).backgroundColor).toBe('#f2f2f2');
      expect(styleOf(disc).borderRadius).toBe(radii.pill);
    }
    expect(screen.queryByText('deepseek-v4.1-flash')).toBeNull();
  });

  it('keeps a header extra such as the read-aloud wave and the flag inside the name pill, out of the capsule', () => {
    const { container } = render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} flag={{ tone: 'warning', label: 'Context nearly full' }} right={<span data-testid="wave" />} onMore={() => {}} />);
    const pill = container.querySelector('[testid="header-pill"]');
    expect(pill.contains(screen.getByTestId('wave'))).toBe(true);
    expect(pill.contains(container.querySelector('[testid="header-flag"]'))).toBe(true);
    expect(container.querySelector('[testid="header-right"]').contains(screen.getByTestId('wave'))).toBe(false);
  });

  it('leaves the wave and the flag outside the details button, so a screen reader reaches them on their own', () => {
    const { container } = render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} flag={{ tone: 'warning', label: 'Context nearly full' }} right={<button type="button" aria-label="Silence read-aloud" />} />);
    const hero = screen.getByLabelText('doc, profile details');
    expect(hero.contains(screen.getByLabelText('Silence read-aloud'))).toBe(false);
    expect(hero.contains(container.querySelector('[testid="header-flag"]'))).toBe(false);
    expect(hero.querySelector('button')).toBeNull();
  });

  it('opens the details from the mark as well, which stays out of the accessibility tree as a second button', () => {
    const { container } = render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} />);
    const mark = container.querySelector('[testid="hero-mark"]');
    expect(mark.getAttribute('aria-label')).toBeNull();
    expect(mark.getAttribute('importantforaccessibility')).toBe('no-hide-descendants');
    fireEvent.click(mark);
    expect(document.querySelector('[data-modal="open"]')).toBeTruthy();
  });

  it('gives the 32 pt name button 44 pt of touch and caps the capsule beside the mark, so a wide tasks button never covers it', () => {
    const { container } = render(<ChatHeader kind="workgroup" named title="alpha" details={{ members: 3 }} tasks={<span />} onMore={() => {}} />);
    const slop = JSON.parse(screen.getByLabelText('alpha, workgroup details').getAttribute('data-hitslop'));
    expect(PILL_H + slop.top + slop.bottom).toBe(CHROME_BTN);
    expect(styleOf(container.querySelector('[testid="header-right"]')).maxWidth).toBe(CAPSULE_MAX_W);
    const slot = styleOf(container.querySelector('[testid="header-tasks"]'));
    expect(slot.flexShrink).toBe(1);
    expect(slot.minWidth).toBe(0);
    expect(container.querySelector('[testid="header-right"]').lastChild.lastChild.contains(screen.getByLabelText('More'))).toBe(true);
    expect(parseFloat(CAPSULE_MAX_W) / 100 * 320).toBeLessThanOrEqual((320 - HERO_MARK) / 2 - space.s6);
  });

  it('draws the name pill 32 pt tall on the composer fill with a pill radius, and opens nothing until tapped', () => {
    const { container } = render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} />);
    const pill = styleOf(container.querySelector('[testid="header-pill"]'));
    expect(PILL_H).toBe(32);
    expect(pill.minHeight).toBe(PILL_H);
    expect(pill.borderRadius).toBe(radii.pill);
    expect(pill.backgroundColor).toBe('#f2f2f2');
    expect(container.querySelectorAll('[data-modal]')).toHaveLength(0);
  });

  it('seats the tasks button in the capsule before More on a workgroup, and opens hub, members, status and budget', () => {
    const wgDetails = { hub: 'mira', hubMark: <span data-testid="hub-mark" />, members: 7, status: 'running · #qa', budget: { value: '$0.16', tail: '/$5.00', pct: 0.03 } };
    const { container } = render(<ChatHeader kind="workgroup" named accent="#6572e4" title="alpha" details={wgDetails} meta={<span data-meta="hub">hub</span>} tasks={<span data-testid="tasks" />} onMore={() => {}} />);
    const right = container.querySelector('[testid="header-right"]');
    expect(right.contains(screen.getByTestId('tasks'))).toBe(true);
    expect(document.querySelector('[data-meta]')).toBeNull();
    fireEvent.click(screen.getByLabelText('alpha, workgroup details'));
    for (const label of ['Hub', 'Members', 'Status', 'Budget']) expect(screen.getByText(label)).toBeTruthy();
    expect(screen.getByText('@mira')).toBeTruthy();
    expect(screen.getByText('7')).toBeTruthy();
    expect(screen.getByText('running · #qa')).toBeTruthy();
    expect(screen.getByTestId('hub-mark')).toBeTruthy();
    expect(screen.getByLabelText('Workgroup budget')).toBeTruthy();
    expect(styleOf(screen.getByLabelText('Workgroup budget')).flex).toBe(1);
    expect(screen.queryByText('Model')).toBeNull();
  });

  it('keeps the tasks button beside the actions under two panes', () => {
    inTwoPane(<ChatHeader kind="workgroup" title="alpha" tasks={<span data-testid="tasks" />} onMore={() => {}} />);
    expect(screen.getByTestId('tasks')).toBeTruthy();
  });

  it('shows the meta word under a plain pill when there are no details to open', () => {
    render(<ChatHeader kind="profile" title="@doc" meta="not paired" onBack={() => {}} />);
    expect(screen.getByText('not paired')).toBeTruthy();
    expect(screen.queryByLabelText('@doc, profile details')).toBeNull();
  });

  it('opens the details popover on a chip tap and closes it from the backdrop or Back', () => {
    render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} />);
    const chip = screen.getByLabelText('doc, profile details');
    expect(chip.getAttribute('aria-expanded')).toBe('false');
    fireEvent.click(chip);
    expect(document.querySelector('[data-modal="open"]')).toBeTruthy();
    expect(chip.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByText('Model')).toBeTruthy();
    expect(screen.getByText('deepseek-v4.1-flash')).toBeTruthy();
    expect(screen.getByText('Provider')).toBeTruthy();
    expect(document.querySelector('[testid="details-provider"]').textContent).toBe('OpenRouter');
    expect(screen.getByText('Context')).toBeTruthy();
    expect(screen.getByText('Cost today')).toBeTruthy();
    expect(screen.getByLabelText('Context window')).toBeTruthy();
    fireEvent.click(document.querySelector('[testid="details-backdrop"]'));
    expect(document.querySelector('[data-modal="open"]')).toBeNull();
    fireEvent.click(chip);
    fireEvent.keyDown(document.querySelector('[data-modal="open"]'));
    expect(document.querySelector('[data-modal="open"]')).toBeNull();
  });

  it('dismisses the popover with the accessibility escape gesture from the details', () => {
    render(<ChatHeader kind="profile" title="doc" details={DETAILS} />);
    const chip = screen.getByLabelText('doc, profile details');
    fireEvent.click(chip);
    fireEvent.keyDown(screen.getByText('Cost today'), { key: 'Escape' });
    expect(chip.getAttribute('aria-expanded')).toBe('false');
    expect(screen.queryByLabelText('doc details')).toBeNull();
  });

  it('omits the rows the profile has no data for', () => {
    render(<ChatHeader kind="profile" named accent="#3899e2" title="doc" details={{ model: 'm', provider: null, context: null, cost: null }} />);
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    expect(screen.queryByText('Context')).toBeNull();
    expect(screen.queryByText('Cost today')).toBeNull();
    expect(screen.queryByText('Provider')).toBeNull();
  });

  it.each([[320, 1], [390, MAX_TEXT_SCALE]])('wraps full names and gives each meter the row below its label at %i pt', (width, scale) => {
    h.window = { width, height: 640 };
    h.fontSizes = scaleFontSizes(scale);
    const model = 'studio-archive-instruct-32b-q4_k_m-2026-09-10';
    const details = { ...DETAILS, model, cost: { value: '$82.15', tail: '/$100.00', pct: 0.8215 } };
    render(<ChatHeader kind="profile" title="doc" details={details} />);
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    expect(screen.getByText(model).hasAttribute('data-lines')).toBe(false);
    expect(screen.getByText('OpenRouter').hasAttribute('data-lines')).toBe(false);
    for (const label of ['Model', 'Context', 'Cost today']) {
      expect(styleOf(screen.getByText(label).parentElement).flexDirection).not.toBe('row');
    }
    for (const label of ['Context window', 'Daily budget']) {
      expect(styleOf(screen.getByLabelText(label)).flex).toBe(1);
    }
    expect(screen.getByText('$82.15').textContent).toBe('$82.15/$100.00');
    expect(screen.getByText('82%')).toBeTruthy();
  });

  it('lets the last meter scroll into view inside the safe area after rotation', () => {
    const header = <ChatHeader kind="profile" title="doc" details={DETAILS} />;
    const { rerender } = render(header);
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    h.window = { width: 480, height: 260 };
    h.insets = { left: 64, right: 52, top: 20, bottom: 32 };
    rerender(React.cloneElement(header));
    const box = styleOf(screen.getByLabelText('doc details'));
    expect(box.left).toBeGreaterThan(h.insets.left);
    expect(box.left + box.width).toBeLessThan(h.window.width - h.insets.right);
    expect(box.top).toBeGreaterThan(h.insets.top);
    expect(box.top + box.maxHeight).toBeLessThan(h.window.height - h.insets.bottom);
    expect(screen.getByLabelText('Daily budget').closest('[data-scroll="vertical"]')).toBeTruthy();
  });

  it('lets the provider move below its label when large system text fills the row', () => {
    h.window = { width: 296, height: 640, fontScale: 3.1 };
    h.fontSizes = scaleFontSizes(MAX_TEXT_SCALE);
    const provider = 'a-very-long-provider-name-in-the-gateway.example.io';
    render(<ChatHeader kind="profile" title="doc" details={{ ...DETAILS, provider }} />);
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    const value = screen.getByText(provider);
    expect(styleOf(value.parentElement).flexWrap).toBe('wrap');
    expect(value.hasAttribute('data-lines')).toBe(false);
  });

  it('keeps the meters off the phone header', () => {
    render(<ChatHeader kind="profile" title="doc" details={DETAILS} meta={<span data-meta="context">20K</span>} />);
    expect(document.querySelector('[data-meta]')).toBeNull();
  });

  it('fades the stream under the header over 16 pt instead of a rule, short of the banners below', () => {
    const { container } = render(<ChatHeader kind="profile" title="doc" />);
    const styles = [...container.querySelectorAll('div')].map(styleOf);
    expect(styles.some((st) => st.borderBottomWidth)).toBe(false);
    expect(HEADER_FADE).toBe(16);
    expect(styles.some((st) => st.position === 'absolute' && st.top === '100%' && st.height === HEADER_FADE)).toBe(true);
  });
});

describe('ChatHeader box', () => {
  it('draws every phone control as a 44 pt circle, the touch target itself', () => {
    render(<ChatHeader kind="profile" title="doc" onBack={() => {}} onPickSession={() => {}} onMore={() => {}} />);
    for (const label of ['Back', 'Sessions', 'More']) {
      const style = styleOf(screen.getByLabelText(label));
      expect(style.height).toBe(mobile.tap);
      expect(style.borderRadius).toBe(999);
    }
  });
});

describe('ChatHeader seam', () => {
  it.each([['two panes', true], ['the phone', false]])('ends on its seam with no accent stripe in %s', (_, two) => {
    const header = <ChatHeader kind="workgroup" title="#alpha" accent="#abc123" />;
    const { container } = two ? inTwoPane(header) : render(header);
    const stripe = [...container.querySelectorAll('div')]
      .map(styleOf)
      .find((s) => s.position === 'absolute' && s.backgroundColor === '#abc123');
    expect(stripe).toBeUndefined();
  });

  it('seats the session and more controls on the title line, so the meta strip keeps the full width', () => {
    const { container } = inTwoPane(
      <ChatHeader kind="profile" title="etxea" onPickSession={() => {}} onMore={() => {}} />,
    );
    const title = screen.getByText('etxea');
    const clock = screen.getByLabelText('Sessions');
    expect(title.parentElement.parentElement.contains(clock)).toBe(true);
    expect(styleOf(container.firstChild).alignItems).toBe('flex-start');
  });
});

describe('ChatHeader session trigger', () => {
  it('keeps the same icon-only trigger under two panes, never a labelled control', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" onPickSession={() => {}} />);
    expect(screen.getByText('history')).toBeTruthy();
    expect(screen.queryByText('Sessions')).toBeNull();
    expect(screen.getByLabelText('Sessions')).toBeTruthy();
  });

  it('keeps the icon-only trigger on the phone', () => {
    render(<ChatHeader kind="profile" title="doc" onPickSession={() => {}} />);
    expect(screen.queryByText('Sessions')).toBeNull();
    expect(screen.getByText('history')).toBeTruthy();
    expect(screen.getByLabelText('Sessions')).toBeTruthy();
  });

  it('fires onPickSession from either trigger', () => {
    const onPickSession = vi.fn();
    const phone = render(<ChatHeader kind="profile" title="doc" onPickSession={onPickSession} />);
    screen.getByLabelText('Sessions').click();
    phone.unmount();
    inTwoPane(<ChatHeader kind="profile" title="doc" onPickSession={onPickSession} />);
    screen.getByLabelText('Sessions').click();
    expect(onPickSession).toHaveBeenCalledTimes(2);
  });
});

describe('ChatHeader failed jobs', () => {
  it('marks the menu button and says how many jobs failed', () => {
    render(<ChatHeader kind="profile" title="doc" onMore={() => {}} failedJobs={2} />);
    expect(screen.getByLabelText('More, 2 jobs failed')).toBeTruthy();
    expect(document.querySelector('[testid="failed-jobs-dot"]')).toBeTruthy();
    cleanup();
    render(<ChatHeader kind="profile" title="doc" onMore={() => {}} failedJobs={1} />);
    expect(screen.getByLabelText('More, 1 job failed')).toBeTruthy();
  });

  it('hands the menu the trigger rect so a fold can anchor its popover there', () => {
    HTMLElement.prototype.measureInWindow = (cb) => cb(796, 3, 44, 44);
    const onMore = vi.fn();
    render(<ChatHeader kind="profile" title="doc" onMore={onMore} />);
    fireEvent.click(screen.getByLabelText('More'));
    delete HTMLElement.prototype.measureInWindow;
    expect(onMore).toHaveBeenCalledWith({ x: 796, y: 3, width: 44, height: 44 });
  });

  it('still opens the menu, without a rect, where the trigger cannot be measured', () => {
    const onMore = vi.fn();
    render(<ChatHeader kind="profile" title="doc" onMore={onMore} />);
    fireEvent.click(screen.getByLabelText('More'));
    expect(onMore).toHaveBeenCalledWith(null);
  });

  it('draws neither the dot nor the count while no job failed', () => {
    render(<ChatHeader kind="profile" title="doc" onMore={() => {}} />);
    expect(screen.getByLabelText('More')).toBeTruthy();
    expect(document.querySelector('[testid="failed-jobs-dot"]')).toBeNull();
  });

  it('keeps the Sessions button on its own icon, apart from the Schedule item', () => {
    const schedule = headerMenuActions({ onOpenSchedule: () => {} }).find((a) => a.id === 'schedule');
    expect(schedule.icon.props.name).toBe('clock');
    render(<ChatHeader kind="profile" title="doc" onPickSession={() => {}} />);
    expect(screen.getByLabelText('Sessions').textContent).toBe('history');
  });
});

describe('ChatHeader button size', () => {
  const slopped = (label) => {
    const el = screen.getByLabelText(label);
    const style = styleOf(el);
    const slop = Number(el.getAttribute('data-hitslop'));
    return { style, slop };
  };

  it('draws every header control at the chrome size with 44pt of touch around it', () => {
    render(
      <ChatHeader kind="profile" title="doc" onBack={() => {}} onPickSession={() => {}} onMore={() => {}} />,
    );
    for (const label of ['Back', 'Sessions', 'More']) {
      const { style, slop } = slopped(label);
      expect(style.width).toBe(CHROME_BTN);
      expect(style.height).toBe(CHROME_BTN);
      expect(slop).toBe(tapSlop(CHROME_BTN));
      expect(style.height + slop * 2).toBeGreaterThanOrEqual(mobile.tap);
    }
  });

  it('keeps the two-pane controls on the very same box', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" onPickSession={() => {}} onMore={() => {}} />);
    for (const label of ['Sessions', 'More']) {
      const { style, slop } = slopped(label);
      expect(style.height).toBe(CHROME_BTN);
      expect(style.height + slop * 2).toBeGreaterThanOrEqual(mobile.tap);
    }
  });
});

describe('ChatHeader meta row', () => {
  const meta = (
    <>
      <span data-meta="model">deepseek-v4-flash-0731</span>
      <span data-meta="context">20K/200K</span>
      <span data-meta="cost">$0.50/$2.00</span>
    </>
  );

  function scroller() {
    return document.querySelector('[data-scroll]');
  }

  it('scrolls the meters horizontally with no visible indicator', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" meta={meta} />);
    expect(scroller().getAttribute('data-scroll')).toBe('horizontal');
    expect(scroller().getAttribute('data-indicator')).toBe('false');
    expect(scroller().querySelectorAll('[data-meta]').length).toBe(3);
  });

  it('locks the pan to one axis so the transcript keeps its vertical scroll', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" meta={meta} />);
    expect(scroller().getAttribute('data-locked')).toBe('true');
  });

  it('neither stretches nor centres when the meters are narrower than the pane', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" meta={meta} />);
    const outer = JSON.parse(scroller().getAttribute('data-style'));
    const content = JSON.parse(scroller().getAttribute('data-content-style'));
    expect(outer.flexGrow).toBe(0);
    expect(content.flexGrow).toBeUndefined();
    expect(content.justifyContent).toBeUndefined();
    expect(content.flexDirection).toBe('row');
    expect(content.gap).toBe(space.s6);
  });

  it('rules between the meters on two panes only, like the desktop meta row', () => {
    inTwoPane(<ChatHeader kind="profile" title="doc" meta={meta} />);
    expect(scroller().querySelectorAll('[data-meta]').length).toBe(3);
    expect(scroller().querySelectorAll('[testid="meta-sep"]').length).toBe(2);
    cleanup();
    render(<ChatHeader kind="profile" title="doc" meta={meta} />);
    expect(scroller()).toBeNull();
    expect(document.querySelectorAll('[testid="meta-sep"]').length).toBe(0);
  });

  it('leaves a plain string meta unscrolled', () => {
    render(<ChatHeader kind="profile" title="doc" meta="profile · not found" />);
    expect(scroller()).toBeNull();
    expect(screen.getByText('profile · not found')).toBeTruthy();
  });

  it('keeps Sessions and the menu on the phone, beside a meta row that does not scroll', () => {
    const onPickSession = vi.fn();
    const onMore = vi.fn();
    render(
      <ChatHeader kind="profile" title="doc" meta={meta} onPickSession={onPickSession} onMore={onMore} />,
    );
    expect(scroller()).toBeNull();
    screen.getByLabelText('Sessions').click();
    screen.getByLabelText('More').click();
    expect(onPickSession).toHaveBeenCalledTimes(1);
    expect(onMore).toHaveBeenCalledTimes(1);
  });

  it('keeps Sessions and the menu out of the scroller under two panes', () => {
    const onPickSession = vi.fn();
    const onMore = vi.fn();
    inTwoPane(
      <ChatHeader kind="profile" title="doc" meta={meta} onPickSession={onPickSession} onMore={onMore} />,
    );
    expect(scroller().querySelector('[aria-label="Sessions"]')).toBeNull();
    expect(scroller().querySelector('[aria-label="More"]')).toBeNull();
    screen.getByLabelText('Sessions').click();
    screen.getByLabelText('More').click();
    expect(onPickSession).toHaveBeenCalledTimes(1);
    expect(onMore).toHaveBeenCalledTimes(1);
  });

  it('lets the controls keep their width while the meters take the rest', () => {
    const { container } = inTwoPane(
      <ChatHeader kind="profile" title="doc" meta={meta} onPickSession={() => {}} onMore={() => {}} />,
    );
    const actions = [...container.querySelectorAll('div')]
      .find((el) => el.querySelector('[aria-label="More"]') && styleOf(el).flexShrink === 0);
    expect(actions).toBeTruthy();
    expect(actions.querySelector('[data-scroll]')).toBeNull();
  });
});

describe('headerMenuActions failed jobs', () => {
  const schedule = (props) => headerMenuActions({ onOpenSchedule: () => {}, ...props }).find((a) => a.id === 'schedule');

  it('says how many failed in the danger tone and puts a badge on the icon', () => {
    const item = schedule({ failedJobs: 3 });
    expect(item.detail).toBe('3 failed');
    expect(item.detailDanger).toBe(true);
    expect(item.badge).toBe(true);
  });

  it('says nothing while no job failed', () => {
    const item = schedule({ failedJobs: 0 });
    expect(item.detail).toBeUndefined();
    expect(item.badge).toBeUndefined();
    expect(schedule({}).detail).toBeUndefined();
  });
});

describe('headerMenuActions', () => {
  const ALL = {
    onOpenSettings: vi.fn(),
    onTogglePause: vi.fn(),
    onToggleAutoRead: vi.fn(),
    onOpenSkills: vi.fn(),
    onOpenMemory: vi.fn(),
    onOpenTools: vi.fn(),
    onOpenSchedule: vi.fn(),
    onRefresh: vi.fn(),
  };

  it('builds the eight desktop entries in order', () => {
    expect(labels(headerMenuActions(ALL))).toEqual([
      'Profile settings',
      'Pause profile',
      'Auto-read replies',
      'Skills',
      'Memory',
      'Tools',
      'Schedule',
      'Refresh thread',
    ]);
  });

  it('carries no keyboard-shortcut hints', () => {
    const serialized = JSON.stringify(headerMenuActions(ALL).map((a) => a.label ?? ''));
    expect(serialized).not.toMatch(/⌘|⇧|Kbd|kbd/);
  });

  it('separates the brain group and the refresh tail', () => {
    const shape = headerMenuActions(ALL).map((a) => (a.divider ? '—' : a.id));
    expect(shape).toEqual([
      'settings', 'pause', 'auto-read',
      '—', 'skills', 'memory', 'tools', 'schedule',
      '—', 'refresh',
    ]);
  });

  it('offers Resume with a play glyph once paused', () => {
    const paused = headerMenuActions({ ...ALL, paused: true });
    const entry = paused.find((a) => a.id === 'pause');
    expect(entry.label).toBe('Resume profile');
    expect(entry.icon.props.name).toBe('play');
    expect(labels(paused)).toContain('Resume profile');
  });

  it('offers Pause with a pause glyph while running', () => {
    const entry = headerMenuActions(ALL).find((a) => a.id === 'pause');
    expect(entry.label).toBe('Pause profile');
    expect(entry.icon.props.name).toBe('pause');
  });

  it('offers auto-read as a switch that carries its state', () => {
    const on = headerMenuActions({ ...ALL, autoRead: true }).find((a) => a.id === 'auto-read');
    const off = headerMenuActions({ ...ALL, autoRead: false }).find((a) => a.id === 'auto-read');
    expect([on.kind, on.value, off.value]).toEqual(['switch', true, false]);
    expect(on.onValueChange).toBe(ALL.onToggleAutoRead);
  });

  it('names the workgroup noun and drops the brain group', () => {
    const actions = headerMenuActions({
      noun: 'workgroup',
      paused: true,
      onOpenSettings: ALL.onOpenSettings,
      onTogglePause: ALL.onTogglePause,
      onToggleAutoRead: ALL.onToggleAutoRead,
      onRefresh: ALL.onRefresh,
    });
    expect(labels(actions)).toEqual([
      'Workgroup settings',
      'Resume workgroup',
      'Auto-read replies',
      'Refresh thread',
    ]);
  });

  it('never opens with a divider when the head group is gone', () => {
    const actions = headerMenuActions({ onRefresh: ALL.onRefresh });
    expect(actions.map((a) => a.id)).toEqual(['refresh']);
  });

  it('wires each entry to the handler it was given', () => {
    const actions = headerMenuActions(ALL);
    for (const a of actions.filter((x) => !x.divider)) (a.onPress ?? (() => a.onValueChange(true)))();
    for (const fn of Object.values(ALL)) expect(fn).toHaveBeenCalledTimes(1);
  });
});

describe('ChatHeader back control geometry', () => {
  it('pulls the glyph box flush to the header padding on two panes, level with the screen header back control', () => {
    h.pathname = '/wg/alpha/deep';
    render(<PaneContext.Provider value={{ twoPane: true, sidebarOpen: true, side: 'detail' }}><ChatHeader kind="workgroup" title="#alpha" onBack={() => {}} /></PaneContext.Provider>);
    const style = styleOf(screen.getByText('back').closest('button'));
    expect(style.width).toBe(CHROME_BTN);
    expect(style.marginLeft).toBe(-(BACK_BLEED + BACK_INK_INSET));
    expect(style.marginRight).toBe(BACK_INK_INSET);
  });
});

describe('ChatHeader two-pane show-sidebar button', () => {
  it('pads 16 and bleeds the button 10 so the icon starts at x = 16, level with the screen header', () => {
    const { container } = render(
      <PaneContext.Provider value={{ twoPane: true, sidebarOpen: false, toggleSidebar() {}, side: 'detail' }}>
        <ChatHeader kind="workgroup" title="#alpha" />
      </PaneContext.Provider>,
    );
    const wrap = screen.getByLabelText('Show sidebar').parentElement;
    const margin = styleOf(wrap).marginLeft;
    expect(headerStyle(container).paddingHorizontal).toBe(PANE_PAD_X);
    expect(margin).toBe(-TOGGLE_BLEED);
    expect(headerStyle(container).paddingHorizontal + margin + (CHROME_BTN - iconSizes.md) / 2).toBe(16);
  });
});

describe('ChatHeader flag', () => {
  it('draws a passive flag beside the name on the phone and in two panes, spoken by its label', () => {
    for (const mount of [(n) => render(n), inTwoPane]) {
      const { container } = mount(<ChatHeader kind="profile" accent="#3899e2" named title="doc" flag={{ label: 'Context 85% full', tone: 'warning' }} />);
      const flag = document.querySelector('[testid="header-flag"]');
      expect(flag.getAttribute('aria-label')).toBe('Context 85% full');
      expect(styleOf(flag).backgroundColor).toBe('#e08a3c');
      expect(flag.previousElementSibling.textContent).toBe('doc');
      cleanup();
      expect(container.querySelector('[testid="header-flag"]')).toBeNull();
    }
    render(<ChatHeader kind="profile" accent="#3899e2" named title="doc" />);
    expect(document.querySelector('[testid="header-flag"]')).toBeNull();
  });
});

describe('profile details sheet width', () => {
  it('is 360 pt where the screen allows it, and keeps its edges on the narrowest phones', async () => {
    const { DETAILS_W, detailsPosition } = await import('./ProfileDetails');
    expect(DETAILS_W).toBe(360);
    const anchor = { x: 0, y: 40, width: 120, height: 32 };
    expect(detailsPosition(anchor, { width: 430, height: 900 }, h.insets).width).toBe(360);
    const narrow = detailsPosition(anchor, { width: 320, height: 568 }, h.insets);
    expect(narrow.top).toBe(80);
    expect(narrow.width).toBeLessThan(320);
    expect(narrow.left).toBeGreaterThan(0);
    expect(narrow.left + narrow.width).toBeLessThan(320);
  });

  it('keeps a stale anchor from pushing the scroll area off a short window', async () => {
    const { detailsPosition } = await import('./ProfileDetails');
    const box = detailsPosition({ x: 800, y: 388, width: 90, height: 44 }, { width: 390, height: 244 }, h.insets);
    expect(box.maxHeight).toBeGreaterThanOrEqual(2 * mobile.tap);
    expect(box.top + box.maxHeight).toBeLessThan(244);
    expect(box.left + box.width).toBeLessThan(390);
  });
});

describe('ChatHeader fits its space', () => {
  const DETAILS = { model: 'deepseek-v4.1-flash' };
  const header = () => <ChatHeader kind="profile" named accent="#3899e2" title="doc" details={DETAILS} onBack={() => {}} onPickSession={() => {}} onMore={() => {}} />;

  it('stacks a list-size mark two points above the pill and keeps four points below at rest', () => {
    const { container } = render(header());
    expect(HERO_GAP).toBe(spaceMicro.tight);
    expect(styleOf(screen.getByLabelText('doc, profile details').parentElement.parentElement).gap).toBe(spaceMicro.tight);
    expect(headerStyle(container).paddingTop).toBe(space.s1);
    expect(headerStyle(container).paddingBottom).toBe(space.s1);
    expect(styleOf(container.querySelector('[testid="header-pill"]')).minHeight).toBe(PILL_H);
    expect(container.querySelector('[testid="hero-mark"] [data-size]').getAttribute('data-size')).toBe(String(MARK_SIZES.list));
  });

  it('condenses into one 44 pt row with the mark inside the pill, level with the discs', () => {
    h.compact = true;
    const { container } = render(header());
    const pill = container.querySelector('[testid="header-pill"]');
    const hero = screen.getByLabelText('doc, profile details');
    expect(ROW_MARK).toBe(MARK_SIZES.header);
    expect(styleOf(pill).minHeight).toBe(CHROME_BTN);
    expect(pill.contains(container.querySelector('[testid="hero-mark"]'))).toBe(true);
    expect(pill.querySelector('[data-size]').getAttribute('data-size')).toBe(String(ROW_MARK));
    expect(hero.getAttribute('aria-expanded')).toBe('false');
    expect(styleOf(hero).minHeight).toBe(CHROME_BTN);
    expect(JSON.parse(hero.getAttribute('data-hitslop')).top).toBe(0);
    expect(styleOf(container.querySelector('[testid="header-left"]')).top).toBe(space.s1);
    expect(styleOf(container.querySelector('[testid="header-right"]')).top).toBe(space.s1);
    const centre = styleOf(container.querySelector('[testid="header-centre"]'));
    expect(centre.marginLeft).toBe(CHROME_BTN + space.s2);
    expect(centre.marginRight).toBe(space.s2);
    fireEvent.click(hero);
    expect(hero.getAttribute('aria-expanded')).toBe('true');
  });

  it('keeps the mark a 44 pt target in both forms', () => {
    const rest = render(header());
    expect(rest.container.querySelector('[testid="hero-mark"]').getAttribute('data-hitslop')).toBe(String((CHROME_BTN - HERO_MARK) / 2));
    rest.unmount();
    h.compact = true;
    const row = render(header());
    expect(row.container.querySelector('[testid="hero-mark"]').getAttribute('data-hitslop')).toBe(String((CHROME_BTN - ROW_MARK) / 2));
  });

  it('hands the hero frame to the handoff slot, so a header that moves is measured again', () => {
    render(header());
    expect(h.track).toBeNull();
    fireEvent.copy(screen.getByLabelText('doc, profile details').parentElement.parentElement);
    expect(h.track).toBe('undefined:undefined:120:undefined');
  });

  it('keeps the two-pane row whatever the phone form would be', () => {
    h.compact = true;
    const { container } = inTwoPane(header());
    expect(container.querySelector('[testid="header-pill"]')).toBeNull();
    expect(container.querySelector('[data-size]').getAttribute('data-size')).toBe(String(MARK_SIZES.header));
  });

  it('animates only the change of form, and changes it at once under reduce motion', () => {
    vi.useFakeTimers();
    const view = render(header());
    expect(view.container.firstChild.getAttribute('data-layout')).toBeNull();
    h.compact = true;
    view.rerender(header());
    expect(view.container.firstChild.getAttribute('data-layout')).toBe('LinearTransition');
    act(() => vi.advanceTimersByTime(motion.duration.base * 2));
    expect(view.container.firstChild.getAttribute('data-layout')).toBeNull();
    view.unmount();
    h.compact = false;
    h.reduceMotion = true;
    const still = render(header());
    h.compact = true;
    still.rerender(header());
    expect(still.container.firstChild.getAttribute('data-layout')).toBeNull();
    vi.useRealTimers();
  });

  it('reads the app text size into the compact test, and forgets the capsule once it is gone', () => {
    h.compact = true;
    const view = render(<ChatHeader kind="workgroup" title="#alpha" details={{}} onMore={() => {}} />);
    expect(h.scale).toBe(1.15);
    fireEvent.copy(view.container.querySelector('[testid="header-right"]'));
    expect(styleOf(view.container.querySelector('[testid="header-centre"]')).marginRight).toBe(120 + space.s2);
    view.rerender(<ChatHeader kind="workgroup" title="#alpha" details={{}} />);
    expect(styleOf(view.container.querySelector('[testid="header-centre"]')).marginRight).toBe(space.s2);
  });

  it('gives the name the span between Back and the capsule, measured, in the compact row', () => {
    h.compact = true;
    const { container } = render(<ChatHeader kind="workgroup" title="#alpha" details={{}} onMore={() => {}} tasks={<span>7 of 8</span>} />);
    const right = container.querySelector('[testid="header-right"]');
    expect(styleOf(container.querySelector('[testid="header-centre"]')).marginLeft).toBe(space.s2);
    fireEvent.copy(right);
    expect(styleOf(container.querySelector('[testid="header-centre"]')).marginRight).toBe(120 + space.s2);
  });

  it.each([
    [{ keyboard: true, width: 390, height: 844, fontScale: 1 }, true],
    [{ keyboard: false, width: 844, height: 390, fontScale: 1 }, true],
    [{ keyboard: false, width: 390, height: 844, fontScale: A11Y_TEXT + 0.01 }, true],
    [{ keyboard: false, width: 390, height: 844, fontScale: A11Y_TEXT }, false],
    [{ keyboard: false, width: 390, height: 844, fontScale: 1 }, false],
    [{}, false],
  ])('condenses only while space is short: %o → %s', (input, expected) => {
    expect(compactHeader(input)).toBe(expected);
  });
});

it('floats above history without changing list bounds and keeps the working signal', () => {
  const head = (reading) => <ChatHeader kind="profile" title="alpi" floating reading={reading} mark={{ state: 'working' }} details={{}} onMore={() => {}} />;
  const { container, rerender } = render(head(false));
  const before = headerStyle(container);
  expect(before.backgroundColor).toBe('transparent');
  expect(before.marginBottom).toBe(-82);
  rerender(head(true));
  expect(headerStyle(container).marginBottom).toBe(before.marginBottom);
  expect(screen.getByLabelText('Working')).toBeTruthy();
  expect(screen.getByLabelText('alpi, profile details')).toBeTruthy();
  rerender(head(false));
  expect(screen.queryByLabelText('Working')).toBeNull();
});

it('reserves the name target alongside voice and prioritizes a warning over the working dot', () => {
  const { container } = render(<ChatHeader floating reading kind="profile" title="Studio" details={{}} onBack={() => {}}
    mark={{ state: 'working' }} flag={{ label: 'High usage', tone: 'warning' }} right={<button>Voice</button>}
    onMore={() => {}} onPickSession={() => {}} />);
  expect(screen.getByLabelText('High usage')).toBeTruthy();
  expect(screen.queryByLabelText('Working')).toBeNull();
  expect(styleOf(screen.getByLabelText('Studio, profile details'))).toMatchObject({ minWidth: 44, minHeight: 44 });
  expect(styleOf(container.querySelector('[testid="header-pill"]')).minHeight).toBe(44);
  expect(styleOf(container.querySelector('[testid="header-centre"]')).marginLeft).toBe(52);
});
