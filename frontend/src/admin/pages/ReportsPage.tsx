import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Grid from '@mui/material/Grid';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import FileDownloadRoundedIcon from '@mui/icons-material/FileDownloadRounded';
import { DataGrid, type GridColDef } from '@mui/x-data-grid';
import { useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { PaymentReport, PaymentRow, PeriodReport, PeriodRow, ProductReport, ProductRow, ReportGroup } from '../../api/types';
import QueryError from '../../components/QueryError';
import PageContainer from '../../layout/dashboard/PageContainer';
import { useSession } from '../../session/SessionProvider';
import { formatDate, formatMoney, formatNumber } from '../../utils/format';
import { intlLocale } from '../../i18n';
import CsvExportDialog from '../components/CsvExportDialog';
import { presetRange, type Preset } from './reportRange';

const URL = '/api/v1/reports/sales/';
const TABS = ['periods', 'products', 'payments'] as const;
type ReportTab = (typeof TABS)[number];
const PRESETS: Preset[] = ['last30', 'thisMonth', 'lastMonth', 'thisYear', 'custom'];
const GROUPS: ReportGroup[] = ['day', 'week', 'month'];


function Totals({ items }: { items: { label: string; value: string }[] }) {
  return (
    <Grid container spacing={2} columns={12}>
      {items.map((item) => (
        <Grid key={item.label} size={{ xs: 6, sm: 4, lg: 2 }}>
          <Card variant="outlined" component="section" aria-label={item.label}>
            <CardContent>
              <Typography variant="hint">{item.label}</Typography>
              <Typography variant="h6" component="p">
                {item.value}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      ))}
    </Grid>
  );
}

/** Sales reports per period, product and payment provider, with CSV export (plan U3.18). */
export default function ReportsPage() {
  const { t } = useTranslation();
  const { organization, store } = useSession();
  const [params, setParams] = useSearchParams();
  const requested = params.get('tab') as ReportTab | null;
  const tab: ReportTab = requested && TABS.includes(requested) ? requested : 'periods';
  const [preset, setPreset] = React.useState<Preset>('last30');
  const [range, setRange] = React.useState(() => presetRange('last30'));
  const [group, setGroup] = React.useState<ReportGroup>('day');
  const [exporting, setExporting] = React.useState(false);

  const query = useQuery({
    queryKey: ['org', organization?.id, 'reports', tab, store?.id, range.from, range.to, group],
    queryFn: () =>
      api<PeriodReport | ProductReport | PaymentReport>(
        withQuery(`${URL}${tab}/`, {
          store_id: store?.id,
          created_from: range.from || undefined,
          created_to: range.to || undefined,
          group: tab === 'periods' ? group : undefined,
        }),
      ),
    enabled: !!store,
  });

  if (!store) {
    return (
      <PageContainer title={t('reports.title')}>
        <Alert
          severity="info"
          action={
            <Button component={Link} nativeButton={false} to="/stores" color="inherit">
              {t('stores.create')}
            </Button>
          }
        >
          {t('reports.noStore')}
        </Alert>
      </PageContainer>
    );
  }

  const currency = query.data?.currency ?? store.default_currency;
  const money = (value: string) => formatMoney(value, currency);
  const moneyColumn = (field: string, headerName: string) => ({
    field,
    headerName,
    type: 'number' as const,
    minWidth: 120,
    flex: 1,
    valueGetter: (value: string) => Number(value),
    valueFormatter: (value: number) => formatMoney(value, currency),
  });
  const salesColumns = [
    { field: 'orders', headerName: t('reports.orders'), type: 'number' as const, width: 110 },
    moneyColumn('net', t('reports.net')),
    moneyColumn('vat', t('reports.vat')),
    moneyColumn('gross', t('reports.gross')),
    moneyColumn('refunds', t('reports.refunds')),
    moneyColumn('after_refunds', t('reports.afterRefunds')),
  ];
  const periodLabel = (value: string) => {
    if (group === 'month') return new Date(`${value}T00:00`).toLocaleDateString(intlLocale(), { month: 'long', year: 'numeric' });
    if (group === 'week') return t('reports.weekOf', { date: formatDate(value) });
    return formatDate(value);
  };
  const periodColumns: GridColDef<PeriodRow>[] = [
    { field: 'period', headerName: t('reports.period'), minWidth: 170, flex: 1, valueFormatter: (value: string) => periodLabel(value) },
    ...salesColumns,
  ];
  const productColumns: GridColDef<ProductRow>[] = [
    { field: 'sku', headerName: 'SKU', minWidth: 130 },
    { field: 'product_name', headerName: t('reports.product'), minWidth: 200, flex: 2 },
    { field: 'quantity', headerName: t('reports.quantity'), type: 'number', width: 110 },
    moneyColumn('net', t('reports.net')),
    moneyColumn('vat', t('reports.vat')),
    moneyColumn('gross', t('reports.gross')),
  ];
  const paymentColumns: GridColDef<PaymentRow>[] = [
    {
      field: 'name',
      headerName: t('reports.provider'),
      minWidth: 200,
      flex: 2,
      valueGetter: (_, row) => (row.provider ? row.name : t('reports.noPayment')),
    },
    ...salesColumns,
  ];

  const data = query.data;
  const salesTotals =
    data && 'orders' in data.totals
      ? [
          { label: t('reports.orders'), value: formatNumber(data.totals.orders) },
          { label: t('reports.net'), value: money(data.totals.net) },
          { label: t('reports.vat'), value: money(data.totals.vat) },
          { label: t('reports.gross'), value: money(data.totals.gross) },
          { label: t('reports.refunds'), value: money(data.totals.refunds) },
          { label: t('reports.afterRefunds'), value: money(data.totals.after_refunds) },
        ]
      : null;
  const productTotals =
    data && 'quantity' in data.totals
      ? [
          { label: t('reports.quantity'), value: formatNumber(data.totals.quantity) },
          { label: t('reports.net'), value: money(data.totals.net) },
          { label: t('reports.vat'), value: money(data.totals.vat) },
          { label: t('reports.gross'), value: money(data.totals.gross) },
        ]
      : null;

  const choosePreset = (value: Preset) => {
    setPreset(value);
    if (value !== 'custom') setRange(presetRange(value));
  };
  const grid = {
    autoHeight: true,
    loading: query.isFetching,
    disableRowSelectionOnClick: true,
    initialState: { pagination: { paginationModel: { pageSize: 25 } } },
    pageSizeOptions: [25, 50, 100],
  };

  return (
    <PageContainer
      title={t('reports.title')}
      actions={
        <Button variant="outlined" startIcon={<FileDownloadRoundedIcon />} onClick={() => setExporting(true)}>
          {t('csv.export')}
        </Button>
      }
    >
      <Stack spacing={2}>
        <Stack direction={{ xs: 'column', md: 'row' }} spacing={2} sx={{ alignItems: { md: 'center' } }}>
          <TextField select label={t('reports.range')} value={preset} onChange={(event) => choosePreset(event.target.value as Preset)} sx={{ minWidth: 200 }}>
            {PRESETS.map((value) => (
              <MenuItem key={value} value={value}>
                {t(`reports.presets.${value}`)}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            type="date"
            label={t('csv.from')}
            value={range.from}
            onChange={(event) => {
              setPreset('custom');
              setRange({ ...range, from: event.target.value });
            }}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField
            type="date"
            label={t('csv.to')}
            value={range.to}
            onChange={(event) => {
              setPreset('custom');
              setRange({ ...range, to: event.target.value });
            }}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          {tab === 'periods' && (
            <ToggleButtonGroup size="small" exclusive value={group} onChange={(_, value: ReportGroup | null) => value && setGroup(value)} aria-label={t('reports.group')}>
              {GROUPS.map((value) => (
                <ToggleButton key={value} value={value}>
                  {t(`reports.groups.${value}`)}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
          )}
        </Stack>
        <Tabs value={tab} onChange={(_, value: ReportTab) => setParams({ tab: value }, { replace: true })} variant="scrollable">
          {TABS.map((key) => (
            <Tab key={key} value={key} label={t(`reports.tabs.${key}`)} />
          ))}
        </Tabs>
        <QueryError error={query.error} onRetry={() => void query.refetch()} />
        {(salesTotals ?? productTotals) && <Totals items={(salesTotals ?? productTotals)!} />}
        <Typography variant="hint">
          {t(`reports.hints.${tab}`)} {t('reports.taxNote')}
        </Typography>
        {tab === 'periods' && (
          <DataGrid {...grid} rows={(data as PeriodReport | undefined)?.rows ?? []} columns={periodColumns} getRowId={(row) => row.period} />
        )}
        {tab === 'products' && (
          <DataGrid {...grid} rows={(data as ProductReport | undefined)?.rows ?? []} columns={productColumns} getRowId={(row) => row.variant_id} />
        )}
        {tab === 'payments' && (
          <DataGrid {...grid} rows={(data as PaymentReport | undefined)?.rows ?? []} columns={paymentColumns} getRowId={(row) => row.provider || 'none'} />
        )}
      </Stack>
      <CsvExportDialog
        open={exporting}
        onClose={() => setExporting(false)}
        title={t('reports.export', { report: t(`reports.tabs.${tab}`) })}
        url={`${URL}export/`}
        params={{
          report: tab,
          store_id: store.id,
          created_from: range.from || undefined,
          created_to: range.to || undefined,
          group: tab === 'periods' ? group : undefined,
        }}
        filename={`sales-${tab}.csv`}
      />
    </PageContainer>
  );
}
