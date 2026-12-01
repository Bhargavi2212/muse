import { describe, expect, it } from 'vitest';

import { noticeFor } from './notices';

describe('vendor notices', () => {
  it('Baldor has its terms §2 notice; a vendor without one has none (PageView then shows no render)', () => {
    expect(noticeFor('Baldor')?.terms).toMatch(/^Permission to use, copy and distribute the documentation/);
    expect(noticeFor('Baldor')?.termsUrl).toBe('https://www.baldor.com/legal/terms-of-use');
    expect(noticeFor('WEG')).toBeNull();
    expect(noticeFor(null)).toBeNull();
  });
});
