import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios';
import api, {
  clearAdminSessionToken,
  newsApi,
  setAdminSessionToken,
} from '../services/api';

const getHeader = (request: InternalAxiosRequestConfig, name: string) =>
  request.headers.get(name);

describe('admin session transport', () => {
  const requests: InternalAxiosRequestConfig[] = [];
  let originalAdapter: AxiosAdapter | undefined;

  beforeEach(() => {
    requests.length = 0;
    originalAdapter = api.defaults.adapter as AxiosAdapter;
    api.defaults.adapter = async (config) => {
      requests.push(config);
      const data =
        config.url === '/admin/session' && config.method === 'post'
          ? {
              success: true,
              data: {
                access_token: 'temporary-session-token',
                token_type: 'admin-session',
                expires_in_seconds: 900,
              },
            }
          : { success: true, data: {} };

      return {
        data,
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };
    clearAdminSessionToken();
  });

  afterEach(() => {
    clearAdminSessionToken();
    if (originalAdapter) {
      api.defaults.adapter = originalAdapter;
    }
  });

  it('sends the permanent key only to the session exchange endpoint', async () => {
    await newsApi.createAdminSession('permanent-server-admin-key');

    const request = requests[0];
    expect(request.url).toBe('/admin/session');
    expect(getHeader(request, 'X-Admin-Key')).toBe('permanent-server-admin-key');
    expect(getHeader(request, 'X-Admin-Session')).toBeUndefined();
  });

  it('attaches the temporary token only to privileged mutations', async () => {
    setAdminSessionToken('temporary-session-token');

    await api.post('/integrations/sample_provider/test');
    await api.post('/integrations/sample_provider/diagnose');
    await api.post('/integrations/sample_provider/refresh');
    await api.post('/ingestion/refresh');
    await api.get('/dashboard/summary');

    expect(getHeader(requests[0], 'X-Admin-Session')).toBe('temporary-session-token');
    expect(getHeader(requests[1], 'X-Admin-Session')).toBe('temporary-session-token');
    expect(getHeader(requests[2], 'X-Admin-Session')).toBe('temporary-session-token');
    expect(getHeader(requests[3], 'X-Admin-Session')).toBe('temporary-session-token');
    expect(getHeader(requests[4], 'X-Admin-Session')).toBeUndefined();
    expect(requests.every((request) => getHeader(request, 'X-Admin-Key') === undefined)).toBe(true);
  });

  it('sends the token for revocation, then clears it from the client', async () => {
    setAdminSessionToken('temporary-session-token');

    await newsApi.revokeAdminSession();

    expect(requests[0].method).toBe('delete');
    expect(getHeader(requests[0], 'X-Admin-Session')).toBe('temporary-session-token');
    clearAdminSessionToken();

    await api.post('/ingestion/refresh');
    expect(getHeader(requests[1], 'X-Admin-Session')).toBeUndefined();
  });
});
