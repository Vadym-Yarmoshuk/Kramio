import * as React from 'react';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import CircularProgress from '@mui/material/CircularProgress';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../../api/client';
import type { Category, Product, ProductStatus, ProductType } from '../../../api/types';
import PageContainer from '../../../layout/dashboard/PageContainer';
import QueryError from '../../../components/QueryError';
import StatusChip from '../../../components/StatusChip';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';
import VariantsPanel from './VariantsPanel';
import ImagesPanel from './ImagesPanel';
import DigitalFilesPanel from './DigitalFilesPanel';
import AttributeFields, { useStoreAttributes } from './AttributeFields';

function DetailsPanel({ product }: { product: Product }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const editable = can('manageCatalog');
  const [form, setForm] = React.useState({
    name: product.name,
    slug: product.slug,
    description: product.description,
    product_type: product.product_type,
    status: product.status,
    vat_rate_percent: product.vat_rate_percent ?? '',
    category_ids: product.categories.map((category) => category.id),
    attributes: product.attributes ?? {},
  });
  const attributes = useStoreAttributes(product.store_id).data ?? [];
  const categoriesQuery = useQuery({
    queryKey: ['org', organization?.id, 'categories', product.store_id],
    queryFn: () => api<Category[]>(withQuery('/api/v1/categories/', { store_id: product.store_id })),
  });
  const save = useMutation({
    mutationFn: () =>
      api<Product>(`/api/v1/products/${product.id}/`, {
        method: 'PATCH',
        body: { ...form, vat_rate_percent: form.vat_rate_percent === '' ? null : form.vat_rate_percent },
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['org', organization?.id, 'product', product.id], updated);
      void queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'products'] });
      notifications.show(t('common.saved'), { severity: 'success', autoHideDuration: 3000 });
    },
    onError: (error: Error) => notifications.show(error.message, { severity: 'error', autoHideDuration: 6000 }),
  });

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack
          component="form"
          spacing={2}
          sx={{ maxWidth: 720 }}
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate();
          }}
        >
          <TextField label={t('common.name')} required disabled={!editable} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <TextField label={t('common.slug')} disabled={!editable} value={form.slug} onChange={(event) => setForm({ ...form, slug: event.target.value })} helperText={t('products.slugHint')} />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
            <TextField
              select
              fullWidth
              label={t('products.type')}
              disabled={!editable}
              value={form.product_type}
              onChange={(event) => setForm({ ...form, product_type: event.target.value as ProductType })}
            >
              <MenuItem value="physical">{t('products.types.physical')}</MenuItem>
              <MenuItem value="digital">{t('products.types.digital')}</MenuItem>
            </TextField>
            <TextField
              select
              fullWidth
              label={t('common.status')}
              disabled={!editable}
              value={form.status}
              onChange={(event) => setForm({ ...form, status: event.target.value as ProductStatus })}
              helperText={t('products.statusHint')}
            >
              {(['draft', 'active', 'archived'] as ProductStatus[]).map((status) => (
                <MenuItem key={status} value={status}>
                  {t(`status.product.${status}`)}
                </MenuItem>
              ))}
            </TextField>
          </Stack>
          <TextField
            type="number"
            label={t('products.vatRate')}
            disabled={!editable}
            value={form.vat_rate_percent}
            onChange={(event) => setForm({ ...form, vat_rate_percent: event.target.value })}
            helperText={t('products.vatRateHint')}
            slotProps={{ htmlInput: { min: 0, max: 99.99, step: '0.01' } }}
            sx={{ maxWidth: { sm: 320 } }}
          />
          <AttributeFields
            attributes={attributes}
            level="product"
            disabled={!editable}
            values={form.attributes}
            onChange={(values) => setForm({ ...form, attributes: values })}
          />
          <TextField
            select
            label={t('nav.categories')}
            disabled={!editable}
            value={form.category_ids}
            onChange={(event) => {
              const value = event.target.value as unknown as string[] | string;
              setForm({ ...form, category_ids: typeof value === 'string' ? value.split(',') : value });
            }}
            slotProps={{ select: { multiple: true } }}
          >
            {(categoriesQuery.data ?? [])
              .filter((category) => category.status === 'active')
              .map((category) => (
                <MenuItem key={category.id} value={category.id}>
                  {category.name}
                </MenuItem>
              ))}
          </TextField>
          <TextField
            label={t('common.description')}
            multiline
            minRows={4}
            disabled={!editable}
            value={form.description}
            onChange={(event) => setForm({ ...form, description: event.target.value })}
          />
          {editable && (
            <Button type="submit" variant="contained" sx={{ alignSelf: 'start' }} disabled={save.isPending}>
              {t('common.save')}
            </Button>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}

export default function ProductDetailPage() {
  const { t } = useTranslation();
  const { productId } = useParams();
  const navigate = useNavigate();
  const { organization, can } = useSession();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const [tab, setTab] = React.useState(0);
  const productQuery = useQuery({
    queryKey: ['org', organization?.id, 'product', productId],
    queryFn: () => api<Product>(`/api/v1/products/${productId}/`),
  });
  const product = productQuery.data;

  const archive = async () => {
    if (!product) return;
    const confirmed = await dialogs.confirm(t('products.archiveConfirm', { name: product.name }), {
      title: t('products.archive'),
      severity: 'error',
      okText: t('products.archive'),
    });
    if (!confirmed) return;
    try {
      await api(`/api/v1/products/${product.id}/`, { method: 'DELETE' });
      await queryClient.invalidateQueries({ queryKey: ['org', organization?.id, 'products'] });
      notifications.show(t('products.archived'), { severity: 'success', autoHideDuration: 3000 });
      void navigate('/products');
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };

  return (
    <PageContainer
      title={product?.name ?? t('products.title')}
      breadcrumbs={[{ title: t('products.title'), path: '/products' }, { title: product?.name ?? '…' }]}
      actions={
        product && (
          <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
            <StatusChip kind="product" value={product.status} size="medium" />
            {can('manageCatalog') && product.status !== 'archived' && (
              <Button color="error" onClick={() => void archive()}>
                {t('products.archive')}
              </Button>
            )}
          </Stack>
        )
      }
    >
      <QueryError error={productQuery.error} onRetry={() => void productQuery.refetch()} />
      {productQuery.isPending && <CircularProgress />}
      {product && (
        <Stack spacing={2}>
          <Tabs value={tab} onChange={(_, value: number) => setTab(value)}>
            <Tab label={t('products.tabs.details')} />
            <Tab label={t('products.tabs.variants')} />
            <Tab label={t('products.tabs.images')} />
            {product.product_type === 'digital' && <Tab label={t('products.tabs.files')} />}
          </Tabs>
          {tab === 0 && <DetailsPanel key={product.updated_at} product={product} />}
          {tab === 1 && <VariantsPanel product={product} />}
          {tab === 2 && <ImagesPanel product={product} />}
          {tab === 3 && product.product_type === 'digital' && <DigitalFilesPanel product={product} />}
        </Stack>
      )}
    </PageContainer>
  );
}
