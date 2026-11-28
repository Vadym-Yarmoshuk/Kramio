import type { StorybookConfig } from '@storybook/react-vite';

const config: StorybookConfig = {
  stories: ['../src/**/*.stories.@(ts|tsx)'],
  framework: { name: '@storybook/react-vite', options: {} },
  // The app's vite.config.ts builds two HTML entries (panel, storefront) with a manifest;
  // Storybook builds its own page, so those settings are removed here.
  viteFinal: (config) => {
    if (config.build?.rollupOptions) delete config.build.rollupOptions.input;
    if (config.build) config.build.manifest = false;
    return config;
  },
};

export default config;
