// A cause's pattern line in the review queue (02 §4.3, Phase 4 U3): "{label}: N of M sheets", and the pattern
// action: "Apply Ember's choice to all N" (confirm dialog with the count and 3 example cards) → every open card
// of the pattern is accepted, one audit row per flag with a shared bulk id; then "applied to N · Undo".
// Disabled in replay (read-only).
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useState } from 'react';

import { useAdapter } from '../data';
import type { QueueCause, QueueOut } from '../data/types';
import { fieldLabel } from '../lib/fields';
import { causePlain } from '../lib/plain';
import { count } from '../lib/format';
import { ConfirmDialog } from './ConfirmDialog';

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function PatternLine(props: {
  runId: string;
  type: QueueOut['groups'][number]['type'];
  cause: QueueCause;
  readOnly: boolean;
}) {
  const adapter = useAdapter();
  const queryClient = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const c = props.cause;
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['queue'] });
    await queryClient.invalidateQueries({ queryKey: ['sheet'] });
    await queryClient.invalidateQueries({ queryKey: ['run'] });
  };
  const apply = useMutation({
    mutationFn: () =>
      adapter.resolvePattern({ run: props.runId, type: props.type, cause: c.cause, action: 'accept' }),
    onSuccess: async () => {
      setConfirm(false);
      await refresh();
    },
  });
  const undo = useMutation({
    mutationFn: (bulkId: string) => adapter.undoPattern(bulkId),
    onSettled: refresh,
  });
  const { reset } = apply;
  const close = useCallback(() => {
    reset();
    setConfirm(false);
  }, [reset]);
  const link =
    'cursor-pointer border-0 bg-transparent p-0 text-[12.5px] text-accent underline underline-offset-2 disabled:cursor-not-allowed disabled:text-muted-2 disabled:no-underline';

  return (
    <div className="px-3.5 pt-1 pb-1.5 text-[12.5px] leading-[1.4] text-muted">
      {/* PHASE-4-plain-language §2: "Nameplate and spec page disagree · on 451 sheets" */}
      <b className="text-ink">{causePlain(c.cause, c.label)}</b> · on{' '}
      <span className="mono" title={`${count(c.sheets_with_cause)} of ${count(c.sheets_in_run)} sheets`}>
        {count(c.sheets_with_cause)}
      </span>{' '}
      sheets
      <div className="mt-0.5">
        {c.n_items >= 1 && (
          <button type="button" className={link} disabled={props.readOnly} onClick={() => setConfirm(true)}>
            Accept Ember&apos;s choice for all {count(c.n_items)} like this
          </button>
        )}
        {c.applied && (
          <span className={c.n_items >= 1 ? 'ml-2' : undefined}>
            applied to {count(c.applied.n_items)}
            {c.applied.undoable ? (
              <>
                {' · '}
                <button
                  type="button"
                  className={link}
                  disabled={props.readOnly || undo.isPending}
                  onClick={() => undo.mutate(c.applied!.bulk_id)}
                >
                  Undo
                </button>
              </>
            ) : (
              ' · cards reviewed since, so no undo'
            )}
          </span>
        )}
        {undo.isError && (
          <p role="alert" className="m-0 mt-1 text-danger">
            {message(undo.error)}
          </p>
        )}
      </div>
      {confirm && (
        <ConfirmDialog
          title={`Apply Ember's choice to all ${count(c.n_items)} cards?`}
          confirmLabel={`Yes, accept ${count(c.n_items)}`}
          busy={apply.isPending}
          busyLabel="Applying…"
          busyNote="Sent: accepting every open card of this pattern."
          error={apply.isError ? message(apply.error) : null}
          onConfirm={() => apply.mutate()}
          onCancel={close}
        >
          <p className="m-0">
            Every open card of <b className="text-ink">{c.label}</b> gets Ember&apos;s value. Each flag gets
            its own audit row; one Undo puts all of them back.
          </p>
          <ul className="mono m-0 mt-2 list-none p-0 text-[12.5px] text-ink">
            {c.items.slice(0, 3).map((i) => (
              <li key={i.key}>
                {i.catalog} · {fieldLabel(i.field)}: {i.chosen_value || '(blank)'}
                {i.other_value && ` (other: ${i.other_value})`}
              </li>
            ))}
          </ul>
          {c.n_items > 3 && <p className="m-0 mt-1">… and {count(c.n_items - 3)} more.</p>}
        </ConfirmDialog>
      )}
    </div>
  );
}
