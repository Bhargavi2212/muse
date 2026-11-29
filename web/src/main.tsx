import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { RouterProvider, createBrowserRouter, createHashRouter } from 'react-router';

import { AdapterContext, defaultAdapter } from './data';
import { routes } from './routes';
import './styles/tokens.css';

const adapter = defaultAdapter();
// the static replay site has no server to rewrite paths, so it routes on the hash
const router = adapter.mode === 'replay' ? createHashRouter(routes) : createBrowserRouter(routes);
const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 5_000, retry: 1 } } });

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AdapterContext.Provider value={adapter}>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </AdapterContext.Provider>
  </StrictMode>,
);
