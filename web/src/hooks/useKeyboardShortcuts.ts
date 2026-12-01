// 07 §7: every shortcut in one place (queue: A / O / E / N / → and J / K). Keys typed into an input, a
// textarea or a select never trigger a shortcut, and modifier combos (Ctrl+A …) are left to the browser.
import { useEffect, useRef } from 'react';

export type ShortcutMap = Partial<Record<string, () => void>>;

export function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName);
}

/** `map` keys are KeyboardEvent.key values, lower-case for letters ("a", "j", "ArrowRight"). */
export function useKeyboardShortcuts(map: ShortcutMap, enabled = true): void {
  const latest = useRef(map);
  useEffect(() => {
    latest.current = map;
  });
  useEffect(() => {
    if (!enabled) return undefined;
    const onKey = (event: KeyboardEvent) => {
      // a held key repeats: never let that resolve item after item (each is a write)
      if (event.repeat || event.ctrlKey || event.metaKey || event.altKey || isTypingTarget(event.target))
        return;
      // a modal dialog (a confirm step) owns the keyboard: nothing behind it acts (review U3)
      if (document.querySelector('[role="dialog"][aria-modal="true"]')) return;
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
      const action = latest.current[key];
      if (action) {
        event.preventDefault();
        action();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [enabled]);
}
