/**
 * Security and URL sanitization utilities for NewsLens India.
 *
 * Protects against XSS via javascript:, data:, or vbscript: URLs
 * when rendering links to upstream news publishers and external sources.
 */

const SAFE_PROTOCOLS = new Set(['http:', 'https:', 'mailto:']);

/**
 * Checks whether a URL begins with a safe protocol (http, https, mailto)
 * or is an internal root-relative path.
 */
export function isSafeUrl(url: string | null | undefined): boolean {
  if (!url || typeof url !== 'string') {
    return false;
  }
  const trimmed = url.trim();
  if (!trimmed) {
    return false;
  }

  // Allow relative URLs starting with / (excluding protocol-relative //)
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) {
    return true;
  }

  // Allow internal hash anchors
  if (trimmed.startsWith('#')) {
    return true;
  }

  try {
    const parsed = new URL(trimmed);
    return SAFE_PROTOCOLS.has(parsed.protocol.toLowerCase());
  } catch {
    // If URL parsing fails, reject as unsafe
    return false;
  }
}

/**
 * Sanitizes an untrusted URL, returning a fallback if it uses a dangerous protocol.
 */
export function sanitizeUrl(url: string | null | undefined, fallback = '#'): string {
  if (!url || typeof url !== 'string') {
    return fallback;
  }
  return isSafeUrl(url) ? url.trim() : fallback;
}
