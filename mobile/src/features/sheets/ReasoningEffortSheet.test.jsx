import React from 'react';
import { afterEach, describe, it, expect, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';

afterEach(cleanup);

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
    Alert: { alert: vi.fn() },
    Linking: { openURL: (...args) => globalThis.__openURL(...args) },
  };
});
vi.mock('../../components/Sheet', () => ({
  Sheet: ({ open, title, children }) => (open ? <section><h1>{title}</h1>{children}</section> : null),
}));
vi.mock('../../components/PickerRow', () => ({
  PickerRow: ({ label, helper, meta, onPress, selected }) => (
    <button type="button" data-selected={String(!!selected)} onClick={onPress}>
      <span>{label}</span>
      {helper ? <small>{helper}</small> : null}
      {meta}
    </button>
  ),
}));
vi.mock('../../components/Pill', () => ({ Pill: ({ children }) => <em>{children}</em> }));
vi.mock('../../components/Row', () => ({
  Row: ({ label, helper, onPress }) => <button type="button" data-row onClick={onPress}>{label} {helper}</button>,
  RowSeparator: () => <hr />,
  SectionHeader: ({ children }) => <h2>{children}</h2>,
}));
vi.mock('../../components/ConfirmProvider', () => ({ useConfirm: () => async () => false }));
vi.mock('../../components/Field', () => ({ Field: () => null }));
const toast = vi.hoisted(() => vi.fn());
vi.mock('../../components/Toast', () => ({ useToast: () => toast }));
vi.mock('../../components/ConfirmProvider', () => ({ useConfirm: () => async () => false }));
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

let slider = null;
vi.mock('../../components/EffortSlider', () => ({
  EffortSlider: (props) => {
    slider = { props };
    return <div data-slider={props.value} />;
  },
}));

import { ModelSheet, ReasoningEffortSheet } from './ProfileFieldSheets.jsx';

describe('ReasoningEffortSheet', () => {
  it('saves the level picked on the slider and stays open, with no Save button', async () => {
    const onSave = vi.fn(async () => {});
    const onClose = vi.fn();
    render(<ReasoningEffortSheet open onClose={onClose} initialValue="medium" onSave={onSave} />);
    expect(screen.queryByText('Save')).toBeNull();
    expect(slider.props.value).toBe('medium');
    slider.props.onChange('high');
    await waitFor(() => expect(onSave).toHaveBeenCalledWith('high'));
    expect(onClose).not.toHaveBeenCalled();
    expect(slider.props.captions).toBe(true);
  });

  it('puts the previous level back and reports when the save fails', async () => {
    toast.mockClear();
    render(<ReasoningEffortSheet open onClose={() => {}} initialValue="medium" onSave={async () => { throw new Error('nope'); }} />);
    slider.props.onChange('low');
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Save failed' })));
    await waitFor(() => expect(slider.props.value).toBe('medium'));
  });

  it('lands on the last saved level when several picks fail, never on an unsaved one', async () => {
    toast.mockClear();
    render(<ReasoningEffortSheet open onClose={() => {}} initialValue="medium" onSave={async () => { throw new Error('offline'); }} />);
    slider.props.onChange('low');
    slider.props.onChange('high');
    await waitFor(() => expect(toast).toHaveBeenCalledTimes(2));
    expect(slider.props.value).toBe('medium');
  });

  it('saves picks in order so the daemon ends at the last one', async () => {
    const order = [];
    let release;
    const first = new Promise((r) => { release = r; });
    const onSave = vi.fn((v) => { order.push(v); return v === 'low' ? first : Promise.resolve(); });
    render(<ReasoningEffortSheet open onClose={() => {}} initialValue="medium" onSave={onSave} />);
    slider.props.onChange('low');
    slider.props.onChange('high');
    await waitFor(() => expect(order).toEqual(['low']));
    release();
    await waitFor(() => expect(order).toEqual(['low', 'high']));
  });

  it('hands the slider the levels the daemon accepts and the profile accent', () => {
    render(<ReasoningEffortSheet open onClose={() => {}} initialValue="max" onSave={() => {}} levels={['low', 'medium', 'high', 'xhigh', 'max']} accent="#3b82f6" />);
    expect(slider.props.levels).toEqual(['low', 'medium', 'high', 'xhigh', 'max']);
    expect(slider.props.accent).toBe('#3b82f6');
  });

  it('offers only low, medium and high without a level list', () => {
    render(<ReasoningEffortSheet open onClose={() => {}} initialValue="" onSave={() => {}} />);
    expect(slider.props.levels).toEqual(['low', 'medium', 'high']);
    expect(screen.queryByText('provider decides')).toBeNull();
  });

  it('offers the model list as a row only when asked', () => {
    const onPress = vi.fn();
    const { rerender } = render(<ReasoningEffortSheet open onClose={() => {}} initialValue="" modelRow={{ label: 'opus-5', onPress }} />);
    fireEvent.click(screen.getByText('Change model…'));
    expect(onPress).toHaveBeenCalledTimes(1);
    rerender(<ReasoningEffortSheet open onClose={() => {}} initialValue="" />);
    expect(screen.queryByText('Change model…')).toBeNull();
  });
});

describe('ModelSheet', () => {
  it('leaves the excluded models out of the list', () => {
    render(
      <ModelSheet
        open
        onClose={() => {}}
        profileName="doc"
        title="Fallback model"
        initialValue=""
        profileModels={['openrouter/main', 'anthropic/sonnet', 'openai/gpt-x']}
        exclude={['openrouter/main', 'anthropic/sonnet']}
      />,
    );
    expect(screen.getByText('gpt-x')).toBeTruthy();
    expect(screen.queryByText('main')).toBeNull();
    expect(screen.queryByText('sonnet')).toBeNull();
  });

  it('names the plan group and gives it a way to manage usage that picks nothing', () => {
    globalThis.__openURL = vi.fn(async () => true);
    const onSave = vi.fn(async () => {});
    render(
      <ModelSheet
        open
        onClose={() => {}}
        onSave={onSave}
        profileName="doc"
        title="Model"
        initialValue="openai/gpt-x"
        profileModels={['openai/gpt-x', 'chatgpt-plan/gpt-6.2-sol']}
      />,
    );

    expect(screen.getByText('ChatGPT plan')).toBeTruthy();
    expect(screen.queryByText('chatgpt-plan')).toBeNull();
    expect(document.querySelectorAll('[data-row]')).toHaveLength(1);
    const chosen = () => [...document.querySelectorAll('[data-selected="true"]')].map((row) => row.textContent);
    expect(chosen()).toEqual(['gpt-x']);
    expect(screen.queryByText(/Using ChatGPT plan/)).toBeNull();
    fireEvent.click(screen.getByText(/Manage usage/));
    expect(globalThis.__openURL).toHaveBeenCalledWith('https://chatgpt.com/settings/usage');
    expect(chosen()).toEqual(['gpt-x']);

    fireEvent.click(screen.getByText('gpt-6.2-sol'));
    expect(chosen()).toEqual(['gpt-6.2-sol']);
    expect(screen.getByText(/Using ChatGPT plan/)).toBeTruthy();
  });

  it('shows no usage row without plan models', () => {
    render(<ModelSheet open onClose={() => {}} profileName="doc" title="Model" initialValue="" profileModels={['openai/gpt-x']} />);
    expect(screen.queryByText(/Manage usage/)).toBeNull();
  });

  it('offers Profile model first, naming the model it resolves to', () => {
    const onSave = vi.fn(async () => {});
    render(
      <ModelSheet
        open
        onClose={() => {}}
        onSave={onSave}
        profileName="doc"
        title="Vision model"
        allowClear
        inheritModel="openrouter/deepseek/deepseek-v4.1-flash"
        initialValue="openai/gpt-x"
        profileModels={['openai/gpt-x']}
      />,
    );
    const first = document.querySelector('[data-selected]');
    expect(first.textContent).toBe('Profile modeldeepseek-v4.1-flash');
    expect(first.getAttribute('data-selected')).toBe('false');
    expect(document.body.textContent).not.toMatch(/main model|read_image/);
    fireEvent.click(first);
    expect(first.getAttribute('data-selected')).toBe('true');
  });
});
