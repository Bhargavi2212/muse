// A vendor's copyright notice in full, with the use statement and the source link (eval/NOTICE.md).
// Shown in the footer and beside every page render.
import { USE_STATEMENT, type VendorNotice as Notice } from '../lib/notices';

export function VendorNotice(props: {
  notice: Notice;
  sourceUrl?: string | null;
  /** kept for callers; the notice now always reads as one small grey footnote (Bhargavi, Dec 1) */
  compact?: boolean;
  footnote?: boolean;
}) {
  const { notice } = props;
  return (
    <p className="m-0 text-[12.5px] leading-snug text-muted">
      {notice.copyright} {notice.terms} (
      <a href={notice.termsUrl} target="_blank" rel="noreferrer" className="underline underline-offset-2">
        terms of use
      </a>
      ) {USE_STATEMENT}
      {props.sourceUrl && (
        <>
          {' '}
          Source:{' '}
          <a
            href={props.sourceUrl}
            target="_blank"
            rel="noreferrer"
            className="break-all underline underline-offset-2"
          >
            {props.sourceUrl}
          </a>
        </>
      )}
    </p>
  );
}
