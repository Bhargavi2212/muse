// Server state through TanStack Query (07 §7: no global store library). Keys are shared so a resolve can
// invalidate the queue, the run summary and the header's queue count together.
import { useQuery } from '@tanstack/react-query';

import type { QueueFilter } from '../data/adapter';
import { useAdapter } from '../data';

export const keys = {
  run: (runId: string) => ['run', runId] as const,
  queue: (runId: string, filter: QueueFilter = {}) => ['queue', runId, filter] as const,
  budget: ['budget'] as const,
  defaultRun: ['defaultRun'] as const,
};

export function useDefaultRunId() {
  const adapter = useAdapter();
  return useQuery({ queryKey: keys.defaultRun, queryFn: () => adapter.defaultRunId() });
}

export function useRun(runId: string | null | undefined) {
  const adapter = useAdapter();
  return useQuery({
    queryKey: keys.run(runId ?? ''),
    queryFn: () => adapter.getRun(runId!),
    enabled: !!runId,
    // a live run's status and totals move while it runs (pause, resume, budget stop)
    refetchInterval: (query) =>
      adapter.mode === 'live' && ['running', 'paused'].includes(query.state.data?.status ?? '')
        ? 3_000
        : false,
  });
}

export function useQueue(runId: string | null | undefined, filter: QueueFilter = {}) {
  const adapter = useAdapter();
  return useQuery({
    queryKey: keys.queue(runId ?? '', filter),
    queryFn: () => adapter.getQueue(runId!, filter),
    enabled: !!runId,
  });
}

export function useBudget() {
  const adapter = useAdapter();
  return useQuery({ queryKey: keys.budget, queryFn: () => adapter.getBudget(), refetchInterval: 15_000 });
}
