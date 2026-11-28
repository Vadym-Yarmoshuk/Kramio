import i18n from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import { initReactI18next } from 'react-i18next';
import { enUS as coreEn, plPL as corePl } from '@mui/material/locale';
import en from './locales/en.json';
import pl from './locales/pl.json';

/**
 * To add a language: add `locales/<code>.json` with the same keys as en.json,
 * register it in `resources` and `LANGUAGES`, and map its MUI locales below.
 */
export const LANGUAGES = [
  { code: 'en', label: 'English', intl: 'en-GB' },
  { code: 'pl', label: 'Polski', intl: 'pl-PL' },
] as const;

export type LanguageCode = (typeof LANGUAGES)[number]['code'];

/** MUI core texts for both apps. The panel adds Data Grid texts (src/admin/panelSetup.ts). */
export const MUI_LOCALES: Record<LanguageCode, object[]> = {
  en: [coreEn],
  pl: [corePl],
};

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en }, pl: { translation: pl } },
    supportedLngs: LANGUAGES.map((language) => language.code),
    fallbackLng: 'en',
    nonExplicitSupportedLngs: true,
    interpolation: { escapeValue: false }, // React already escapes output.
    detection: {
      order: ['localStorage', 'navigator'],
      lookupLocalStorage: 'commerce.language',
      caches: ['localStorage'],
    },
  });

export function currentLanguage(): LanguageCode {
  const code = (i18n.resolvedLanguage ?? 'en').slice(0, 2);
  return (LANGUAGES.some((language) => language.code === code) ? code : 'en') as LanguageCode;
}

export function intlLocale(): string {
  return LANGUAGES.find((language) => language.code === currentLanguage())?.intl ?? 'en-GB';
}

export default i18n;
