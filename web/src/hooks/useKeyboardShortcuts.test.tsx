import { render } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { useKeyboardShortcuts } from './useKeyboardShortcuts';

function Harness({ map, enabled = true }: { map: Record<string, () => void>; enabled?: boolean }) {
  useKeyboardShortcuts(map, enabled);
  return <input aria-label="edit value" />;
}

describe('useKeyboardShortcuts', () => {
  it('calls the action for a key, case-insensitive for letters', async () => {
    const accept = vi.fn();
    const next = vi.fn();
    render(<Harness map={{ a: accept, ArrowRight: next }} />);
    await userEvent.keyboard('A');
    await userEvent.keyboard('{ArrowRight}');
    expect(accept).toHaveBeenCalledTimes(1);
    expect(next).toHaveBeenCalledTimes(1);
  });

  it('ignores typing in a field, modifier combos and a disabled map', async () => {
    const accept = vi.fn();
    const { getByLabelText, rerender } = render(<Harness map={{ a: accept }} />);
    await userEvent.type(getByLabelText('edit value'), 'a');
    await userEvent.keyboard('{Control>}a{/Control}');
    expect(accept).not.toHaveBeenCalled();
    rerender(<Harness map={{ a: accept }} enabled={false} />);
    (document.activeElement as HTMLElement).blur();
    await userEvent.keyboard('a');
    expect(accept).not.toHaveBeenCalled();
  });
});

describe('useKeyboardShortcuts behind a modal', () => {
  it('does nothing while a modal dialog is open (a confirm step owns the keyboard)', async () => {
    const accept = vi.fn();
    const { rerender } = render(<Harness map={{ a: accept }} />);
    rerender(
      <>
        <Harness map={{ a: accept }} />
        <div role="dialog" aria-modal="true" />
      </>,
    );
    (document.activeElement as HTMLElement).blur();
    await userEvent.keyboard('a');
    expect(accept).not.toHaveBeenCalled();
  });
});

describe('useKeyboardShortcuts held keys', () => {
  it('does not repeat an action while a key is held (each accept is a write)', async () => {
    const accept = vi.fn();
    render(<Harness map={{ a: accept }} />);
    await userEvent.keyboard('{a>3/}'); // pressed, held for two repeats, released
    expect(accept).toHaveBeenCalledTimes(1);
  });
});
