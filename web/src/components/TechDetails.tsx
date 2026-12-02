// "Show technical details" (PHASE-4-plain-language rule 3): run ids, prompt version, tokens, tool names, hashes
// and file names, closed by default on every screen. Nothing is removed, only moved one click deeper.
import type { ReactNode } from 'react';

export function TechDetails({
  children,
  label = 'Show technical details',
  className = '',
}: {
  children: ReactNode;
  label?: string;
  className?: string;
}) {
  return (
    <details data-tech-details className={`text-[13px] text-muted ${className}`}>
      <summary className="cursor-pointer select-none">{label}</summary>
      <div className="mt-2 flex flex-col gap-2">{children}</div>
    </details>
  );
}
