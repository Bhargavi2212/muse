// 07 §7 routes: /start /run/:id /queue /sheet/:id /export (/evidence comes in Phase 4, no placeholder).
// Each screen is added here by the unit that builds it (Phase 3 U7-U10); until then a path shows "not found".
import type { RouteObject } from 'react-router';

import { App } from './App';
import { NotFound } from './screens/NotFound';

export const routes: RouteObject[] = [
  {
    path: '/',
    element: <App />,
    children: [{ path: '*', element: <NotFound /> }],
  },
];
