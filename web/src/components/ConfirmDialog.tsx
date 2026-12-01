// The one step between a Start button and money being spent (PHASE-3-screens §2: "UI spending has a confirm
// step"). A modal: focus moves to Cancel (the safe choice) and stays inside (Tab cycles), Esc and Cancel
// close it, focus goes back to the button that opened it. Once Yes is sent it can't be cancelled: the dialog
// says so instead of pretending. The parent calls the API only from `onConfirm`.
import { useEffect, useRef } from 'react';

export function ConfirmDialog(props: {
  title: string;
  children: React.ReactNode;
  confirmLabel: string;
  busy: boolean;
  error: string | null;
  /** What the confirm button and the status line say once Yes is sent (default: a run starting). */
  busyLabel?: string;
  busyNote?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  const busy = useRef(props.busy);
  busy.current = props.busy;
  const { onCancel } = props;

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    cancel.current?.focus();
    return () => opener?.focus(); // back to the Start button that opened it
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !busy.current) onCancel();
      if (event.key === 'Tab' && box.current) {
        const buttons = [...box.current.querySelectorAll<HTMLButtonElement>('button:not([disabled])')];
        if (!buttons.length) return event.preventDefault();
        const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
        const next = event.shiftKey ? (at <= 0 ? buttons.length - 1 : at - 1) : (at + 1) % buttons.length;
        event.preventDefault();
        buttons[next]!.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[rgba(22,25,29,.45)] p-4">
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        className="w-full max-w-[460px] rounded-xl border border-border bg-surface p-6 shadow-[0_8px_30px_rgba(0,0,0,.2)]"
      >
        <h2 id="confirm-title" className="m-0 text-lg font-bold">
          {props.title}
        </h2>
        <div className="mt-2 text-sm leading-relaxed text-muted">{props.children}</div>
        {props.busy && (
          <p role="status" className="m-0 mt-3 text-sm text-ink">
            {props.busyNote ?? 'Sent: the run is starting. It can be paused from the Live run screen.'}
          </p>
        )}
        {props.error && (
          <p role="alert" className="m-0 mt-3 rounded-lg bg-register-bg px-3 py-2 text-sm text-danger">
            {props.error}
          </p>
        )}
        <div className="mt-5 flex flex-wrap justify-end gap-2.5">
          <button
            ref={cancel}
            type="button"
            disabled={props.busy}
            onClick={props.onCancel}
            className="rounded-lg border border-control bg-surface px-4 py-2.5 text-sm text-ink disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={props.busy}
            onClick={props.onConfirm}
            className="rounded-lg border border-accent bg-accent px-4 py-2.5 text-sm font-semibold text-surface disabled:opacity-60"
          >
            {props.busy ? (props.busyLabel ?? 'Starting…') : props.confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
