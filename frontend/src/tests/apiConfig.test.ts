import { describe, expect, it } from 'vitest';
import { resolveApiBaseUrl } from '../services/api';

describe('resolveApiBaseUrl', () => {
  it('returns /api/v1 fallback in non-strict local development when env var is missing', () => {
    expect(resolveApiBaseUrl(undefined)).toBe('/api/v1');
    expect(resolveApiBaseUrl('')).toBe('/api/v1');
    expect(resolveApiBaseUrl('   ')).toBe('/api/v1');
  });

  it('normalizes full backend URL with or without /api/v1 and strips trailing slashes', () => {
    expect(resolveApiBaseUrl('https://newslens-api-w81u.onrender.com')).toBe(
      'https://newslens-api-w81u.onrender.com/api/v1',
    );
    expect(resolveApiBaseUrl('https://newslens-api-w81u.onrender.com///')).toBe(
      'https://newslens-api-w81u.onrender.com/api/v1',
    );
    expect(resolveApiBaseUrl('https://newslens-api-w81u.onrender.com/api/v1')).toBe(
      'https://newslens-api-w81u.onrender.com/api/v1',
    );
    expect(resolveApiBaseUrl('https://newslens-api-w81u.onrender.com/api/v1/')).toBe(
      'https://newslens-api-w81u.onrender.com/api/v1',
    );
  });

  it('never duplicates /api/v1 when already present', () => {
    const resolved = resolveApiBaseUrl('https://newslens-api-w81u.onrender.com/api/v1', {
      strictProd: true,
    });
    expect(resolved).toBe('https://newslens-api-w81u.onrender.com/api/v1');
    expect(resolved.match(/\/api\/v1/g)).toHaveLength(1);
  });

  it('fails fast in strict production mode when missing, relative, http, or localhost', () => {
    expect(() => resolveApiBaseUrl(undefined, { strictProd: true })).toThrow(
      /VITE_API_BASE_URL is required/,
    );
    expect(() => resolveApiBaseUrl('/api/v1', { strictProd: true })).toThrow(
      /absolute HTTPS URL/,
    );
    expect(() =>
      resolveApiBaseUrl('http://newslens-api-w81u.onrender.com/api/v1', { strictProd: true }),
    ).toThrow(/must use https:/);
    expect(() =>
      resolveApiBaseUrl('https://localhost:8000/api/v1', { strictProd: true }),
    ).toThrow(/cannot target localhost/);
    expect(() =>
      resolveApiBaseUrl('ftp://newslens-api-w81u.onrender.com', { strictProd: true }),
    ).toThrow(/Invalid VITE_API_BASE_URL/);
  });
});
