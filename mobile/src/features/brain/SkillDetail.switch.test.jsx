import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, waitFor } from '@testing-library/react';

const h = vi.hoisted(() => ({ heads: [], buttons: [], dialogs: [], calls: [], rows: [], reads: [], onEvent: null, invalidated: 0 }));

vi.mock('react-native', () => {
  const View = ({ children }) => React.createElement('div', {}, children);
  const Text = ({ children }) => React.createElement('span', {}, children);
  const ScrollView = ({ children }) => React.createElement('div', {}, children);
  return { View, Text, ScrollView };
});
vi.mock('expo-router', () => ({ useRouter: () => ({ push: () => {} }) }));
vi.mock('../../components/Pressable', () => ({ Pressable: ({ children }) => React.createElement('div', {}, children) }));
vi.mock('../../components/AlertBanner', () => ({ AlertBanner: () => null }));
vi.mock('../../hooks/useAttention', () => ({ useAttention: () => ({ att: null }) }));
vi.mock('../../components/Icon', () => ({ Icon: () => null }));
vi.mock('../../components/RichText', () => ({ RichText: () => null }));
vi.mock('../profile/PanelHeader', () => ({ PanelHeader: () => null }));
vi.mock('../../components/DetailHead', () => ({ DetailHead: (props) => { h.heads.push(props); return null; } }));
vi.mock('../../components/FactTable', () => ({ FactTable: () => null, FactCode: ({ children }) => children }));
vi.mock('../../components/Busy', () => ({ Busy: () => null }));
vi.mock('../../hooks/useBusyVisible', () => ({ useBusyVisible: () => false }));
vi.mock('../../components/Button', () => ({ Button: (props) => { h.buttons.push(props); return null; } }));
vi.mock('../../components/ConfirmDialog', () => ({ ConfirmDialog: (props) => { h.dialogs.push(props); return null; } }));
vi.mock('../../components/Toast', () => ({ useToast: () => () => {} }));
vi.mock('../../hooks/useDaemonData', () => ({ useSkills: () => ({ data: { skills: h.rows }, refresh: () => {}, invalidate: () => { h.invalidated += 1; } }) }));
vi.mock('../../hooks/useEvents', () => ({ useEventEffect: (_kinds, fn) => { h.onEvent = fn; } }));
vi.mock('../../lib/EndpointContext', () => {
  const call = (m, p) => {
    h.calls.push([m, p]);
    if (m === 'host.skill.read') return Promise.resolve({ skill: h.reads.length > 1 ? h.reads.shift() : h.reads[0] ?? { name: 'greet', category: 'personal', status: 'active', tree: [] } });
    return Promise.resolve({});
  };
  return { useEndpoint: () => ({ call }) };
});
vi.mock('../../theme/ThemeContext', () => ({
  useTheme: () => ({ colors: {}, fonts: { sans: { regular: 'r', medium: 'm', semibold: 's' }, mono: { regular: 'mono' } }, fontSizes: { xs: 11, sm: 13, md: 15, lg: 17 } }),
}));

import { SkillDetail } from './SkillDetail';

afterEach(() => {
  cleanup();
  h.heads.length = 0;
  h.buttons.length = 0;
  h.dialogs.length = 0;
  h.calls.length = 0;
  h.rows = [];
  h.reads = [];
  h.onEvent = null;
  h.invalidated = 0;
});

describe('skill switch', () => {
  it('offers no switch when the daemon does not say whether the skill is off', async () => {
    h.rows = [{ name: 'greet', category: 'personal' }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.heads.length).toBeGreaterThan(0));
    expect(h.buttons).toEqual([]);
  });

  it('asks before turning off a skill that jobs use', async () => {
    h.rows = [{ name: 'greet', category: 'personal', disabled: false, jobs: 2 }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.buttons.at(-1)?.title).toBe('Disable'));
    h.buttons.at(-1).onPress();
    expect(h.calls.some(([m]) => m === 'host.skills.set_disabled')).toBe(false);
    await h.dialogs.at(-1).onConfirm();
    expect(h.calls).toContainEqual(['host.skills.set_disabled', { profile: 'scout', name: 'greet', disabled: true }]);
  });

  it('shows off and Enable for an off skill', async () => {
    h.rows = [{ name: 'greet', category: 'personal', disabled: true, jobs: 0 }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.buttons.at(-1)?.title).toBe('Enable'));
    expect(h.heads.at(-1).state).toBe('off');
    await h.buttons.at(-1).onPress();
    expect(h.calls).toContainEqual(['host.skills.set_disabled', { profile: 'scout', name: 'greet', disabled: false }]);
  });

  it('re-reads the page after Enable so the header stops saying inactive', async () => {
    const OFF = 'turned off for this profile (skills.disabled in config.yaml)';
    h.reads = [{ name: 'greet', category: 'personal', status: 'inactive', reason: OFF, tree: [] }, { name: 'greet', category: 'personal', status: 'active', reason: '', tree: [] }];
    h.rows = [{ name: 'greet', category: 'personal', disabled: true, jobs: 0 }];
    const view = render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.buttons.at(-1)?.accessibilityLabel).toBe('Enable greet'));
    expect(h.heads.at(-1).state).toBe('off');
    h.rows = [{ name: 'greet', category: 'personal', disabled: false, jobs: 0 }];
    await h.buttons.at(-1).onPress();
    expect(h.invalidated).toBe(1);
    view.rerender(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.calls.filter(([m]) => m === 'host.skill.read').length).toBe(2));
    await waitFor(() => expect(h.heads.at(-1).state).toBe('active'));
    expect(h.buttons.at(-1).title).toBe('Disable');
  });

  it('re-reads on config_changed of its profile only', async () => {
    h.rows = [{ name: 'greet', category: 'personal', disabled: false, jobs: 0 }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.calls.filter(([m]) => m === 'host.skill.read').length).toBe(1));
    h.onEvent({ event: 'config_changed', data: { profile: 'other' } });
    h.onEvent({ event: 'config_changed', data: { profile: 'scout' } });
    await waitFor(() => expect(h.calls.filter(([m]) => m === 'host.skill.read').length).toBe(2));
  });

  it('reads active while its cached page still carries the off reason once the list says on', async () => {
    const OFF = 'turned off for this profile (skills.disabled in config.yaml)';
    h.reads = [{ name: 'greet', category: 'personal', status: 'inactive', reason: OFF, tree: [] }];
    h.rows = [{ name: 'greet', category: 'personal', disabled: false, jobs: 0 }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.heads.at(-1)?.state).toBe('active'));
  });

  it('takes the switch of the top-level skill, not of a same-named one in a category', async () => {
    h.rows = [{ name: 'greet', category: 'ops', disabled: true, jobs: 0 }, { name: 'greet', category: null }];
    render(<SkillDetail profile="scout" name="greet" category="" />);
    await waitFor(() => expect(h.heads.length).toBeGreaterThan(0));
    expect(h.buttons).toEqual([]);
  });

  it('says invalid, not off, for an off skill that fails lint, as the list does', async () => {
    h.reads = [{ name: 'greet', category: 'personal', status: 'invalid', reason: 'missing ## When to use', tree: [] }];
    h.rows = [{ name: 'greet', category: 'personal', disabled: true, jobs: 0 }];
    render(<SkillDetail profile="scout" name="greet" category="personal" />);
    await waitFor(() => expect(h.heads.at(-1)?.state).toBe('invalid'));
  });
});
