// Third-party data notices (Bhargavi, Nov 30; eval/NOTICE.md, README "Third-party data"). The vendor's
// copyright notice is shown in full in the site footer and beside every page render of that vendor's sheets.
// Baldor: baldor.com/legal/terms-of-use §2, quoted verbatim (read Nov 30, 2026).

export interface VendorNotice {
  copyright: string;
  terms: string;
  termsUrl: string;
}

export const NOTICES: Record<string, VendorNotice> = {
  Baldor: {
    copyright: 'Copyright © 2018 ABB Motors and Mechanical Inc. All Rights Reserved.',
    terms:
      'Permission to use, copy and distribute the documentation published by ABB Group on this World Wide Web ' +
      'server is hereby granted on the condition that each copy contains this copyright notice in its entirety ' +
      'and that no part of the documentation is used for commercial purposes but restricted to use for ' +
      'information purposes within an organization.',
    termsUrl: 'https://www.baldor.com/legal/terms-of-use',
  },
};

export const USE_STATEMENT =
  'Vendor datasheet data and page renders are used here for non-commercial evaluation only. Each sheet links to its source.';

export function noticeFor(vendor: string | null | undefined): VendorNotice | null {
  return (vendor && NOTICES[vendor]) || null;
}
