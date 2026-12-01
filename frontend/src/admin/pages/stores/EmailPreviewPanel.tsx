import * as React from 'react';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Stack from '@mui/material/Stack';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../../../api/client';
import type { EmailPreview, Store } from '../../../api/types';
import QueryError from '../../../components/QueryError';
import { EmailFrame } from '../../../theme/layout';

/** The order confirmation email with a sample order (plan U2.15). Nothing is sent. */
export default function EmailPreviewPanel({ store }: { store: Store }) {
  const { t } = useTranslation();
  const [scheme, setScheme] = React.useState<'light' | 'dark'>('light');
  const query = useQuery({
    // The store's name, colour, logo and language change the email.
    queryKey: ['org', store.organization, 'stores', store.id, 'email-preview', store.updated_at],
    queryFn: () => api<EmailPreview>(`/api/v1/stores/${store.id}/email-preview/`),
  });

  return (
    <Card variant="outlined">
      <CardContent>
        <Stack spacing={2}>
          <Typography variant="h6">{t('emailPreview.title')}</Typography>
          <Typography variant="hint">{t('emailPreview.intro')}</Typography>
          <QueryError error={query.error} onRetry={() => void query.refetch()} />
          {query.data && (
            <>
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: { sm: 'center' }, justifyContent: 'space-between' }}>
                <Typography variant="subtitle2">
                  {t('emailPreview.subject')}: {query.data.subject}
                </Typography>
                <ToggleButtonGroup size="small" exclusive value={scheme} onChange={(_, value: 'light' | 'dark' | null) => value && setScheme(value)}>
                  <ToggleButton value="light">{t('emailPreview.light')}</ToggleButton>
                  <ToggleButton value="dark">{t('emailPreview.dark')}</ToggleButton>
                </ToggleButtonGroup>
              </Stack>
              {/* No scripts, no forms, no navigation: the frame only shows the email. */}
              <EmailFrame title={t('emailPreview.title')} sandbox="" srcDoc={query.data.html} scheme={scheme} />
            </>
          )}
        </Stack>
      </CardContent>
    </Card>
  );
}
