import * as React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, TWO_FACTOR_REQUIRED_EVENT } from '../api/client';
import type { CurrentUser, OrganizationChoice, OrganizationsResponse, Store } from '../api/types';
import { can, type Permission } from './permissions';

/** Stable empty list, so the memoized session value does not change on every render. */
const NO_ORGANIZATIONS: OrganizationChoice[] = [];

interface SessionValue {
  user: CurrentUser | null;
  loading: boolean;
  organizations: OrganizationChoice[];
  organization: OrganizationChoice | null;
  /** The organization requires two-step verification that this session did not use. */
  twoFactorBlocked: boolean;
  selectOrganization: (organizationId: string) => Promise<void>;
  stores: Store[];
  store: Store | null;
  selectStore: (storeId: string) => void;
  can: (permission: Permission) => boolean;
  logout: () => Promise<void>;
}

const SessionContext = React.createContext<SessionValue | null>(null);

const storeKey = (organizationId: string) => `commerce.store.${organizationId}`;

async function loadUser(): Promise<CurrentUser | null> {
  try {
    return await api<CurrentUser>('/api/v1/identity/auth/me/');
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return null;
    throw error;
  }
}

/** Shared by the panel and the sign-in page: `null` means "not signed in". */
export const currentUserQuery = { queryKey: ['session', 'user'], queryFn: loadUser, staleTime: 60_000 };

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const userQuery = useQuery(currentUserQuery);
  const user = userQuery.data ?? null;

  const organizationsQuery = useQuery({
    queryKey: ['session', 'organizations'],
    queryFn: () => api<OrganizationsResponse>('/api/v1/identity/auth/organizations/'),
    enabled: !!user,
  });
  const organizations = organizationsQuery.data?.organizations ?? NO_ORGANIZATIONS;
  const organization =
    organizations.find((item) => item.id === organizationsQuery.data?.selected_organization_id) ?? null;
  const twoFactorBlocked = !!organization?.requires_two_factor && !user?.two_factor;

  // An owner can turn the rule on while this session is open: reload, then show the setup page.
  React.useEffect(() => {
    const reload = () => void queryClient.invalidateQueries({ queryKey: ['session'] });
    window.addEventListener(TWO_FACTOR_REQUIRED_EVENT, reload);
    return () => window.removeEventListener(TWO_FACTOR_REQUIRED_EVENT, reload);
  }, [queryClient]);

  const storesQuery = useQuery({
    queryKey: ['org', organization?.id, 'stores'],
    queryFn: () => api<Store[]>('/api/v1/stores/'),
    enabled: !!organization && !twoFactorBlocked,
  });
  const stores = React.useMemo(() => storesQuery.data ?? [], [storesQuery.data]);

  const [storeId, setStoreId] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (!organization) return;
    const remembered = localStorage.getItem(storeKey(organization.id));
    setStoreId(remembered);
  }, [organization]);
  const store = stores.find((item) => item.id === storeId) ?? stores[0] ?? null;

  const selectMutation = useMutation({
    mutationFn: (organizationId: string) =>
      api('/api/v1/identity/auth/organizations/select/', {
        method: 'POST',
        body: { organization_id: organizationId },
      }),
    onSuccess: async () => {
      // Every tenant-scoped query must reload for the new organization.
      queryClient.removeQueries({ queryKey: ['org'] });
      await queryClient.invalidateQueries({ queryKey: ['session', 'organizations'] });
    },
  });

  const value = React.useMemo<SessionValue>(
    () => ({
      user,
      loading: userQuery.isPending || (!!user && organizationsQuery.isPending),
      organizations,
      organization,
      twoFactorBlocked,
      selectOrganization: async (organizationId) => {
        await selectMutation.mutateAsync(organizationId);
      },
      stores,
      store,
      selectStore: (id) => {
        if (organization) localStorage.setItem(storeKey(organization.id), id);
        setStoreId(id);
      },
      can: (permission) => can(organization?.role, permission),
      logout: async () => {
        // Ends the Django session, then Keycloak's single sign-on session (which redirects to /sign-in).
        const { logout_url: logoutUrl } = await api<{ logout_url: string }>('/api/v1/identity/auth/logout/', { method: 'POST' });
        queryClient.clear();
        window.location.assign(logoutUrl);
      },
    }),
    [user, userQuery.isPending, organizationsQuery.isPending, organizations, organization, twoFactorBlocked, stores, store, selectMutation, queryClient],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionValue {
  const value = React.useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider.');
  return value;
}
