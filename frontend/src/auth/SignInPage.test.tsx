import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import AppTheme from '../theme/AppTheme';
import SignInPage from './SignInPage';

function renderAt(url: string) {
  // Not signed in: the session endpoint answers 401.
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>().mockResolvedValue(new Response(JSON.stringify({ detail: 'Not authenticated.' }), { status: 401 })),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter([{ path: '/sign-in', element: <SignInPage /> }], { initialEntries: [url] });
  render(
    <AppTheme>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </AppTheme>,
  );
}

const loginLink = () => screen.getByRole('link', { name: /continue with single sign-on/i });

describe('SignInPage', () => {
  it('starts the Keycloak login and returns to the requested page', () => {
    renderAt('/sign-in?next=/orders');

    expect(loginLink()).toHaveAttribute('href', '/api/v1/identity/auth/login/?next=%2Forders');
  });

  it.each(['//evil.example/phish', 'https://evil.example/', 'javascript:alert(1)'])(
    'ignores an off-site next=%s (open redirect protection)',
    (next) => {
      renderAt(`/sign-in?next=${encodeURIComponent(next)}`);

      expect(loginLink()).toHaveAttribute('href', '/api/v1/identity/auth/login/?next=%2F');
    },
  );

  it('shows an error after a failed login', () => {
    renderAt('/sign-in?login=failed');

    expect(screen.getByRole('alert')).toHaveTextContent(/sign-in failed/i);
  });
});
