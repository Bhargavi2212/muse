// The Start screen's "Existing register (optional)" (02 §4.1, Main mockup): the sources loaded in the store
// with their row counts, and "Load a CSV" (catalog,field,value,source) through POST /register/load. Rows are
// added beside the sources already there; sealed rows load only from the CLI (CLAUDE.md §2.5).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef } from 'react';

import { useAdapter } from '../data';
import { count } from '../lib/format';

export function RegisterPanel(props: { readOnly: boolean }) {
  const adapter = useAdapter();
  const queryClient = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  // replay holds no register: say so rather than "No register loaded" (the recorded run may have had one)
  const sources = useQuery({
    queryKey: ['register'],
    queryFn: () => adapter.getRegister(),
    enabled: !props.readOnly,
  });
  const load = useMutation({
    mutationFn: (f: File) => adapter.loadRegister('csv', f),
    onSettled: async () => {
      if (file.current) file.current.value = '';
      await queryClient.invalidateQueries({ queryKey: ['register'] });
      await queryClient.invalidateQueries({ queryKey: ['estimate'] }); // "sheets with a register row"
    },
  });
  const list = sources.data ?? [];

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-border bg-surface px-5 py-4">
      <div className="min-w-0">
        {list.length ? (
          list.map((s) => (
            <div key={s.source} className="text-[15px] font-semibold">
              {s.source === 'sealed' ? 'Sealed eval records (loaded after the sealed lock)' : s.source}{' '}
              <span className="mono text-[13px] font-normal text-muted">
                · {count(s.rows)} rows, {count(s.catalogs)} motors
              </span>
            </div>
          ))
        ) : (
          <div className="text-[15px] font-semibold">
            {props.readOnly
              ? 'Replay: the register is not part of this replay'
              : sources.isPending
                ? 'Loading…'
                : 'No register loaded'}
          </div>
        )}
        <div className="mt-0.5 text-sm text-muted">
          Compared field by field. The 200 sealed records join only after the sealed eval is locked.
        </div>
        {load.isSuccess && (
          <p role="status" className="m-0 mt-1.5 text-sm text-accepted">
            Loaded {count(load.data.rows)} rows for {count(load.data.catalogs)} motors.
          </p>
        )}
        {load.isError && (
          <p role="alert" className="m-0 mt-1.5 text-sm text-danger">
            {load.error instanceof Error ? load.error.message : String(load.error)}
          </p>
        )}
      </div>
      <label
        className={`rounded-lg border border-control bg-surface px-3.5 py-2.5 text-sm text-ink ${
          props.readOnly || load.isPending ? 'cursor-not-allowed opacity-50' : 'cursor-pointer'
        } focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent`}
      >
        {load.isPending ? 'Loading…' : 'Load a CSV'}
        <input
          ref={file}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          disabled={props.readOnly || load.isPending}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) load.mutate(f);
          }}
        />
      </label>
    </div>
  );
}
