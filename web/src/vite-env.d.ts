/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** The local API (default http://127.0.0.1:8000, `backlog serve`). */
  readonly VITE_API_BASE?: string;
  /** Live: the run to open when none was opened before on this browser. */
  readonly VITE_DEFAULT_RUN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
