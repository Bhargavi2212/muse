// The frame every screen sits in: header + the routed screen.
import { Outlet } from 'react-router';

import { AppHeader } from './components/AppHeader';
import { VendorNotice } from './components/VendorNotice';
import { NOTICES } from './lib/notices';

export function App() {
  return (
    <div className="min-h-screen bg-ground font-sans text-ink">
      <AppHeader />
      <Outlet />
      {/* third-party data notice in full on every screen (eval/NOTICE.md) */}
      <footer className="mx-auto mt-6 max-w-[1400px] border-t border-border px-4 py-5 sm:px-7">
        {Object.entries(NOTICES).map(([vendor, notice]) => (
          <VendorNotice key={vendor} notice={notice} />
        ))}
      </footer>
    </div>
  );
}
