import * as React from 'react';
import type { Decorator, Preview } from '@storybook/react-vite';
import { useColorScheme } from '@mui/material/styles';
import { MemoryRouter } from 'react-router';
import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/inter/800.css';
import i18n from '../src/i18n';
import { panelSetup } from '../src/admin/panelSetup';
import AppProviders from '../src/app/AppProviders';

/** Applies the toolbar's theme (White or Black) like the app's theme menu does. */
function ColorScheme({ scheme }: { scheme: 'light' | 'dark' }) {
  const { setMode } = useColorScheme();
  React.useEffect(() => setMode(scheme), [scheme, setMode]);
  return null;
}

/**
 * The app's own providers (theme with the panel's extras, translations, queries,
 * notifications, dialogs), plus a router for components with links. Stories never call
 * the API.
 */
const withApp: Decorator = (Story, context) => {
  const scheme = context.globals.scheme === 'dark' ? 'dark' : 'light';
  const language = context.globals.locale === 'pl' ? 'pl' : 'en';
  React.useEffect(() => {
    void i18n.changeLanguage(language);
  }, [language]);
  return (
    <AppProviders {...panelSetup}>
      <ColorScheme scheme={scheme} />
      <MemoryRouter>
        <Story />
      </MemoryRouter>
    </AppProviders>
  );
};

const preview: Preview = {
  decorators: [withApp],
  globalTypes: {
    scheme: {
      description: 'Theme',
      toolbar: {
        title: 'Theme',
        icon: 'mirror',
        items: [
          { value: 'light', title: 'White' },
          { value: 'dark', title: 'Black' },
        ],
        dynamicTitle: true,
      },
    },
    locale: {
      description: 'Language',
      toolbar: {
        title: 'Language',
        icon: 'globe',
        items: [
          { value: 'en', title: 'English' },
          { value: 'pl', title: 'Polski' },
        ],
        dynamicTitle: true,
      },
    },
  },
  initialGlobals: { scheme: 'light', locale: 'en' },
  parameters: {
    layout: 'padded',
    controls: { expanded: true },
  },
};

export default preview;
