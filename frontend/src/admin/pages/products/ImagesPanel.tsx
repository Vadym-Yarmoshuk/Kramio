import * as React from 'react';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardActions from '@mui/material/CardActions';
import CardMedia from '@mui/material/CardMedia';
import Grid from '@mui/material/Grid';
import IconButton from '@mui/material/IconButton';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import CloudUploadOutlinedIcon from '@mui/icons-material/CloudUploadOutlined';
import DeleteOutlineOutlinedIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { Product, ProductImage } from '../../../api/types';
import { imageUrl } from '../../../utils/images';
import QueryError from '../../../components/QueryError';
import { useSession } from '../../../session/SessionProvider';
import { useDialogs } from '../../../hooks/useDialogs/useDialogs';
import useNotifications from '../../../hooks/useNotifications/useNotifications';

const ACCEPTED = 'image/png,image/jpeg,image/webp';

export default function ImagesPanel({ product }: { product: Product }) {
  const { t } = useTranslation();
  const { organization, can } = useSession();
  const dialogs = useDialogs();
  const notifications = useNotifications();
  const queryClient = useQueryClient();
  const [uploading, setUploading] = React.useState(false);
  const queryKey = ['org', organization?.id, 'images', product.id];
  const imagesQuery = useQuery({ queryKey, queryFn: () => api<ProductImage[]>(`/api/v1/products/${product.id}/images/`) });
  const editable = can('manageCatalog');
  const refresh = () => queryClient.invalidateQueries({ queryKey });
  const fail = (error: unknown) => notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploading(true);
    try {
      for (const [index, file] of Array.from(files).entries()) {
        const body = new FormData();
        body.append('image', file);
        body.append('alt_text', product.name);
        body.append('position', String((imagesQuery.data?.length ?? 0) + index));
        await api<ProductImage>(`/api/v1/products/${product.id}/images/`, { method: 'POST', body });
      }
      await refresh();
    } catch (error) {
      fail(error);
    } finally {
      setUploading(false);
    }
  };

  const remove = async (image: ProductImage) => {
    const confirmed = await dialogs.confirm(t('images.deleteConfirm'), { severity: 'error', okText: t('common.delete') });
    if (!confirmed) return;
    try {
      await api(`/api/v1/products/images/${image.id}/`, { method: 'DELETE' });
      await refresh();
    } catch (error) {
      fail(error);
    }
  };

  const saveAlt = async (image: ProductImage, altText: string) => {
    if (altText === image.alt_text) return;
    try {
      await api(`/api/v1/products/images/${image.id}/`, { method: 'PATCH', body: { alt_text: altText } });
      await refresh();
    } catch (error) {
      fail(error);
    }
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" sx={{ justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="hint">{t('images.hint')}</Typography>
        {editable && (
          <Button component="label" nativeButton={false} variant="outlined" startIcon={<CloudUploadOutlinedIcon />} disabled={uploading}>
            {uploading ? t('images.uploading') : t('images.upload')}
            <input hidden type="file" accept={ACCEPTED} multiple onChange={(event) => void upload(event.target.files)} />
          </Button>
        )}
      </Stack>
      <QueryError error={imagesQuery.error} />
      <Grid container spacing={2}>
        {(imagesQuery.data ?? []).map((image) => (
          <Grid key={image.id} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}>
            <Card variant="outlined">
              <CardMedia component="img" height="180" image={imageUrl(image.image_url, 640)} alt={image.alt_text} sx={{ objectFit: 'cover' }} />
              <CardActions sx={{ gap: 1 }}>
                <TextField
                  size="small"
                  label={t('images.altText')}
                  defaultValue={image.alt_text}
                  disabled={!editable}
                  onBlur={(event) => void saveAlt(image, event.target.value)}
                  fullWidth
                />
                {editable && (
                  <IconButton aria-label={t('common.delete')} onClick={() => void remove(image)}>
                    <DeleteOutlineOutlinedIcon />
                  </IconButton>
                )}
              </CardActions>
            </Card>
          </Grid>
        ))}
      </Grid>
      {imagesQuery.data?.length === 0 && <Typography variant="hint">{t('images.empty')}</Typography>}
    </Stack>
  );
}
