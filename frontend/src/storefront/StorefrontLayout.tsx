// App bar layout adapted from the MUI Marketing page template (MIT).
import * as React from 'react';
import AppBar from '@mui/material/AppBar';
import Badge from '@mui/material/Badge';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Container from '@mui/material/Container';
import Divider from '@mui/material/Divider';
import Typography from '@mui/material/Typography';
import ShoppingBagOutlinedIcon from '@mui/icons-material/ShoppingBagOutlined';
import { Link, Outlet } from 'react-router';
import { useTranslation } from 'react-i18next';
import { storePath, useStoreId } from './storeAddress';
import ColorModeMenu from '../theme/ColorModeMenu';
import { brandColorStyles } from '../theme/branding';
import { FloatingToolbar } from '../theme/layout';
import LanguageSwitcher from '../components/LanguageSwitcher';
import QueryError from '../components/QueryError';
import { useCart, useStorefrontStore } from './api';
import AccountMenu from './AccountMenu';
import CartDrawer from './CartDrawer';
import { DemoNotice } from '../demo';

export interface StorefrontOutletContext {
  openCart: () => void;
}

export default function StorefrontLayout() {
  const { t } = useTranslation();
  const storeId = useStoreId();
  const storeQuery = useStorefrontStore(storeId);
  const cartQuery = useCart(storeId, !!storeQuery.data);
  const [cartOpen, setCartOpen] = React.useState(false);
  const count = cartQuery.data?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;

  // The store colour replaces the primary colour of the theme (buttons, links, tabs).
  const brandStyles = brandColorStyles(storeQuery.data?.primary_color);

  const context = React.useMemo<StorefrontOutletContext>(() => ({ openCart: () => setCartOpen(true) }), []);

  return (
    <Box sx={[{ minHeight: '100dvh', display: 'flex', flexDirection: 'column' }, brandStyles]}>
      <AppBar position="fixed" color="transparent" elevation={0} sx={{ mt: '28px' }}>
        <Container maxWidth="lg">
          <FloatingToolbar variant="dense" disableGutters>
            <Typography
              component={Link}
              to={storePath(storeId)}
              variant="h6"
              color="textPrimary"
              sx={{ textDecoration: 'none', fontWeight: 700, px: 1, display: 'flex', alignItems: 'center', gap: 1 }}
            >
              {storeQuery.data?.logo_url && (
                <Box component="img" src={storeQuery.data.logo_url} alt="" sx={{ height: 32, maxWidth: 140, objectFit: 'contain' }} />
              )}
              {storeQuery.data?.name ?? '…'}
            </Typography>
            <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
              <LanguageSwitcher />
              <ColorModeMenu size="medium" />
              {storeQuery.data && <AccountMenu storeId={storeId} />}
              <Button
                variant="contained"
                size="small"
                onClick={() => setCartOpen(true)}
                startIcon={
                  <Badge badgeContent={count} color="secondary">
                    <ShoppingBagOutlinedIcon />
                  </Badge>
                }
              >
                {t('storefront.cart')}
              </Button>
            </Box>
          </FloatingToolbar>
        </Container>
      </AppBar>
      <Box sx={{ flex: 1, pt: 14 }}>
        {storeQuery.error ? (
          <Container maxWidth="sm" sx={{ py: 8 }}>
            <QueryError error={storeQuery.error} />
          </Container>
        ) : (
          storeQuery.data && <Outlet context={context} />
        )}
      </Box>
      <DemoNotice />
      <Divider />
      <Container maxWidth="lg" sx={{ py: 4, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 2 }}>
        <Typography variant="hint">
          © {new Date().getFullYear()} {storeQuery.data?.name}
        </Typography>
        <Typography variant="hint">
          {t('storefront.footer')}
        </Typography>
      </Container>
      <CartDrawer storeId={storeId} open={cartOpen} onClose={() => setCartOpen(false)} />
    </Box>
  );
}
