/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Product name shown in the merchant panel and on the sign-in page. */
  readonly VITE_APP_NAME?: string;
  /** "1" for the public online demo (demo notice and sign-in hint). */
  readonly VITE_DEMO_MODE?: string;
  readonly VITE_DEMO_EMAIL?: string;
  readonly VITE_DEMO_PASSWORD?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
