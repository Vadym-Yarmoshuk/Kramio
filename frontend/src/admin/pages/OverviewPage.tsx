import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Grid from '@mui/material/Grid';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import { useSeriesColors } from '../../theme/hooks';
import { LineChart } from '@mui/x-charts/LineChart';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { OrderStats } from '../../api/types';
import PageContainer from '../../layout/dashboard/PageContainer';
import StatCard from '../../components/StatCard';
import OnboardingChecklist from '../components/OnboardingChecklist';
import StatusChip from '../../components/StatusChip';
import QueryError from '../../components/QueryError';
import { useSession } from '../../session/SessionProvider';
import { formatMoney, formatNumber } from '../../utils/format';
import { intlLocale } from '../../i18n';

/** Compares this period with the previous one of the same length. */
function trendProps(current: number, previous: number) {
  if (previous === 0) return { trend: 'neutral' as const, trendLabel: null };
  const change = ((current - previous) / previous) * 100;
  return {
    trend: change > 0 ? ('up' as const) : change < 0 ? ('down' as const) : ('neutral' as const),
    trendLabel: `${change > 0 ? '+' : ''}${change.toFixed(0)}%`,
  };
}

export default function OverviewPage() {
  const { t } = useTranslation();
  const seriesColors = useSeriesColors();
  const { store, organization } = useSession();
  const [days, setDays] = React.useState(30);
  const statsQuery = useQuery({
    queryKey: ['org', organization?.id, 'stats', store?.id, days],
    queryFn: () => api<OrderStats>(withQuery('/api/v1/orders/stats/', { store_id: store?.id, days })),
    enabled: !!store,
  });

  if (!store) {
    return (
      <PageContainer title={t('overview.title')}>
        <Alert
          severity="info"
          action={
            <Button component={Link} nativeButton={false} to="/stores" color="inherit">
              {t('stores.create')}
            </Button>
          }
        >
          {t('overview.noStore')}
        </Alert>
      </PageContainer>
    );
  }

  const stats = statsQuery.data;
  const currency = stats?.currency ?? store.default_currency;
  const labels = (stats?.series ?? []).map((point) =>
    new Date(point.date).toLocaleDateString(intlLocale(), { day: 'numeric', month: 'short' }),
  );
  const revenueSeries = (stats?.series ?? []).map((point) => Number(point.revenue));
  const ordersSeries = (stats?.series ?? []).map((point) => point.orders);
  const interval = t('overview.lastDays', { count: days });
  const money = (value: number | null) => formatMoney(value ?? 0, currency);

  return (
    <PageContainer
      title={t('overview.title')}
      actions={
        <ToggleButtonGroup
          size="small"
          exclusive
          value={days}
          onChange={(_, value: number | null) => value && setDays(value)}
          aria-label={t('overview.period')}
        >
          {[7, 30, 90].map((value) => (
            <ToggleButton key={value} value={value}>
              {t('overview.days', { count: value })}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      }
    >
      <Stack spacing={2}>
        <OnboardingChecklist store={store} />
        <QueryError error={statsQuery.error} onRetry={() => void statsQuery.refetch()} />
        {stats && (
          <>
            <Grid container spacing={2} columns={12}>
              <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
                <StatCard
                  title={t('overview.revenue')}
                  value={formatMoney(stats.current.revenue, currency)}
                  interval={interval}
                  {...trendProps(Number(stats.current.revenue), Number(stats.previous.revenue))}
                  data={revenueSeries}
                  labels={labels}
                  formatValue={money}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
                <StatCard
                  title={t('overview.orders')}
                  value={formatNumber(stats.current.orders)}
                  interval={interval}
                  {...trendProps(stats.current.orders, stats.previous.orders)}
                  data={ordersSeries}
                  labels={labels}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
                <StatCard
                  title={t('overview.averageOrder')}
                  value={formatMoney(stats.current.average_order_value, currency)}
                  interval={interval}
                  {...trendProps(Number(stats.current.average_order_value), Number(stats.previous.average_order_value))}
                  data={revenueSeries.map((revenue, index) => (ordersSeries[index] ? revenue / ordersSeries[index] : 0))}
                  labels={labels}
                  formatValue={money}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, lg: 3 }}>
                <Card variant="outlined" sx={{ height: '100%' }}>
                  <CardContent>
                    <Typography component="h2" variant="subtitle2" gutterBottom>
                      {t('overview.awaitingPayment')}
                    </Typography>
                    <Typography variant="h4" component="p">
                      {formatNumber(stats.awaiting_payment)}
                    </Typography>
                    <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.5, mt: 1.5 }}>
                      {Object.entries(stats.by_status).map(([status, count]) => (
                        <Stack key={status} direction="row" spacing={0.5} sx={{ alignItems: 'center' }}>
                          <StatusChip kind="order" value={status} />
                          <Typography variant="caption">{count}</Typography>
                        </Stack>
                      ))}
                    </Stack>
                    <Button component={Link} nativeButton={false} to="/orders?payment_status=pending" size="small" sx={{ mt: 1 }}>
                      {t('overview.viewOrders')}
                    </Button>
                  </CardContent>
                </Card>
              </Grid>
            </Grid>
            <Grid container spacing={2} columns={12}>
              <Grid size={{ xs: 12, lg: 8 }}>
                <Card variant="outlined" sx={{ height: '100%' }}>
                  <CardContent>
                    <Typography component="h2" variant="subtitle2" gutterBottom>
                      {t('overview.salesChart')}
                    </Typography>
                    <LineChart
                      height={260}
                      xAxis={[{ scaleType: 'point', data: labels, tickInterval: (_, index) => index % Math.ceil(days / 8) === 0 }]}
                      yAxis={[{ width: 70 }]}
                      series={[
                        {
                          id: 'revenue',
                          label: t('overview.revenue'),
                          data: revenueSeries,
                          area: true,
                          showMark: false,
                          curve: 'linear',
                          color: seriesColors.primary,
                          valueFormatter: money,
                        },
                      ]}
                      grid={{ horizontal: true }}
                      hideLegend
                      margin={{ left: 0, right: 20, top: 20, bottom: 0 }}
                    />
                  </CardContent>
                </Card>
              </Grid>
              <Grid size={{ xs: 12, lg: 4 }}>
                <Card variant="outlined" sx={{ height: '100%' }}>
                  <CardContent>
                    <Typography component="h2" variant="subtitle2" gutterBottom>
                      {t('overview.topProducts')}
                    </Typography>
                    {stats.top_products.length === 0 ? (
                      <Typography variant="hint">{t('overview.noSales')}</Typography>
                    ) : (
                      <List dense disablePadding>
                        {stats.top_products.map((product) => (
                          <ListItem key={product.product_name} disableGutters secondaryAction={formatMoney(product.revenue, currency)}>
                            <ListItemText
                              primary={product.product_name}
                              secondary={t('overview.unitsSold', { count: product.quantity })}
                            />
                          </ListItem>
                        ))}
                      </List>
                    )}
                  </CardContent>
                </Card>
              </Grid>
            </Grid>
          </>
        )}
      </Stack>
    </PageContainer>
  );
}
