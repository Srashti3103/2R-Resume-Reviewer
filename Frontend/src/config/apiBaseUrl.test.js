import { describe, expect, it } from 'vitest';
import { validateProductionApiBaseUrl } from './apiBaseUrl.js';

describe('validateProductionApiBaseUrl', () => {
  it.each([
    'https://api.example.test',
    'https://api.example.test/smarthire',
    'https://api.example.test:8443',
  ])('accepts a valid HTTPS API URL: %s', (value) => {
    expect(validateProductionApiBaseUrl(value)).toBe(new URL(value).toString());
  });

  it.each([undefined, '', '   '])('rejects a missing API URL: %s', (value) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow(/absolute HTTPS URL/);
  });

  it.each([
    'http://api.example.test',
    'ftp://api.example.test',
    '/api',
    'https://',
    'not a URL',
  ])('rejects a non-HTTPS or malformed URL: %s', (value) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow();
  });

  it.each([
    'https://localhost:8000',
    'https://api.localhost',
    'https://127.0.0.1:8000',
    'https://127.1:8000',
    'https://[::1]:8000',
    'https://[::ffff:127.0.0.1]:8000',
  ])('rejects localhost and loopback hosts: %s', (value) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow(/loopback addresses/);
  });

  it('rejects embedded credentials without echoing the supplied URL', () => {
    const value = 'https://private-user:private-password@api.example.test';

    let error;
    try {
      validateProductionApiBaseUrl(value);
    } catch (caught) {
      error = caught;
    }
    expect(error.message).toMatch(/embedded credentials/);
    expect(error.message).not.toContain('private-user');
    expect(error.message).not.toContain('private-password');
  });

  it.each([
    'https://api.example.test?token=private-value',
    'https://api.example.test#private-fragment',
  ])('rejects URL query strings and fragments: %s', (value) => {
    expect(() => validateProductionApiBaseUrl(value)).toThrow(/query strings and fragments/);
  });
});
