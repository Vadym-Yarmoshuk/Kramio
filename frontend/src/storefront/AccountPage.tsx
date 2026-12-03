import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CircularProgress from '@mui/material/CircularProgress';
import Container from '@mui/material/Container';
import Divider from '@mui/material/Divider';
import Link from '@mui/material/Link';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { useQuery } from '@tanstack/react-query';
import { Link as RouterLink, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { storePath, useStoreId } from './storeAddress';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import StatusChip from '../components/StatusChip';
import { formatDate, formatMoney } from '../utils/format';
import { type AccountOrder, accountLoginUrl, storefrontBase, useBuyerAccount, useStorefrontStore } from './api';
import { useStoreTitle } from './useStoreTitle';
import AccountAddresses from './AccountAddresses';
import AccountPrivacy from './AccountPrivacy';

/** The buyer's account in this store: who is signed in and the orders placed here. */
export default function AccountPage() {
  const { t } = useTranslation();
  const storeId = useStoreId();
  useStoreTitle(storeId);
  const storeQuery = useStorefrontStore(storeId);
  const accountQuery = useBuyerAccount(storeId);
  const account = accountQuery.data?.account;
  const ordersQuery = useQuery({
    queryKey: ['storefront', storeId, 'account', 'orders'],
    queryFn: () => api<AccountOrder[]>(`${storefrontBase(storeId)}/account/orders/`),
    enabled: !!account,
  });
  const here = storePath(storeId, 'account');
  const [params] = useSearchParams();

  if (!accountQuery.data) {
    return (
      <Container maxWidth="sm" sx={{ py: 6 }}>
        {accountQuery.error ? <QueryError error={accountQuery.error} /> : <CircularProgress />}
      </Container>
    );
  }

  return (
    <Container maxWidth="sm" sx={{ py: 6 }}>
      <Card variant="outlined" sx={{ p: { xs: 3, sm: 4 } }}>
        <Stack spacing={2.5}>
          <Typography variant="h5">{t('account.title')}</Typography>
          {params.get('signin') === 'failed' && <Alert severity="warning">{t('account.signInFailed')}</Alert>}
          {params.get('account') === 'deleted' && <Alert severity="success">{t('account.privacy.deleted')}</Alert>}
          {params.get('account') === 'signin_kept' && <Alert severity="info">{t('account.privacy.signInKept')}</Alert>}
          {!accountQuery.data.enabled && <Alert severity="info">{t('account.disabled')}</Alert>}
          {accountQuery.data.enabled && !account && (
            <>
              <Typography variant="hint">{t('account.signInHint')}</Typography>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
                <Button variant="contained" href={accountLoginUrl(storeId, here)}>
                  {t('account.signIn')}
                </Button>
                <Button variant="outlined" href={accountLoginUrl(storeId, here, true)}>
                  {t('account.register')}
                </Button>
              </Stack>
            </>
          )}
          {account && (
            <>
              <Stack spacing={0.5}>
                <Typography sx={{ fontWeight: 700 }}>
                  {[account.first_name, account.last_name].filter(Boolean).join(' ') || account.email}
                </Typography>
                <Typography variant="hint">{account.email}</Typography>
              </Stack>
              {!account.email_verified && <Alert severity="info">{t('account.unverified')}</Alert>}
              <Divider />
              <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                {t('account.orders', { store: storeQuery.data?.name ?? '' })}
              </Typography>
              <QueryError error={ordersQuery.error} />
              {ordersQuery.isPending && <CircularProgress size={24} />}
              {ordersQuery.data?.length === 0 && <Typography variant="hint">{t('account.noOrders')}</Typography>}
              {ordersQuery.data?.map((order) => (
                <Stack key={order.id} direction="row" spacing={2} sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
                  <Stack spacing={0.5}>
                    <Link component={RouterLink} to={`${storePath(storeId, `order/${order.id}`)}#token=${encodeURIComponent(order.access_token)}`}>
                      {t('account.orderLine', { number: order.number, date: formatDate(order.created_at) })}
                    </Link>
                    <Stack direction="row" spacing={1}>
                      <StatusChip kind="order" value={order.status} />
                      <StatusChip kind="payment" value={order.payment_status} />
                    </Stack>
                  </Stack>
                  <Typography>{formatMoney(order.total, order.currency)}</Typography>
                </Stack>
              ))}
              <Divider />
              <AccountAddresses storeId={storeId} />
              <Divider />
              <AccountPrivacy storeId={storeId} />
              <Typography variant="caption">{t('account.scope')}</Typography>
            </>
          )}
        </Stack>
      </Card>
    </Container>
  );
}
