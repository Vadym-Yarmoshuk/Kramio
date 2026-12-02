import * as React from 'react';
import Box from '@mui/material/Box';
import CircularProgress from '@mui/material/CircularProgress';
import DashboardRoundedIcon from '@mui/icons-material/DashboardRounded';
import ReceiptLongRoundedIcon from '@mui/icons-material/ReceiptLongRounded';
import Inventory2RoundedIcon from '@mui/icons-material/Inventory2Rounded';
import CategoryRoundedIcon from '@mui/icons-material/CategoryRounded';
import WarehouseRoundedIcon from '@mui/icons-material/WarehouseRounded';
import PeopleAltRoundedIcon from '@mui/icons-material/PeopleAltRounded';
import StorefrontRoundedIcon from '@mui/icons-material/StorefrontRounded';
import ApartmentRoundedIcon from '@mui/icons-material/ApartmentRounded';
import BarChartRoundedIcon from '@mui/icons-material/BarChartRounded';
import RateReviewRoundedIcon from '@mui/icons-material/RateReviewRounded';
import { Navigate, useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import DashboardLayout from '../layout/dashboard/DashboardLayout';
import type { SidebarNavigationItem } from '../layout/dashboard/DashboardSidebar';
import { BrandLogo } from '../brand';
import { buildNavigation } from '../modules/navigation';
import { moduleNavigation } from '../modules/registry';
import type { Permission } from '../session/permissions';
import { SessionProvider, useSession } from '../session/SessionProvider';
import CommandPalette from './components/CommandPalette';
import HeaderControls from './components/HeaderControls';
import OnboardingPage from './pages/OnboardingPage';
import TwoFactorRequiredPage from './pages/TwoFactorRequiredPage';
import { DemoNotice } from '../demo';

function useNavigation(can: (permission: Permission) => boolean, platformOperator: boolean): SidebarNavigationItem[] {
  const { t } = useTranslation();
  return React.useMemo(
    () =>
      buildNavigation(
        [
          {
            key: 'sales',
            title: t('nav.sales'),
            pages: [
              { kind: 'page', id: 'overview', title: t('nav.overview'), href: '/', icon: <DashboardRoundedIcon />, end: true },
              { kind: 'page', id: 'orders', title: t('nav.orders'), href: '/orders', icon: <ReceiptLongRoundedIcon /> },
              { kind: 'page', id: 'customers', title: t('nav.customers'), href: '/customers', icon: <PeopleAltRoundedIcon /> },
              ...(can('viewReports')
                ? [{ kind: 'page' as const, id: 'reports', title: t('nav.reports'), href: '/reports', icon: <BarChartRoundedIcon /> }]
                : []),
            ],
          },
          {
            key: 'catalog',
            title: t('nav.catalog'),
            pages: [
              { kind: 'page', id: 'products', title: t('nav.products'), href: '/products', icon: <Inventory2RoundedIcon /> },
              { kind: 'page', id: 'categories', title: t('nav.categories'), href: '/categories', icon: <CategoryRoundedIcon /> },
              { kind: 'page', id: 'inventory', title: t('nav.inventory'), href: '/inventory', icon: <WarehouseRoundedIcon /> },
              { kind: 'page', id: 'reviews', title: t('nav.reviews'), href: '/reviews', icon: <RateReviewRoundedIcon /> },
            ],
          },
          {
            key: 'settings',
            title: t('nav.settings'),
            pages: [
              { kind: 'page', id: 'stores', title: t('nav.stores'), href: '/stores', icon: <StorefrontRoundedIcon /> },
              { kind: 'page', id: 'organization', title: t('nav.organization'), href: '/organization', icon: <ApartmentRoundedIcon /> },
            ],
          },
        ],
        moduleNavigation(),
        can,
        t,
        platformOperator,
      ),
    [t, can, platformOperator],
  );
}

function AdminShell() {
  const session = useSession();
  const location = useLocation();
  const navigation = useNavigation(session.can, session.user?.is_platform_operator ?? false);
  const [searching, setSearching] = React.useState(false);
  const searchable = !!session.organization && !session.twoFactorBlocked;

  // Ctrl+K (⌘K on a Mac) opens the search window from anywhere in the panel.
  React.useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (searchable && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setSearching(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [searchable]);

  if (session.loading) {
    return (
      <Box sx={{ display: 'grid', placeItems: 'center', height: '100dvh' }}>
        <CircularProgress />
      </Box>
    );
  }
  if (!session.user) {
    const next = `${location.pathname}${location.search}${location.hash}`;
    return <Navigate to={`/sign-in?next=${encodeURIComponent(next)}`} replace />;
  }
  // Invitation links from emails look like `/#invite=<token>`.
  if (location.pathname === '/' && location.hash.startsWith('#invite=')) {
    return <Navigate to={`/invite${location.hash}`} replace />;
  }
  const needsOnboarding = !session.organization && location.pathname !== '/invite';
  const needsTwoFactor = !needsOnboarding && session.twoFactorBlocked && location.pathname !== '/invite';

  return (
    <Box sx={{ height: '100dvh' }}>
      <DashboardLayout
        navigation={navigation}
        logo={<BrandLogo />}
        headerActions={<HeaderControls onSearch={searchable ? () => setSearching(true) : undefined} />}
      >
        {needsOnboarding ? <OnboardingPage /> : needsTwoFactor ? <TwoFactorRequiredPage /> : undefined}
      </DashboardLayout>
      <DemoNotice />
      {searchable && <CommandPalette open={searching} onClose={() => setSearching(false)} pages={navigation} />}
    </Box>
  );
}

export default function AdminLayout() {
  return (
    <SessionProvider>
      <AdminShell />
    </SessionProvider>
  );
}
