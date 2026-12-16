import { describe, it, expect, beforeEach, vi } from 'vitest';

const mockCall = vi.fn();
const AUTH_FAILED = -32099;
class RpcError extends Error {
  constructor(code, data = null) {
    super(`rpc:${code}`);
    this.code = code;
    this.data = data;
  }
}

vi.mock('./rpc', () => ({
  call: (...args) => mockCall(...args),
  AUTH_FAILED,
  RpcError,
}));
vi.mock('expo-constants', () => ({
  default: { expoConfig: { version: '0.2.15' } },
}));

beforeEach(() => {
  mockCall.mockReset();
});

describe('probe', () => {
  it('returns {status, version, deviceName, deviceId} — never a bare string', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.6.6', device_name: 'Macbook.Pro', device_id: 'mac-uuid' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'online', version: '0.6.6', updateAvailable: null, installer: null, selfUpdate: null, deviceName: 'Macbook.Pro', deviceId: 'mac-uuid', role: null, connectionId: null, ownDeviceId: null, summaries: {} });
    expect(result === 'online').toBe(false);
    expect(mockCall).toHaveBeenNthCalledWith(
      3,
      expect.any(Object),
      'host.connections.register_device',
      expect.objectContaining({ client: 'mobile', app_version: '0.2.15' }),
      { timeoutMs: 2000 },
    );
  });

  it('treats blank/whitespace device_name + device_id as null so the pairing flow rejects on missing daemon identity', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.6.6', device_name: '   ', device_id: '  ' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'online', version: '0.6.6', updateAvailable: null, installer: null, selfUpdate: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: {} });
  });

  it('marks offline when the summaries call rejects with a network error', async () => {
    const { probe } = await import('./probe');
    mockCall.mockRejectedValueOnce(new Error('ECONNREFUSED'));
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'offline', version: null, updateAvailable: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: null });
  });

  it('marks auth-failed when the token is rejected', async () => {
    const { probe } = await import('./probe');
    mockCall.mockRejectedValueOnce(new RpcError(AUTH_FAILED));
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'auth-failed', version: null, updateAvailable: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: null });
  });

  it('marks disabled when the host has paused the connection', async () => {
    const { probe } = await import('./probe');
    mockCall.mockRejectedValueOnce(new RpcError(AUTH_FAILED, { reason: 'connection-disabled' }));
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'disabled', version: null, updateAvailable: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: null });
  });

  it('marks ended when the connection is past its end, and disabled when ended is anything but true', async () => {
    const { probe } = await import('./probe');
    mockCall.mockRejectedValueOnce(new RpcError(AUTH_FAILED, { reason: 'connection-disabled', ended: true }));
    expect((await probe({ ip: '100.64.0.1', port: 49200, token: 't' })).status).toBe('ended');
    mockCall.mockRejectedValueOnce(new RpcError(AUTH_FAILED, { reason: 'connection-disabled', ended: 'yes' }));
    expect((await probe({ ip: '100.64.0.1', port: 49200, token: 't' })).status).toBe('disabled');
  });

  it('online with null deviceId when host.version transiently fails — pairing layer surfaces the missing-identity error', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockRejectedValueOnce(new Error('timeout'));
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result).toEqual({ status: 'online', version: null, updateAvailable: null, installer: null, selfUpdate: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: {} });
  });

  it('captures role from host.version response', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.6.28', device_name: 'mbp', device_id: 'u', role: 'member' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.role).toBe('member');
  });

  it('reports the connection and device the daemon knows this phone as, apart from the daemon identity', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.15.26', device_name: 'casa', device_id: 'daemon-uuid', role: 'admin', connection_id: 'conn_1', connection_device_id: 'dev_me' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.deviceId).toBe('daemon-uuid');
    expect(result.connectionId).toBe('conn_1');
    expect(result.ownDeviceId).toBe('dev_me');
  });

  it('captures installer and self_update so the app can hide an update that cannot work', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.16.19', update_available: '0.16.20', installer: 'docker', self_update: false });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.installer).toBe('docker');
    expect(result.selfUpdate).toBe(false);
  });

  it('leaves both unknown for a daemon older than self_update', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.16.1', update_available: '0.16.20' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.installer).toBeNull();
    expect(result.selfUpdate).toBeNull();
  });

  it('captures update_available from host.version response', async () => {
    const { probe } = await import('./probe');
    mockCall
      .mockResolvedValueOnce({})
      .mockResolvedValueOnce({ version: '0.9.4', update_available: '0.9.5', device_name: 'mbp', device_id: 'u' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.updateAvailable).toBe('0.9.5');
  });

  it('unknown status when no endpoint is passed', async () => {
    const { probe } = await import('./probe');
    const result = await probe(null);
    expect(result).toEqual({ status: 'unknown', version: null, updateAvailable: null, deviceName: null, deviceId: null, role: null, connectionId: null, ownDeviceId: null, summaries: null });
    expect(mockCall).not.toHaveBeenCalled();
  });
});

describe('probe summaries payload (cache seed source)', () => {
  it('returns the summaries payload on success so the caller can seed the cache', async () => {
    const { probe } = await import('./probe');
    const payload = { profiles: [{ name: 'default' }] };
    mockCall
      .mockResolvedValueOnce(payload)
      .mockResolvedValueOnce({ version: '0.10.11', device_name: 'x', device_id: 'y' });
    const result = await probe({ ip: '100.64.0.1', port: 49200, token: 't' });
    expect(result.summaries).toBe(payload);
  });
});

describe('probe · summaries before the version', () => {
  it('hands over the summaries before it asks for the version', async () => {
    const { probe } = await import('./probe');
    const order = [];
    mockCall.mockImplementation(async (_endpoint, method) => {
      order.push(method);
      return method === 'host.profile.summaries' ? { profiles: [{ name: 'doc' }] } : {};
    });
    const onSummaries = vi.fn(() => order.push('handed over'));
    await probe({ ip: '100.64.0.9', port: 49200, token: 'early' }, { onSummaries });
    expect(onSummaries).toHaveBeenCalledWith({ profiles: [{ name: 'doc' }] });
    expect(order.slice(0, 3)).toEqual(['host.profile.summaries', 'handed over', 'host.version']);
  });

  it('stays online when the receiver throws', async () => {
    const { probe } = await import('./probe');
    mockCall.mockResolvedValue({});
    const result = await probe({ ip: '100.64.0.10', port: 49200, token: 'throws' }, { onSummaries: () => { throw new Error('boom'); } });
    expect(result.status).toBe('online');
  });
});
