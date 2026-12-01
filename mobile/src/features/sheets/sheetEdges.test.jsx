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
  Sheet: ({ open, title, subtitle, children }) => (open ? <section><h1>{title}</h1><p>{subtitle}</p>{children}</section> : null),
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

vi.mock('../../components/EffortSlider', () => ({ EffortSlider: () => null }));

import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { BudgetSheet, WorkspaceSheet } from './ProfileFieldSheets.jsx';

const source = (rel) => readFileSync(join(import.meta.dirname, '..', '..', '..', rel), 'utf8');

describe('profile sheet subtitles', () => {
  it('name the default profile alpi, not default', () => {
    render(<BudgetSheet open onClose={() => {}} profileName="default" initialValue="" onSave={vi.fn()} />);
    expect(screen.getByText('@alpi · per-day spend cap')).toBeTruthy();
    cleanup();
    render(<WorkspaceSheet open onClose={() => {}} profileName="default" initialValue="" onSave={vi.fn()} />);
    expect(screen.getByText('@alpi · root path')).toBeTruthy();
  });
});

describe('sheet content edge', () => {
  it.each([
    'src/features/sheets/ProfileFieldSheets.jsx',
    'src/features/sheets/CreateProfileSheet.jsx',
    'src/features/sheets/CreateWorkgroupSheet.jsx',
    'src/features/sheets/EditBudgetSheet.jsx',
    'src/features/connections/NewConnectionSheet.jsx',
  ])('%s starts its content on the 16 pt header edge', (rel) => {
    const text = source(rel);
    expect(text).not.toMatch(/\bpadding: space\.s8\b/);
    expect(text).not.toMatch(/marginHorizontal: -space\.s8\b/);
  });

  it('sets the effort slider on the same edge as the sheet title', () => {
    expect(source('src/features/sheets/ProfileFieldSheets.jsx')).toMatch(/paddingHorizontal: space\.s7, paddingTop: space\.s3, paddingBottom: space\.s5, gap: space\.s3 \}\}>\s*<EffortSlider/);
  });

  it('bleeds the role rows and the per-device row of a new connection to the sheet edge', () => {
    const text = source('src/features/connections/NewConnectionSheet.jsx');
    expect(text.match(/marginHorizontal: -space\.s7/g)).toHaveLength(2);
  });

  it('pads the two-pane identity block like every other row of its card', () => {
    expect(source('app/profile/[id]/settings.jsx')).toMatch(/paddingVertical: space\.s3, paddingHorizontal: space\.s7 \}\}>\s*<View style=\{\{ width: WIDE_LABEL_W/);
  });

  it('keeps an action detail on one line beside its label', () => {
    expect(source('src/components/ActionSheet.jsx')).toMatch(/<Text numberOfLines=\{1\} style=\{\{ flexShrink: 1, maxWidth: '50%'/);
  });

  it('gives the slider and its reset the 44 pt tap target from the tokens', () => {
    const text = source('src/components/EffortSlider.jsx');
    expect(text).toMatch(/height: mobile\.tap/);
    expect(text).toMatch(/hitSlop=\{14\}/);
    expect(text).not.toMatch(/const TOUCH/);
  });

  it('names the default profile alpi in the workgroup hub and connection scope pickers', () => {
    expect(source('src/features/sheets/CreateWorkgroupSheet.jsx')).toMatch(/@\{profileLabel\(hubSummary\.name\)\}/);
    expect(source('src/features/connections/NewConnectionSheet.jsx')).toMatch(/>@\{profileLabel\(name\)\}<\/Pill>/);
  });

  it('keeps a section label on the gutter over a note and on the row text over a card', () => {
    expect(source('src/features/workgroups/PipelinesSection.jsx')).toMatch(/<SectionHeader bare=\{chains\.length === 0\}>/);
    expect(source('app/profile/[id]/providers/[key].jsx')).toMatch(/paddingHorizontal: GROUPED_LABEL_EDGE, paddingBottom: space\.s3 \}\}>\s*<Eyebrow>Live models/);
  });
});
