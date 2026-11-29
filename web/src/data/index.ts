// One adapter per build: `npm run build:replay` (mode "replay") reads the recorded run; otherwise live.
import { createContext, useContext } from 'react';

import type { DataAdapter } from './adapter';
import { liveAdapter } from './liveAdapter';
import { createReplayAdapter } from './replayAdapter';

export function defaultAdapter(): DataAdapter {
  return import.meta.env.MODE === 'replay' ? createReplayAdapter() : liveAdapter;
}

export const AdapterContext = createContext<DataAdapter | null>(null);

export function useAdapter(): DataAdapter {
  const adapter = useContext(AdapterContext);
  if (!adapter) throw new Error('useAdapter outside <AdapterContext.Provider>');
  return adapter;
}
