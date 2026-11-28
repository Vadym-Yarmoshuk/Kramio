// Entry of the public storefront app (storefront.html). It shares the theme, translations
// and API client with the panel, but not the panel's pages, Data Grid or charts.
import { mountApp } from '../app/bootstrap';
import { storefrontRouter } from './router';

mountApp(storefrontRouter);
