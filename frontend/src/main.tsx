// Entry of the merchant panel app (index.html). The storefront starts from storefront/main.tsx.
import { panelSetup } from './admin/panelSetup';
import { mountApp } from './app/bootstrap';
import { router } from './app/router';

mountApp(router, panelSetup);
