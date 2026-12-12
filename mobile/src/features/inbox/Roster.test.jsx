import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  list: null,
  pick: (style, key) => [style].flat(Infinity).filter(Boolean).reduce((v, s) => s[key] ?? v, null),
}));

vi.mock('react-native', () => {
  const plain = ({ style, contentContainerStyle, accessibilityLabel, ...rest }) => ({
    ...rest,
    ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}),
    'data-font': h.pick(style, 'fontFamily'),
    'data-color': h.pick(style, 'color'),
    'data-size': h.pick(style, 'fontSize'),
    'data-bg': h.pick(style, 'backgroundColor'),
    'data-border': h.pick(style, 'borderColor'),
    'data-width': h.pick(style, 'width'),
  });
  const View = ({ children, ...p }) => React.createElement('div', plain(p), children);
  const Text = ({ children, ...p }) => React.createElement('span', plain(p), children);
  const Pressable = ({ children, onPress, hitSlop, ...p }) =>
    React.createElement('button', {
      type: 'button',
      onClick: onPress,
      ...plain(p),
      'data-slop': typeof hitSlop === 'number' ? String(hitSlop) : undefined,
      'data-h': typeof p.style === 'function' ? String(p.style({ pressed: false }).height) : undefined,
      'data-fill': typeof p.style === 'function' ? String(p.style({ pressed: false }).backgroundColor) : undefined,
    }, children);
  const TextInput = ({ value, onChangeText, accessibilityLabel, placeholder }) =>
    React.createElement('input', {
      value,
      placeholder,
      'aria-label': accessibilityLabel,
      onChange: (e) => onChangeText?.(e.target.value),
    });
  const FlatList = (props) => {
    h.list = props;
    const { data = [], renderItem, keyExtractor, ListEmptyComponent, ListFooterComponent } = props;
    const el = (c) => (typeof c === 'function' ? React.createElement(c) : c);
    const groups = [];
    data.forEach((entry, index) => {
      const key = entry.section?.key;
      if (!groups.length || groups[groups.length - 1].key !== key) groups.push({ key, rows: [] });
      groups[groups.length - 1].rows.push(React.createElement('div', { key: keyExtractor(entry, index) }, renderItem({ item: entry, index })));
    });
    return React.createElement(
      'div',
      { 'data-testid': 'roster' },
      data.length ? groups.map((g) => React.createElement('div', { key: g.key, 'data-section': g.key }, ...g.rows)) : el(ListEmptyComponent),
      el(ListFooterComponent),
    );
  };
  return {
    View,
    Text,
    Pressable,
    TextInput,
    FlatList,
    RefreshControl: () => null,
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
    StyleSheet: { create: (s) => s },
  };
});

vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      bg: '#fff', bgElev: '#ffffff', field: '#f1f3f5', fill: '#f1f3f5', line: '#eee', line2: '#ddd',
      ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999',
    },
    fonts: { sans: { regular: 'r', medium: 'm', semibold: 's' }, mono: 'mono', monoMedium: 'monoMedium' },
    fontSizes: { xs: 12, sm: 14, md: 15, lg: 16, xxl: 20, display: 28 },
    lineHeights: { cozy: 1.3, normal: 1.5 },
    mobile: { inputH: 44 },
  }),
}));

vi.mock('../../components/Icon', () => ({
  Icon: ({ name }) => React.createElement('span', { 'data-icon': name }),
}));

vi.mock('../../components/Fold', () => ({
  Fold: ({ size, shape, state }) => React.createElement('span', { 'data-testid': 'mark', 'data-size': size, 'data-shape': shape, 'data-state': state }),
}));

vi.mock('../../components/Button', () => ({
  Button: ({ title, size, variant, onPress }) =>
    React.createElement('button', { type: 'button', 'data-primary': String((variant ?? 'primary') === 'primary'), 'data-size': size, onClick: onPress }, title),
}));


vi.mock('../../components/Busy', () => ({
  Busy: ({ label, size }) => React.createElement('span', { 'data-testid': 'busy', 'data-size': size }, label),
}));

vi.mock('./InboxSkeleton', () => ({
  InboxSkeleton: () => React.createElement('div', { 'data-testid': 'skeleton' }),
}));

import { space } from '../../theme/tokens';
const haptics = vi.hoisted(() => ({ selection: vi.fn() }));
vi.mock('../../lib/haptics', () => haptics);

import { Roster } from './Roster';

const alpi = { kind: 'profile', id: 'alpi', name: 'alpi', label: 'alpi', preview: 'ready', pinned: true };
const pixel = { kind: 'profile', id: 'pixel', name: 'pixel', label: 'pixel', preview: 'MODEL_OK' };
const abad = { kind: 'workgroup', id: 'wg1', profile: 'mira', label: 'site-hotel-abad', preview: 'hotel abad' };
const roma = { kind: 'workgroup', id: 'wg2', profile: 'mira', label: 'site-roma', preview: 'hotel roma', pinned: true };

const ITEMS = [alpi, pixel, abad, roma];

const plainRow = ({ item }) => React.createElement('span', { 'data-row': item.id }, item.label);

const ADD_ACTIONS = {
  profiles: { label: 'New profile', onPress: vi.fn() },
  workgroups: { label: 'New workgroup', onPress: vi.fn() },
};

function header(label) {
  return screen.getByText(label).closest('div');
}

function sections() {
  return [...document.querySelectorAll('[data-section]')].map((el) => el.getAttribute('data-section'));
}

function rows() {
  return [...document.querySelectorAll('[data-row]')].map((el) => el.getAttribute('data-row'));
}

describe('Roster sections', () => {
  it('draws the pinned tiles, then profiles and workgroups under 14 pt sentence-case labels in ink3', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual(['tiles', 'profiles', 'workgroups']);
    expect(rows()).toEqual(['alpi', 'wg2', 'pixel', 'wg1']);
    for (const label of ['Profiles', 'Workgroups']) {
      const header = screen.getByText(label);
      expect(header.getAttribute('data-font')).toBe('m');
      expect(header.getAttribute('data-color')).toBe('#666');
      expect(header.getAttribute('data-size')).toBe('14');
    }
    expect(screen.queryByText('Pinned')).toBeNull();
    expect(screen.queryByText('PINNED')).toBeNull();
  });

  it('hands every pinned item to renderRow as a tile, in one wrapping row', () => {
    const renderRow = vi.fn(plainRow);
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={renderRow} />);
    const tiles = renderRow.mock.calls.filter(([arg]) => arg.tile).map(([arg]) => arg.item.id);
    expect(tiles).toEqual(['alpi', 'wg2']);
    const strip = document.querySelector('[testid="pinned-tiles"]');
    expect(strip).toBeTruthy();
    expect(strip.querySelectorAll('[data-row]')).toHaveLength(2);
  });

  it('gives every pinned tile a third of the strip, so the tiles fill the sidebar like the desktop grid', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    const cells = [...document.querySelector('[testid="pinned-tiles"]').children];
    expect(cells).toHaveLength(2);
    for (const cell of cells) expect(cell.getAttribute('data-width')).toBe('33.3333%');
  });

  it('narrows every section with one query and drops the sections left empty', () => {
    const { rerender } = render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    rerender(<Roster items={ITEMS} query="hotel" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual(['tiles', 'workgroups']);
    expect(rows()).toEqual(['wg2', 'wg1']);
    expect(screen.queryByText('Profiles')).toBeNull();
  });

  it('never renders a bare label for a section with no items', () => {
    render(<Roster items={[pixel]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual(['profiles']);
    expect(screen.queryByTestId('pinned-tiles')).toBeNull();
    expect(screen.queryByText('Workgroups')).toBeNull();
  });

  it('reports what the reader typed', () => {
    const onQueryChange = vi.fn();
    render(<Roster items={ITEMS} query="" onQueryChange={onQueryChange} renderRow={plainRow} searchOpen />);
    fireEvent.change(screen.getByLabelText('Filter list'), { target: { value: 'rom' } });
    expect(onQueryChange).toHaveBeenCalledWith('rom');
  });

  it('mounts no field at all until the surface opens it', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(screen.queryByLabelText('Filter list')).toBeNull();
    expect(screen.getByText('pixel')).toBeTruthy();
  });

  it('draws the filter as a well, the fill with no edge at rest, like every field', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} searchOpen />);
    const field = screen.getByLabelText('Filter list').parentElement;
    expect(field.getAttribute('data-bg')).toBe('#f1f3f5');
    expect(field.getAttribute('data-border')).toBe('transparent');
  });

  it('calls the entity a profile in the filter, so the @alpi row stays unambiguous', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} searchOpen />);
    expect(screen.getByPlaceholderText('Filter profiles & workgroups')).toBeTruthy();
    expect(screen.queryByPlaceholderText(/alpis/i)).toBeNull();
  });
});

describe('Roster front door', () => {
  const host = { kind: 'profile', id: 'default', name: 'default', label: 'alpi', preview: 'quiet', raw: { name: 'default', is_default: true } };

  it('draws the default profile as the first tile, before the pinned ones, with no label and a seam under the tiles', () => {
    render(<Roster items={[pixel, roma, host, alpi]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual(['tiles', 'profiles']);
    expect(rows().slice(0, 3)).toEqual(['default', 'wg2', 'alpi']);
    const tiles = document.querySelector('[data-section="tiles"]');
    expect(tiles.querySelector('[testid="front-seam"]')).toBeTruthy();
  });

  it('parts the front row and the rows below by space alone, with no hairline anywhere', () => {
    render(<Roster items={[host, pixel]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(h.list.ItemSeparatorComponent).toBeUndefined();
    const seam = document.querySelector('[testid="front-seam"]');
    expect(seam.getAttribute('data-bg') ?? undefined).toBeUndefined();
  });

  it('drops the seam when the default profile is the only row', () => {
    render(<Roster items={[host]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual(['tiles']);
    expect(document.querySelector('[testid="front-seam"]')).toBeNull();
  });
});

const addActions = () => ({ profiles: { label: 'New profile', onPress: vi.fn() }, workgroups: { label: 'New workgroup', onPress: vi.fn() } });

describe('Roster empty states', () => {
  it('asks for a pairing when no daemon is paired, and hides the filter', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} paired={false} device="phone" />);
    expect(screen.getByText('Not paired')).toBeTruthy();
    expect(screen.getByText('Pair this phone to a daemon and its profiles show up here.')).toBeTruthy();
    expect(screen.queryByLabelText('Filter list')).toBeNull();
  });

  it('says nothing matched instead of claiming the daemon is empty', () => {
    render(<Roster items={ITEMS} query="zzz" onQueryChange={() => {}} renderRow={plainRow} searchOpen />);
    expect(screen.getByText('No matches')).toBeTruthy();
    expect(screen.getByText('Try a different query, or clear it.')).toBeTruthy();
    expect(screen.queryByText('No profiles or workgroups yet')).toBeNull();
    expect(screen.getByLabelText('Filter list')).toBeTruthy();
  });

  it('names the daemon as empty only when it truly has nothing', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={{ profiles: () => {} }} />);
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    expect(screen.getByText('Create one to begin.')).toBeTruthy();
  });

  it('tells a reader who cannot create that nothing is shared with this device yet', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} device="phone" />);
    expect(screen.getByText('Nothing shared with this device yet')).toBeTruthy();
    expect(screen.getByText('Ask the host admin to share a profile with this phone.')).toBeTruthy();
    expect(screen.queryByText('Create one to begin.')).toBeNull();
  });

  it('names the tablet to a member in the fold sidebar, with the mark and no action', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} device="tablet" gutter={space.s5} />);
    expect(screen.getByText('Ask the host admin to share a profile with this tablet.')).toBeTruthy();
    expect(screen.getByTestId('mark').getAttribute('data-size')).toBe('72');
  });

  it('keeps the plain empty state for an unpaired phone and a search with no match', () => {
    const { rerender } = render(<Roster items={[]} paired={false} device="phone" renderRow={plainRow} />);
    expect(screen.getByText('Not paired')).toBeTruthy();
    expect(screen.queryByTestId('mark')).toBeNull();
    rerender(<Roster items={[]} paired daemonDown query="zzz" renderRow={plainRow} />);
    expect(screen.queryByTestId('mark')).toBeNull();
  });

  it('wears Twin offline while the daemon is down and Twin failed when the roster did not load', () => {
    const { rerender } = render(<Roster items={[]} paired daemonDown renderRow={plainRow} />);
    expect(screen.getByText('Daemon unreachable')).toBeTruthy();
    expect(screen.getByTestId('mark').getAttribute('data-shape')).toBe('twin');
    expect(screen.getByTestId('mark').getAttribute('data-state')).toBe('offline');
    expect(screen.getByTestId('mark').getAttribute('data-size')).toBe('72');
    rerender(<Roster items={[]} paired error={new Error('read timeout')} renderRow={plainRow} />);
    expect(screen.getByTestId('mark').getAttribute('data-state')).toBe('failed');
  });

  it('keeps the first-profile page mounted through a background refresh of an empty roster', () => {
    const props = { query: '', onQueryChange: () => {}, renderRow: plainRow, addActions: addActions() };
    const view = render(<Roster items={[]} loading {...props} />);
    expect(screen.getByTestId('skeleton')).toBeTruthy();
    view.rerender(<Roster items={[]} loading={false} {...props} />);
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    view.rerender(<Roster items={[]} loading {...props} />);
    expect(screen.queryByTestId('skeleton')).toBeNull();
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    expect(screen.getByText('New profile')).toBeTruthy();
  });

  it('goes back to the skeleton when the active connection changes to one still loading', () => {
    const props = { query: '', onQueryChange: () => {}, renderRow: plainRow, addActions: addActions() };
    const view = render(<Roster items={[]} loading={false} endpointId="a" {...props} />);
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    view.rerender(<Roster items={[]} loading endpointId="b" {...props} />);
    expect(screen.getByTestId('skeleton')).toBeTruthy();
    expect(screen.queryByText('No profiles or workgroups yet')).toBeNull();
    expect(screen.queryByText('New profile')).toBeNull();
    view.rerender(<Roster items={[]} loading={false} endpointId="b" {...props} />);
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    view.rerender(<Roster items={[]} loading endpointId="b" {...props} />);
    expect(screen.queryByTestId('skeleton')).toBeNull();
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
  });

  it('shows the skeleton while the first load is in flight, never an empty verdict', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} loading />);
    expect(screen.getByTestId('skeleton')).toBeTruthy();
    expect(screen.queryByText('No profiles or workgroups yet')).toBeNull();
  });

  it('keeps the small ink Twin with its words under the rows while refreshing a non-empty roster', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} loading />);
    expect(screen.getByTestId('busy').textContent).toBe('Refreshing profiles and workgroups');
    expect(screen.getByTestId('busy').dataset.size).toBe('18');
    expect(screen.queryByTestId('skeleton')).toBeNull();
  });
});

describe('Roster row seam', () => {
  it('draws one row per item, exactly what renderRow returned', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(rows()).toEqual(['alpi', 'wg2', 'pixel', 'wg1']);
  });

  it('hands renderRow the roster item and a workgroup-safe key', () => {
    const renderRow = vi.fn(plainRow);
    render(<Roster items={[abad]} query="" onQueryChange={() => {}} renderRow={renderRow} />);
    expect(renderRow.mock.calls[0][0].item).toEqual(abad);
    expect(h.list.keyExtractor(abad)).toBe('workgroup:mira/wg1');
    expect(h.list.keyExtractor(pixel)).toBe('profile:pixel');
  });

  it('sizes no row itself — heights vary once headers land in the list', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(h.list.getItemLayout).toBeUndefined();
  });

  it('ends the scroll on one gutter of breathing room, not on chrome clearance', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(h.list.contentContainerStyle.paddingBottom).toBe(space.s9);
  });
});

describe('Roster section add', () => {
  it('puts a labelled + on the profiles and workgroups headings', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={ADD_ACTIONS} />);
    expect(header('Profiles').querySelector('[aria-label="New profile"] [data-icon="plus"]')).toBeTruthy();
    expect(header('Workgroups').querySelector('[aria-label="New workgroup"] [data-icon="plus"]')).toBeTruthy();
  });

  it('gives the pinned tiles no heading and no add — a pin is not something you create', () => {
    render(
      <Roster
        items={ITEMS}
        query=""
        onQueryChange={() => {}}
        renderRow={plainRow}
        addActions={{ ...ADD_ACTIONS, pinned: { label: 'New pin', onPress: () => {} } }}
      />,
    );
    expect(screen.queryByText('Pinned')).toBeNull();
    expect(screen.queryByLabelText('New pin')).toBeNull();
  });

  it('keeps every heading bare when no add action is handed in', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    for (const label of ['Profiles', 'Workgroups']) {
      expect(header(label).querySelector('button')).toBeNull();
    }
  });

  it('calls the action of the heading that was pressed', () => {
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={ADD_ACTIONS} />);
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(ADD_ACTIONS.workgroups.onPress).toHaveBeenCalledTimes(1);
    expect(ADD_ACTIONS.profiles.onPress).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText('New profile'));
    expect(ADD_ACTIONS.profiles.onPress).toHaveBeenCalledTimes(1);
  });
});

describe('Roster creation reachability', () => {
  const addActions = () => ({
    profiles: { label: 'New profile', onPress: vi.fn() },
    workgroups: { label: 'New workgroup', onPress: vi.fn() },
  });

  it('holds the workgroups heading on a daemon with none, so the first workgroup can be created', () => {
    const actions = addActions();
    render(<Roster items={[pixel]} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={actions} />);
    expect(sections()).toEqual(['profiles', 'workgroups']);
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(actions.workgroups.onPress).toHaveBeenCalledTimes(1);
  });

  it('holds both headings when every row is pinned', () => {
    const actions = addActions();
    render(<Roster items={[alpi, roma]} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={actions} />);
    expect(sections()).toEqual(['tiles', 'profiles', 'workgroups']);
    expect(rows()).toEqual(['alpi', 'wg2']);
    fireEvent.click(screen.getByLabelText('New profile'));
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(actions.profiles.onPress).toHaveBeenCalledTimes(1);
    expect(actions.workgroups.onPress).toHaveBeenCalledTimes(1);
  });

  it('swaps the headings for the first-run page on an empty daemon, with one New profile primary', () => {
    const actions = addActions();
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={actions} />);
    expect(sections()).toEqual([]);
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    expect(screen.getByText('Create one to begin.')).toBeTruthy();
    expect(screen.getByTestId('mark').getAttribute('data-size')).toBe('72');
    const primaries = [...document.querySelectorAll('[data-primary="true"]')];
    expect(primaries.map((b) => b.textContent)).toEqual(['New profile']);
    expect(primaries[0].getAttribute('data-size')).toBe('hero');
    fireEvent.click(primaries[0]);
    expect(actions.profiles.onPress).toHaveBeenCalledTimes(1);
  });

  it('holds no heading for a reader who cannot create', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(sections()).toEqual([]);
    expect(screen.getByText('Nothing shared with this device yet')).toBeTruthy();
    expect(screen.getByText('member · nothing shared yet')).toBeTruthy();
    expect(document.querySelector('button')).toBeNull();
  });

  it('drops the held headings while a filter is on, so a miss reads as a miss', () => {
    render(
      <Roster items={ITEMS} query="zzz" onQueryChange={() => {}} renderRow={plainRow} addActions={addActions()} searchOpen />,
    );
    expect(sections()).toEqual([]);
    expect(screen.getByText('No matches')).toBeTruthy();
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
  });

  it('shows the skeleton over the held headings while the first load is in flight', () => {
    render(<Roster items={[]} query="" onQueryChange={() => {}} renderRow={plainRow} addActions={addActions()} loading />);
    expect(screen.getByTestId('skeleton')).toBeTruthy();
    expect(screen.queryByText('No profiles or workgroups yet')).toBeNull();
    expect(screen.getByLabelText('New workgroup')).toBeTruthy();
  });

  it('tells the truth while the daemon is down and when the roster failed to load', () => {
    const onRefresh = vi.fn();
    const { rerender } = render(<Roster items={[]} paired daemonDown onRefresh={onRefresh} />);
    expect(screen.getByText('Daemon unreachable')).toBeTruthy();
    expect(screen.queryByText('No profiles or workgroups yet')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
    rerender(<Roster items={[]} paired error={new Error('read timeout')} onRefresh={onRefresh} />);
    expect(screen.getByText("Couldn't load the roster")).toBeTruthy();
    expect(screen.getByText('read timeout')).toBeTruthy();
  });
});

describe('Roster section add targets', () => {
  it('gives the New profile and New workgroup buttons a real 44 pt box around the 28 pt glyph, no slop', () => {
    render(<Roster items={[pixel]} paired renderRow={plainRow} addActions={{ profiles: { label: 'New profile', onPress: () => {} }, workgroups: { label: 'New workgroup', onPress: () => {} } }} />);
    for (const name of ['New profile', 'New workgroup']) {
      const button = screen.getByLabelText(name);
      expect(Number(button.getAttribute('data-h'))).toBe(44);
      expect(button.getAttribute('data-slop')).toBeNull();
      expect(button.getAttribute('accessibilityRole')).toBe('button');
    }
  });
});

describe('Roster pull to refresh', () => {
  it('hands the pull to the screen, which owns the haptic tick and the failure message', () => {
    haptics.selection.mockClear();
    const onRefresh = vi.fn();
    render(<Roster items={[]} paired onRefresh={onRefresh} />);
    h.list.refreshControl.props.onRefresh();
    expect(haptics.selection).not.toHaveBeenCalled();
    expect(onRefresh).toHaveBeenCalledTimes(1);
  });
});

describe('Roster workgroup cap', () => {
  const wgs = Array.from({ length: 7 }, (_, i) => ({ kind: 'workgroup', id: `w${i}`, profile: 'mira', label: `wg-${i}`, preview: 'idle', stateId: i === 6 ? 'queued' : 'idle', sortKey: 10 - i }));

  it('stops at five workgroups and ends in an All workgroups row with the count that opens the page', () => {
    const onViewAllWorkgroups = vi.fn();
    render(<Roster items={[pixel, ...wgs]} query="" onQueryChange={() => {}} renderRow={plainRow} onViewAllWorkgroups={onViewAllWorkgroups} />);
    expect(rows()).toEqual(['pixel', 'w6', 'w0', 'w1', 'w2', 'w3']);
    const more = screen.getByRole('button', { name: 'All workgroups, 7' });
    expect(more.textContent).toBe('All workgroups7');
    expect(more.querySelector('[data-icon="chevron-right"]')).not.toBeNull();
    fireEvent.click(more);
    expect(onViewAllWorkgroups).toHaveBeenCalledTimes(1);
  });

  it('lists every workgroup when no page is wired', () => {
    render(<Roster items={[pixel, ...wgs]} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(rows()).toHaveLength(8);
    expect(screen.queryByRole('button', { name: /All workgroups/ })).toBeNull();
  });
});

describe('Roster workgroup cap in two panes', () => {
  it('draws All workgroups without a fill on the fold sidebar ground', async () => {
    const { PaneContext } = await import('../../nav/PaneContext');
    const wgs = Array.from({ length: 6 }, (_, i) => ({ kind: 'workgroup', id: `w${i}`, profile: 'mira', label: `wg-${i}`, preview: '', stateId: 'idle', sortKey: 10 - i }));
    const view = (twoPane) => (
      <PaneContext.Provider value={{ twoPane, side: 'list' }}>
        <Roster items={wgs} query="" onQueryChange={() => {}} renderRow={plainRow} onViewAllWorkgroups={() => {}} />
      </PaneContext.Provider>
    );
    const { rerender } = render(view(true));
    expect(screen.getByRole('button', { name: 'All workgroups, 6' }).getAttribute('data-fill')).toBe('transparent');
    rerender(view(false));
    expect(screen.getByRole('button', { name: 'All workgroups, 6' }).getAttribute('data-fill')).toBe('#f1f3f5');
  });
});

describe('Roster reflow', () => {
  it('moves rows on the surface spring and holds them still while the list is being scrolled', async () => {
    const { ROW_MOVE } = await import('./Roster');
    const { act } = await import('@testing-library/react');
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    expect(h.list.itemLayoutAnimation).toBe(ROW_MOVE);
    act(() => h.list.onScrollBeginDrag());
    expect(h.list.itemLayoutAnimation).toBeUndefined();
    act(() => h.list.onMomentumScrollEnd());
    expect(h.list.itemLayoutAnimation).toBe(ROW_MOVE);
    act(() => h.list.onScrollBeginDrag());
    act(() => h.list.onScrollEndDrag({ nativeEvent: { velocity: { y: 0.2 } } }));
    expect(h.list.itemLayoutAnimation).toBe(ROW_MOVE);
  });

  it('flattens each section into a header, its rows and a footer, keyed apart from the rows', async () => {
    const { flattenSections } = await import('./Roster');
    const flat = flattenSections([{ key: 'profiles', data: [pixel] }]);
    expect(flat.map((e) => e.type)).toEqual(['header', 'item', 'footer']);
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    const keys = h.list.data.map((e, i) => h.list.keyExtractor(e, i));
    expect(new Set(keys).size).toBe(keys.length);
    expect(keys).toContain('profile:pixel');
  });
});

describe('Roster rows across a scroll', () => {
  it('keeps every row in the same wrapper whether or not the list is scrolling, only dropping the fades', async () => {
    const { act } = await import('@testing-library/react');
    render(<Roster items={ITEMS} query="" onQueryChange={() => {}} renderRow={plainRow} />);
    const entry = h.list.data.find((e) => e.type === 'item');
    const idle = h.list.renderItem({ item: entry, index: 0 });
    act(() => h.list.onScrollBeginDrag());
    const moving = h.list.renderItem({ item: entry, index: 0 });
    expect(moving.type).toBe(idle.type);
    expect(idle.props.entering).toBeTruthy();
    expect(moving.props.entering).toBeUndefined();
    expect(moving.props.exiting).toBeUndefined();
  });
});
