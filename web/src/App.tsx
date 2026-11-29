// The frame every screen sits in: header + the routed screen.
import { Outlet } from 'react-router';

import { AppHeader } from './components/AppHeader';

export function App() {
  return (
    <div className="min-h-screen bg-ground font-sans text-ink">
      <AppHeader />
      <Outlet />
    </div>
  );
}
