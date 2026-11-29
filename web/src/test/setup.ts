// Testing Library cleans up after each test itself (vitest globals are on).
import '@testing-library/jest-dom/vitest';
import { ReadableStream, TransformStream, WritableStream } from 'node:stream/web';

// vitest's vm pool (needed on Node 26, see vite.config.ts) doesn't expose the Web Streams MSW uses
const g = globalThis as Record<string, unknown>;
g.WritableStream ??= WritableStream;
g.ReadableStream ??= ReadableStream;
g.TransformStream ??= TransformStream;
