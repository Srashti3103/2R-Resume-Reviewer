import { afterEach, beforeAll } from 'vitest';
import { cleanup } from '@testing-library/react';

beforeAll(() => {
  globalThis.requestAnimationFrame = (callback) => setTimeout(callback, 0);
  globalThis.cancelAnimationFrame = (timer) => clearTimeout(timer);
  window.scrollTo = () => {};
});

afterEach(() => cleanup());
