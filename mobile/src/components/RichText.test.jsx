import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

const h = vi.hoisted(() => ({
  insets: { top: 59, bottom: 34, left: 0, right: 0 },
  fontOf: (style) => [style].flat(Infinity).filter(Boolean).reduce((f, s) => s.fontFamily ?? f, null),
  uri: null,
}));

afterEach(() => {
  h.uri = null;
  cleanup();
});

vi.mock('react-native', () => {
  const View = ({ children, style, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, ...p }) =>
    React.createElement('span', { ...p, 'data-font': h.fontOf(style) }, children);
  const Pressable = ({ children, onPress, accessibilityLabel, accessibilityHint, style, ...p }) =>
    React.createElement(
      'button',
      {
        type: 'button',
        onClick: onPress,
        'aria-label': accessibilityLabel,
        'data-hint': accessibilityHint,
        'data-style': JSON.stringify([typeof style === 'function' ? style({ pressed: false }) : style].flat(Infinity).filter(Boolean).reduce((a, x) => ({ ...a, ...x }), {})),
      },
      children,
    );
  const Image = (p) => React.createElement('img', { alt: p.accessibilityLabel });
  Image.getSize = () => {};
  return {
    View,
    Text,
    Pressable,
    Image,
    ScrollView: ({ children, ...p }) => React.createElement('div', {}, children),
    Modal: ({ children, visible, supportedOrientations }) =>
      visible
        ? React.createElement('div', { 'data-orientations': (supportedOrientations ?? []).join(',') }, children)
        : null,
  };
});

vi.mock('react-native-safe-area-context', () => ({ useSafeAreaInsets: () => h.insets }));
vi.mock('./Chart', () => ({
  Chart: ({ spec, accent }) => React.createElement('figure', { 'data-chart': spec.type, 'data-accent': accent ?? '' }, spec.title),
}));

vi.mock('../theme/ThemeContext', async () => {
  const tokens = await import('../theme/tokens');
  return {
    useTheme: () => ({
      colors: { ink: '#000', ink2: '#333', ink3: '#666', line: '#ddd', hover: '#eee' },
      fonts: {
        sans: { regular: 'Geist_400Regular', semibold: 'Geist_600SemiBold' },
        mono: 'GeistMono_400Regular',
      },
      fontSizes: tokens.fontSizes,
    }),
  };
});

vi.mock('../lib/EndpointContext', () => ({ useEndpoint: () => ({ call: vi.fn(), endpoint: { id: 'c1' } }) }));
vi.mock('../hooks/useCachedImage', () => ({ useCachedImage: () => ({ uri: h.uri, err: null }) }));

import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { RichText } from './RichText';
import { STREAM_FADE_MS } from './StreamFade';

describe('RichText typography', () => {
  it('renders paragraphs, headings and list bullets in a theme font', () => {
    render(<RichText>{'# Title\n\n- first\n- second'}</RichText>);
    expect(screen.getByText('Title').closest('[data-font]').getAttribute('data-font')).toBe('Geist_600SemiBold');
    for (const bullet of screen.getAllByText('•')) {
      expect(bullet.getAttribute('data-font')).toBe('Geist_400Regular');
    }
  });

  it('renders a quote in a theme font', () => {
    render(<RichText>{'> quoted line'}</RichText>);
    expect(screen.getByText('quoted line').closest('[data-font]').getAttribute('data-font')).toBe('Geist_400Regular');
  });
});

describe('RichText image viewer', () => {
  it('lets the device rotate while the fullscreen image is open', () => {
    h.uri = 'file:///cache/room.png';
    const { container } = render(<RichText>{'![a room](/tmp/room.png "generated")'}</RichText>);
    expect(container.querySelector('[data-orientations]')).toBeNull();
    fireEvent.click(screen.getByRole('button'));
    expect(container.querySelector('[data-orientations]').getAttribute('data-orientations')).toBe(
      'portrait,landscape-left,landscape-right',
    );
  });
});

describe('RichText image viewer dismissal', () => {
  const openViewer = () => {
    h.uri = 'file:///cache/room.png';
    const view = render(<RichText>{'![a room](/tmp/room.png "generated")'}</RichText>);
    fireEvent.click(screen.getByRole('button'));
    return view;
  };

  it('offers the same labelled icon close as every sheet', () => {
    openViewer();
    const close = screen.getByRole('button', { name: 'Close' });
    expect(close).toBeTruthy();
    expect(close.getAttribute('data-hint')).toMatch(/backdrop/i);
  });

  it('shuts the viewer from the icon, not only from a backdrop tap nobody can see', () => {
    const { container } = openViewer();
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(container.querySelector('[data-orientations]')).toBeNull();
  });
});

describe('RichText — chart blocks', () => {
  const block = '```chart\n' + JSON.stringify({ type: 'bar', title: 'Chats by locale', x: ['es-ES', 'en-GB'], series: [{ values: [863, 509] }] }) + '\n```';

  it('draws a valid chart block with the accent it is given', () => {
    const { container } = render(<RichText accent="#2e7d4f">{`Locales.\n\n${block}`}</RichText>);
    const figure = container.querySelector('figure[data-chart="bar"]');
    expect(figure.getAttribute('data-accent')).toBe('#2e7d4f');
    expect(container.textContent).not.toContain('"series"');
  });

  it('keeps a broken chart block as code', () => {
    const { container } = render(<RichText>{'```chart\n{bad}\n```'}</RichText>);
    expect(container.querySelector('figure')).toBeNull();
    expect(container.textContent).toContain('{bad}');
  });
});

describe('RichText image lightbox close', () => {
  const openLightbox = () => {
    h.uri = 'file:///cache/room.png';
    const view = render(<RichText>{'![a room](/tmp/room.png "generated")'}</RichText>);
    fireEvent.click(screen.getByLabelText('a room'));
    return view;
  };

  it.each([59, 47, 0])('starts the 44 pt box 8 pt under a %i pt top inset and bleeds it off the 16 pt gutter like a sheet close', async (top) => {
    h.insets = { top, bottom: 0, left: 0, right: 0 };
    openLightbox();
    const close = screen.getByRole('button', { name: 'Close' });
    const style = JSON.parse(close.getAttribute('data-style'));
    expect(style.position).toBe('absolute');
    expect(style.height).toBe(44);
    expect(style.top + style.marginTop).toBe(top + 8);
    const { space } = await import('../theme/tokens');
    const { SHEET_CLOSE_BLEED } = await import('./SheetClose');
    expect(style.right + style.marginRight).toBe(space.s7 - SHEET_CLOSE_BLEED);
  });
});

describe('RichText while a reply streams', () => {
  const fades = (container) => container.querySelectorAll('[testid="stream-fade"], [data-testid="stream-fade"]');

  it('fades each newly started block in over the desktop’s 150 ms, keeping the blocks already shown', async () => {
    const { state } = await import('../../tests/mocks/reanimated.js');
    state.timings.length = 0;
    const { container, rerender } = render(<RichText live>{'First paragraph'}</RichText>);
    expect(fades(container)).toHaveLength(1);
    const first = fades(container)[0];
    rerender(<RichText live>{'First paragraph that grows'}</RichText>);
    expect(fades(container)[0]).toBe(first);
    rerender(<RichText live>{'First paragraph that grows\n\nSecond one'}</RichText>);
    expect(fades(container)[0]).toBe(first);
    expect([...fades(container)].some((n) => n !== first && n.textContent === 'Second one')).toBe(true);
    expect(state.timings.filter((t) => t.to === 1 && t.duration === STREAM_FADE_MS)).toHaveLength(fades(container).length);
    rerender(<RichText>{'First paragraph that grows\n\nSecond one'}</RichText>);
    expect(fades(container)[0]).toBe(first);
  });

  it('fades each new list item, not the whole list again', () => {
    const { container, rerender } = render(<RichText live>{'- one'}</RichText>);
    const before = fades(container).length;
    rerender(<RichText live>{'- one\n- two'}</RichText>);
    expect(fades(container).length).toBe(before + 1);
  });

  it('fades only a block at a new place, never one the markdown re-reads as another kind mid-stream', async () => {
    const { state } = await import('../../tests/mocks/reanimated.js');
    const { rerender } = render(<RichText live>{'Intro\n\n| a | b |'}</RichText>);
    rerender(<RichText live>{'Intro\n\n| a | b |\n|---|---|'}</RichText>);
    state.timings.length = 0;
    rerender(<RichText live>{'Intro\n\n| a | b |\n|---|-'}</RichText>);
    rerender(<RichText live>{'Intro\n\n| a | b |\n|---|---|\n| 1 | 2 |'}</RichText>);
    expect(state.timings.filter((t) => t.to === 1 && t.duration === STREAM_FADE_MS)).toHaveLength(1);
  });

  it('never fades again the items of a block already shown that the markdown re-reads as a list', async () => {
    const { state } = await import('../../tests/mocks/reanimated.js');
    const { rerender } = render(<RichText live>{'Intro\n\n-'}</RichText>);
    rerender(<RichText live>{'Intro\n\n-'}</RichText>);
    state.timings.length = 0;
    rerender(<RichText live>{'Intro\n\n- a\n- b'}</RichText>);
    const settled = state.timings.filter((t) => t.to === 1 && t.duration === STREAM_FADE_MS).length;
    expect(settled).toBe(0);
    rerender(<RichText live>{'Intro\n\n- a\n- b\n- c'}</RichText>);
    expect(state.timings.filter((t) => t.to === 1 && t.duration === STREAM_FADE_MS).length - settled).toBe(1);
  });

  it('never wraps or fades a settled message', () => {
    const { container } = render(<RichText>{'Old answer\n\n- a\n- b'}</RichText>);
    expect(fades(container)).toHaveLength(0);
  });

  it('matches the desktop’s fade length', () => {
    const css = readFileSync(join(import.meta.dirname, '../../../desktop/src/features/StreamingMarkdown.module.css'), 'utf8');
    expect(css).toContain(`animation: chunkIn ${STREAM_FADE_MS}ms`);
  });
});
