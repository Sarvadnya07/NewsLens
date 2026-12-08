import { describe, it, expect } from 'vitest';
import { isSafeUrl, sanitizeUrl } from './security';

describe('Frontend URL Security Sanitization', () => {
  it('allows valid https and http URLs', () => {
    expect(isSafeUrl('https://thehindu.com/news/national')).toBe(true);
    expect(isSafeUrl('http://indianexpress.com/article/123')).toBe(true);
    expect(sanitizeUrl('https://example.com/feed')).toBe('https://example.com/feed');
  });

  it('allows safe relative paths and anchors', () => {
    expect(isSafeUrl('/evidence')).toBe(true);
    expect(isSafeUrl('#section1')).toBe(true);
  });

  it('rejects dangerous javascript: and data: URLs', () => {
    expect(isSafeUrl('javascript:alert(1)')).toBe(false);
    expect(isSafeUrl('JAVASCRIPT:alert(document.cookie)')).toBe(false);
    expect(isSafeUrl('data:text/html,<script>alert(1)</script>')).toBe(false);
    expect(isSafeUrl('vbscript:msgbox(1)')).toBe(false);
    expect(isSafeUrl('file:///etc/passwd')).toBe(false);
    expect(sanitizeUrl('javascript:alert(1)', '#')).toBe('#');
  });

  it('rejects protocol-relative and malformed inputs', () => {
    expect(isSafeUrl('//evil.com')).toBe(false);
    expect(isSafeUrl('')).toBe(false);
    expect(isSafeUrl(null)).toBe(false);
    expect(isSafeUrl(undefined)).toBe(false);
    expect(sanitizeUrl(null, '#')).toBe('#');
  });
});
