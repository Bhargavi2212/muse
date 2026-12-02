// A vendor's copyright notice in full, with the use statement and the source link (eval/NOTICE.md).
// Shown in the footer and beside every page render.
import { USE_STATEMENT, type VendorNotice as Notice } from '../lib/notices';

export function VendorNotice(props: {
  notice: Notice;
  sourceUrl?: string | null;
  compact?: boolean;
  /** one small grey paragraph, the size of the screen's other footnotes (the first screen's image) */
  footnote?: boolean;
}) {
  const { notice } = props;
  if (props.footnote)
    return (
      <p className="m-0 text-[12.5px] leading-snug text-muted">
        {notice.copyright} {notice.terms} (
        <a href={notice.termsUrl} target="_blank" rel="noreferrer" className="underline underline-offset-2">
          terms of use
        </a>
        ) {USE_STATEMENT}
      </p>
    );
  return (
    <div className={`text-muted ${props.compact ? 'text-[11.5px] leading-snug' : 'text-xs leading-relaxed'}`}>
      <p className="m-0">
        {notice.copyright} {notice.terms} (
        <a href={notice.termsUrl} target="_blank" rel="noreferrer" className="underline underline-offset-2">
          terms of use
        </a>
        )
      </p>
      <p className="m-0 mt-1">
        {USE_STATEMENT}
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
    </div>
  );
}
