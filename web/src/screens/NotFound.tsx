// A path no screen serves (also an unknown /sheet/:id in replay). Plain text, no invented content.
import { Link } from 'react-router';

export function NotFound() {
  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-3 px-4 py-9 sm:px-7">
      <h1 className="m-0 text-[28px] tracking-tight">Nothing here</h1>
      <p className="m-0 text-[15px] text-muted">
        This page doesn't exist. <Link to="/">Go to the start</Link>.
      </p>
    </main>
  );
}
