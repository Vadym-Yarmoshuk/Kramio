// Generates TypeScript types and typed endpoint functions from the backend OpenAPI schema.
// Regenerate after API changes:  just api-types  (or: npm run api:generate)
import { defineConfig } from 'orval';

export default defineConfig({
  kramio: {
    input: { target: './openapi.json' },
    output: {
      mode: 'tags-split',
      target: 'src/api/generated/endpoints',
      schemas: 'src/api/generated/model',
      client: 'fetch',
      clean: true,
      prettier: false,
      override: {
        // Generated functions call our client, so CSRF and DRF error handling stay in one place.
        mutator: { path: 'src/api/fetcher.ts', name: 'orvalFetch' },
        // Functions resolve to the response body (errors throw ApiError), like api().
        fetch: { includeHttpResponseReturnType: false },
      },
    },
  },
});
