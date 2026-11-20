/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Product name shown in the merchant panel and on the sign-in page. */
  readonly VITE_APP_NAME?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
