import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Divider from '@mui/material/Divider';
import Drawer from '@mui/material/Drawer';
import IconButton from '@mui/material/IconButton';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import AddRoundedIcon from '@mui/icons-material/AddRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import RemoveRoundedIcon from '@mui/icons-material/RemoveRounded';
import ShoppingBagOutlinedIcon from '@mui/icons-material/ShoppingBagOutlined';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import useNotifications from '../hooks/useNotifications/useNotifications';
import { formatMoney } from '../utils/format';
import { useCart, useCartMutations } from './api';

export default function CartDrawer({ storeId, open, onClose }: { storeId: string; open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const notifications = useNotifications();
  const cartQuery = useCart(storeId);
  const { update } = useCartMutations(storeId);
  const cart = cartQuery.data;
  const blocked = !cart?.items.length || cart.subtotal === null || cart.items.some((item) => !item.available);

  const change = (itemId: string, quantity: number) =>
    update.mutate(
      { itemId, quantity },
      { onError: (error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 5000 }) },
    );

  return (
    <Drawer anchor="right" open={open} onClose={onClose} slotProps={{ paper: { sx: { width: { xs: '100%', sm: 420 }, p: 3 } } }}>
      <Stack direction="row" sx={{ alignItems: 'center', mb: 2 }}>
        <Typography variant="h5" sx={{ flex: 1 }}>
          {t('storefront.yourCart')}
        </Typography>
        <IconButton onClick={onClose} aria-label={t('common.close')}>
          <CloseRoundedIcon />
        </IconButton>
      </Stack>
      <Divider />
      {!cart?.items.length ? (
        <Stack spacing={1} sx={{ alignItems: 'center', py: 8 }}>
          <ShoppingBagOutlinedIcon color="disabled" sx={{ fontSize: 48 }} />
          <Typography>{t('storefront.emptyCart')}</Typography>
        </Stack>
      ) : (
        <>
          <Stack spacing={2} sx={{ py: 2, flex: 1, overflowY: 'auto' }}>
            {cart.items.map((item) => (
              <Stack key={item.id} direction="row" spacing={1.5} sx={{ alignItems: 'center' }}>
                <Box
                  sx={{
                    width: 56,
                    height: 56,
                    borderRadius: 1,
                    bgcolor: 'action.hover',
                    backgroundImage: item.image_url ? `url(${item.image_url})` : undefined,
                    backgroundSize: 'cover',
                    flexShrink: 0,
                  }}
                />
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography noWrap sx={{ fontWeight: 600 }}>
                    {item.product_name}
                  </Typography>
                  <Typography variant="body2" sx={{ color: 'text.secondary' }}>
                    {formatMoney(item.unit_price, item.currency)}
                  </Typography>
                  {!item.available && (
                    <Typography variant="caption" color="error">
                      {t('storefront.noLongerAvailable')}
                    </Typography>
                  )}
                  <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center' }}>
                    <IconButton size="small" aria-label={t('storefront.decrease')} disabled={update.isPending} onClick={() => change(item.id, item.quantity - 1)}>
                      <RemoveRoundedIcon fontSize="small" />
                    </IconButton>
                    <Typography variant="body2" sx={{ minWidth: 20, textAlign: 'center' }}>
                      {item.quantity}
                    </Typography>
                    <IconButton
                      size="small"
                      aria-label={t('storefront.increase')}
                      disabled={update.isPending || !item.available}
                      onClick={() => change(item.id, item.quantity + 1)}
                    >
                      <AddRoundedIcon fontSize="small" />
                    </IconButton>
                  </Stack>
                </Box>
                <Stack sx={{ alignItems: 'flex-end' }}>
                  <Typography sx={{ fontWeight: 600 }}>{formatMoney(item.line_total, item.currency)}</Typography>
                  <IconButton size="small" aria-label={t('common.remove')} onClick={() => change(item.id, 0)}>
                    <DeleteOutlineOutlinedIcon fontSize="small" />
                  </IconButton>
                </Stack>
              </Stack>
            ))}
          </Stack>
          <Divider />
          <Stack spacing={1.5} sx={{ pt: 2 }}>
            <Stack direction="row" sx={{ justifyContent: 'space-between' }}>
              <Typography sx={{ fontWeight: 600 }}>{t('storefront.subtotal')}</Typography>
              <Typography sx={{ fontWeight: 700 }}>{formatMoney(cart.subtotal, cart.currency)}</Typography>
            </Stack>
            <Button
              variant="contained"
              size="large"
              disabled={blocked}
              onClick={() => {
                onClose();
                void navigate(`/store/${storeId}/checkout`);
              }}
            >
              {t('storefront.goToCheckout')}
            </Button>
            <Typography variant="caption" sx={{ color: 'text.secondary', textAlign: 'center' }}>
              {cart.items.some((item) => !item.available) ? t('storefront.removeUnavailable') : t('storefront.vatAndDelivery')}
            </Typography>
          </Stack>
        </>
      )}
    </Drawer>
  );
}
