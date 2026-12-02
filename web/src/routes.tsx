// 07 §7 routes: /start /run/:id /queue /sheet/:id /export /evidence (Phase 4 U8).
// Each screen is added here by the unit that builds it (Phase 3 U7-U10).
import type { RouteObject } from 'react-router';

import { App } from './App';
import { CheckResult } from './screens/CheckResult';
import { Evidence } from './screens/Evidence';
import { Export } from './screens/Export';
import { LiveRun, RunRedirect } from './screens/LiveRun';
import { NotFound } from './screens/NotFound';
import { ReviewQueue } from './screens/ReviewQueue';
import { SheetDetail } from './screens/SheetDetail';
import { StartRun } from './screens/StartRun';

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <App />,
    children: [
      { index: true, element: <RunRedirect root /> },
      { path: 'start', element: <StartRun /> },
      { path: 'run', element: <RunRedirect /> },
      { path: 'run/:runId', element: <LiveRun /> },
      { path: 'queue', element: <ReviewQueue /> },
      { path: 'sheet/:sheetId', element: <SheetDetail /> },
      { path: 'export', element: <Export /> },
      { path: 'evidence', element: <Evidence /> },
      { path: 'check/:runId', element: <CheckResult /> },
      { path: '*', element: <NotFound /> },
    ],
  },
];
