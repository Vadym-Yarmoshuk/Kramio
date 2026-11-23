// App bar styles adapted from the MUI Marketing page template (MIT).
import * as React from 'react';
import AppBar from '@mui/material/AppBar';
import Badge from '@mui/material/Badge';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Container from '@mui/material/Container';
import Divider from '@mui/material/Divider';
import Toolbar from '@mui/material/Toolbar';
import Typography from '@mui/material/Typography';
import { alpha, styled } from '@mui/material/styles';
import ShoppingBagOutlinedIcon from '@mui/icons-material/ShoppingBagOutlined';
import { Link, Outlet, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import ColorModeIconDropdown from '../theme/shared/ColorModeIconDropdown';
import LanguageSwitcher from '../components/LanguageSwitcher';
import QueryError from '../components/QueryError';
import { useCart, useStorefrontStore } from './api';
import CartDrawer from './CartDrawer';
import { brandColorVars } from './branding';
import { DemoNotice } from '../demo';

const StyledToolbar = styled(Toolbar)(({ theme }) => ({
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  flexShrink: 0,
  borderRadius: `calc(${theme.shape.borderRadius}px + 8px)`,
  backdropFilter: 'blur(24px)',
  border: '1px solid',
  borderColor: (theme.vars || theme).palette.divider,
  backgroundColor: theme.vars
    ? `rgba(${theme.vars.palette.background.defaultChannel} / 0.4)`
    : alpha(theme.palette.background.default, 0.4),
  boxShadow: (theme.vars || theme).shadows[1],
  padding: '8px 12px',
}));

export interface StorefrontOutletContext {
  openCart: () => void;
}

export default function StorefrontLayout() {
  const { t } = useTranslation();
  const { storeId = '' } = useParams();
  const storeQuery = useStorefrontStore(storeId);
  const cartQuery = useCart(storeId, !!storeQuery.data);
  const [cartOpen, setCartOpen] = React.useState(false);
  const count = cartQuery.data?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0;

  React.useEffect(() => {
    if (storeQuery.data) document.title = storeQuery.data.name;
  }, [storeQuery.data]);

  const brandVars = brandColorVars(storeQuery.data?.primary_color);
  // The template paints contained primary buttons with fixed colours, so a store colour
  // needs an explicit override to reach them.
  const brandButtons = brandVars['--template-palette-primary-main']
    ? {
        // MUI v9 removed .MuiButton-containedPrimary; combine the variant and colour classes.
        '& .MuiButton-contained.MuiButton-colorPrimary': {
          backgroundColor: 'var(--template-palette-primary-main)',
          backgroundImage: 'none',
          color: 'var(--template-palette-primary-contrastText)',
          border: 'none',
          boxShadow: 'none',
          '&:hover': { backgroundColor: 'var(--template-palette-primary-dark)', backgroundImage: 'none' },
        },
      }
    : null;

  const context = React.useMemo<StorefrontOutletContext>(() => ({ openCart: () => setCartOpen(true) }), []);

  return (
    <Box sx={[{ minHeight: '100dvh', display: 'flex', flexDirection: 'column' }, brandButtons]} style={brandVars}>
      <AppBar position="fixed" enableColorOnDark sx={{ boxShadow: 0, bgcolor: 'transparent', backgroundImage: 'none', mt: '28px' }}>
        <Container maxWidth="lg">
          <StyledToolbar variant="dense" disableGutters>
            <Typography
              component={Link}
              to={`/store/${storeId}`}
              variant="h6"
              sx={{ color: 'text.primary', textDecoration: 'none', fontWeight: 700, px: 1, display: 'flex', alignItems: 'center', gap: 1 }}
            >
              {storeQuery.data?.logo_url && (
                <Box component="img" src={storeQuery.data.logo_url} alt="" sx={{ height: 32, maxWidth: 140, objectFit: 'contain' }} />
              )}
              {storeQuery.data?.name ?? '…'}
            </Typography>
            <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
              <LanguageSwitcher />
              <ColorModeIconDropdown size="medium" />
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
          </StyledToolbar>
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
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          © {new Date().getFullYear()} {storeQuery.data?.name}
        </Typography>
        <Typography variant="body2" sx={{ color: 'text.secondary' }}>
          {t('storefront.footer')}
        </Typography>
      </Container>
      <CartDrawer storeId={storeId} open={cartOpen} onClose={() => setCartOpen(false)} />
    </Box>
  );
}
