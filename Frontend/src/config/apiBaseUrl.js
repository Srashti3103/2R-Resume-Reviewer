import { isIP } from 'node:net';

function invalidApiBaseUrl(reason) {
  throw new Error(`Invalid production VITE_API_BASE_URL: ${reason}.`);
}

function isLoopbackHostname(hostname) {
  const normalized = hostname.toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '');
  if (normalized === 'localhost' || normalized.endsWith('.localhost')) return true;
  if (isIP(normalized) === 4) return normalized.startsWith('127.');
  if (isIP(normalized) !== 6) return false;
  if (normalized === '::1') return true;

  // URL canonicalizes IPv4-mapped IPv6 addresses to two hexadecimal groups.
  if (normalized.startsWith('::ffff:')) {
    const groups = normalized.slice('::ffff:'.length).split(':');
    if (groups.length === 2 && groups.every((group) => /^[\da-f]{1,4}$/i.test(group))) {
      const ipv4 = (Number.parseInt(groups[0], 16) << 16) | Number.parseInt(groups[1], 16);
      return (ipv4 >>> 24) === 127;
    }
  }
  return false;
}

/** Validate the public API base URL embedded in a production frontend build. */
export function validateProductionApiBaseUrl(value) {
  if (typeof value !== 'string' || value.length === 0 || value.trim() !== value) {
    invalidApiBaseUrl('set an absolute HTTPS URL');
  }

  let url;
  try {
    url = new URL(value);
  } catch {
    invalidApiBaseUrl('set a valid absolute HTTPS URL');
  }

  if (url.protocol !== 'https:') {
    invalidApiBaseUrl('HTTPS is required');
  }
  if (url.username || url.password) {
    invalidApiBaseUrl('embedded credentials are not allowed');
  }
  if (isLoopbackHostname(url.hostname)) {
    invalidApiBaseUrl('localhost and loopback addresses are not allowed');
  }
  if (url.search || url.hash) {
    invalidApiBaseUrl('query strings and fragments are not allowed');
  }

  return url.toString();
}
