import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';

vi.mock('react-native', () => {
  const View = ({ children, ...props }) => React.createElement('div', props, children);
  const Text = ({ children, ...props }) => React.createElement('span', props, children);
  const Pressable = ({ children, onPress, ...props }) =>
    React.createElement('button', { type: 'button', onClick: onPress, ...props },
      children instanceof Function ? children({ pressed: false }) : children);
  return {
    View,
    Text,
    Pressable,
    ScrollView: View,
    TextInput: (props) => React.createElement('input', props),
    useColorScheme: () => 'light',
  };
});
vi.mock('../../components/Sheet', () => ({
  Sheet: ({ open, title, children }) => (open ? <section><h1>{title}</h1>{children}</section> : null),
}));
vi.mock('../../components/PickerRow', () => ({
  PickerRow: ({ label, helper, meta, onPress }) => (
    <button type="button" onClick={onPress}>
      <span>{label}</span>
      {helper ? <small>{helper}</small> : null}
      {meta}
    </button>
  ),
}));
vi.mock('../../components/Pill', () => ({ Pill: ({ children }) => <em>{children}</em> }));
vi.mock('../../components/Row', () => ({ RowSeparator: () => <hr />, SectionHeader: ({ children }) => <h2>{children}</h2> }));
vi.mock('../../components/Field', () => ({ Field: () => null }));
const toast = vi.hoisted(() => vi.fn());
vi.mock('../../components/Toast', () => ({ useToast: () => toast }));
const confirm = vi.hoisted(() => vi.fn());
vi.mock('../../components/ConfirmProvider', () => ({ useConfirm: () => confirm }));
vi.mock('../../hooks/useDaemonData', () => ({ useOllamaModels: () => ({ data: null, loading: false }) }));
vi.mock('../../lib/EndpointContext', () => ({ useEndpoint: () => ({ call: vi.fn() }) }));
vi.mock('../../lib/curatedModels', () => ({ noteFor: () => null }));
vi.mock('../../lib/voices', () => ({ VOICE_SHORTLIST: [] }));
vi.mock('../../lib/voicePreview', () => ({
  currentlyPlayingVoice: () => null,
  playVoicePreview: vi.fn(),
  stopVoicePreview: vi.fn(),
  subscribeVoicePreview: () => () => {},
}));
vi.mock('../../lib/sheet-value', () => ({ nextSheetValue: ({ newInitial }) => newInitial }));
vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: { ink: '#000', ink3: '#666', ink4: '#999', danger: '#c00' },
    fonts: { sans: { regular: 'x', semibold: 'x' }, mono: 'x', monoMedium: 'x' },
    fontSizes: { xs: 10, sm: 12, lg: 16 },
  }),
}));

import { CleanupSheet } from './ProfileFieldSheets.jsx';

const PLAN = [
  { key: 'tts', label: 'TTS cache', desc: 'mp3s', size: 2_000_000, count: 3, action: 'unlink', destructive: false },
  { key: 'sessions', label: 'Old sessions', desc: 'transcripts older than 30 days', size: 512, count: 2, action: 'unlink', destructive: true },
  { key: 'logs', label: 'Subsystem logs', desc: 'logs', size: 0, count: 0, action: 'unlink', destructive: false },
];

describe('CleanupSheet', () => {
  it('fetches the plan, lists reclaimable categories, applies on tap', async () => {
    const call = vi.fn(async (verb) => {
      if (verb === 'host.cleanup.plan') return { categories: PLAN };
      if (verb === 'host.cleanup.apply') return { results: [{ key: 'tts', ok: true, removed: 3, freed_bytes: 2_000_000 }] };
      throw new Error(`unexpected ${verb}`);
    });
    const onCleaned = vi.fn();
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="agora" call={call} onCleaned={onCleaned} />,
    );
    const scope = within(container);
    await waitFor(() => expect(scope.getByText('TTS cache')).toBeTruthy());
    expect(scope.getByText('1.9 MB')).toBeTruthy();
    expect(scope.queryByText('Subsystem logs')).toBeNull();
    fireEvent.click(scope.getByText('TTS cache'));
    await waitFor(() =>
      expect(call).toHaveBeenCalledWith('host.cleanup.apply', { profile: 'agora', keys: ['tts'] }),
    );
    await waitFor(() => expect(onCleaned).toHaveBeenCalled());
  });

  it('offers a category that weighs nothing but has items', async () => {
    toast.mockClear();
    const tombstones = { key: 'tombstones', label: 'Workgroup tombstones', desc: 'markers', size: 0, count: 5, action: 'unlink', destructive: false };
    const call = vi.fn(async (verb) => {
      if (verb === 'host.cleanup.plan') return { categories: [PLAN[2], tombstones] };
      if (verb === 'host.cleanup.apply') return { results: [{ key: 'tombstones', ok: true, removed: 5, freed_bytes: 0 }] };
      throw new Error(`unexpected ${verb}`);
    });
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="agora" call={call} />,
    );
    const scope = within(container);
    await waitFor(() => expect(scope.getByText('Workgroup tombstones')).toBeTruthy());
    expect(scope.queryByText(/Nothing to clean/)).toBeNull();
    expect(scope.getByText('0 B')).toBeTruthy();
    expect(scope.getByText('5 items')).toBeTruthy();
    fireEvent.click(scope.getByText('Workgroup tombstones'));
    await waitFor(() =>
      expect(call).toHaveBeenCalledWith('host.cleanup.apply', { profile: 'agora', keys: ['tombstones'] }),
    );
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith({ title: 'Freed 0 B', hint: 'Workgroup tombstones · 5 items', kind: 'success' }),
    );
  });

  it('shows the tidy state when nothing is reclaimable', async () => {
    const call = vi.fn(async () => ({ categories: [{ ...PLAN[2] }] }));
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="doc" call={call} />,
    );
    await waitFor(() =>
      expect(within(container).getByText(/Nothing to clean/)).toBeTruthy(),
    );
  });

  it('destructive categories go through the confirm dialog before applying', async () => {
    confirm.mockReset();
    confirm.mockResolvedValue(true);
    const call = vi.fn(async (verb) => {
      if (verb === 'host.cleanup.plan') return { categories: PLAN };
      return { results: [{ key: 'sessions', ok: true, freed_bytes: 512 }] };
    });
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="agora" call={call} />,
    );
    const scope = within(container);
    await waitFor(() => expect(scope.getByText('Old sessions')).toBeTruthy());
    fireEvent.click(scope.getByText('Old sessions'));
    expect(call.mock.calls.filter(([v]) => v === 'host.cleanup.apply')).toHaveLength(0);
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ confirmLabel: 'Delete' }));
    await waitFor(() =>
      expect(call).toHaveBeenCalledWith('host.cleanup.apply', { profile: 'agora', keys: ['sessions'] }),
    );
  });

  it('cancelling the confirm applies nothing', async () => {
    confirm.mockReset();
    confirm.mockResolvedValue(false);
    const call = vi.fn(async (verb) => (verb === 'host.cleanup.plan' ? { categories: PLAN } : { results: [] }));
    const { container } = render(<CleanupSheet open onClose={() => {}} profileName="agora" call={call} />);
    const scope = within(container);
    await waitFor(() => expect(scope.getByText('Old sessions')).toBeTruthy());
    fireEvent.click(scope.getByText('Old sessions'));
    await waitFor(() => expect(confirm).toHaveBeenCalled());
    await Promise.resolve();
    expect(call.mock.calls.filter(([v]) => v === 'host.cleanup.apply')).toHaveLength(0);
  });

  it('a pure failure never fires onCleaned; a partial one refreshes anyway', async () => {
    const cleaned = [];
    let applyResult = { results: [{ key: 'tts', ok: false, removed: 0, errors: ['a.mp3: permission denied'] }] };
    const call = vi.fn(async (verb) => {
      if (verb === 'host.cleanup.plan') return { categories: PLAN };
      return applyResult;
    });
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="agora" call={call} onCleaned={() => cleaned.push(1)} />,
    );
    const scope = within(container);
    await waitFor(() => expect(scope.getByText('TTS cache')).toBeTruthy());
    fireEvent.click(scope.getByText('TTS cache'));
    await waitFor(() =>
      expect(call.mock.calls.filter(([v]) => v === 'host.cleanup.apply')).toHaveLength(1),
    );
    expect(cleaned).toHaveLength(0);

    applyResult = { results: [{ key: 'tts', ok: false, removed: 2, freed_bytes: 128, errors: ['b.mp3: busy'] }] };
    const planCallsBefore = call.mock.calls.filter(([v]) => v === 'host.cleanup.plan').length;
    fireEvent.click(scope.getByText('TTS cache'));
    await waitFor(() => expect(cleaned).toHaveLength(1));
    expect(call.mock.calls.filter(([v]) => v === 'host.cleanup.plan').length)
      .toBeGreaterThan(planCallsBefore);
  });

  it('small categories show real byte sizes, not 0.0 MB', async () => {
    const call = vi.fn(async () => ({ categories: [PLAN[1]] }));
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="agora" call={call} />,
    );
    await waitFor(() => expect(within(container).getByText('512 B')).toBeTruthy());
  });

  it('shows the unavailable state when the daemon lacks the verb', async () => {
    const call = vi.fn(async () => { throw new Error('unknown method'); });
    const { container } = render(
      <CleanupSheet open onClose={() => {}} profileName="old" call={call} />,
    );
    await waitFor(() =>
      expect(within(container).getByText(/Cleanup unavailable/)).toBeTruthy(),
    );
  });
});
