import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import LinearProgress from '@mui/material/LinearProgress';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemIcon from '@mui/material/ListItemIcon';
import ListItemText from '@mui/material/ListItemText';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';
import RadioButtonUncheckedRoundedIcon from '@mui/icons-material/RadioButtonUncheckedRounded';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { OnboardingChecklist as Checklist, OnboardingStepKey, Store } from '../../api/types';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';

const URL = '/api/v1/onboarding/';

/** Where the merchant completes each step: a panel page or, for the first order, the storefront. */
function stepTarget(key: OnboardingStepKey, store: Store): { to: string } | { href: string } {
  const settings = (tab: string) => ({ to: `/stores/${store.id}?tab=${tab}` });
  const targets: Record<OnboardingStepKey, { to: string } | { href: string }> = {
    store: settings('general'),
    product: { to: '/products' },
    payment: settings('checkout'),
    shipping: settings('shipping'),
    terms: settings('checkout'),
    first_order: { href: store.storefront_url },
  };
  return targets[key];
}

/** Getting started on the overview (plan U3.17). Hidden when every step is done or an owner hid it. */
export default function OnboardingChecklist({ store }: { store: Store }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization, can } = useSession();
  const queryKey = ['org', organization?.id, 'onboarding', store.id];
  const query = useQuery({
    queryKey,
    queryFn: () => api<Checklist>(withQuery(URL, { store_id: store.id })),
  });
  const data = query.data;
  if (!data || data.dismissed || data.completed === data.total) return null;

  const hide = async () => {
    try {
      await api(`${URL}dismiss/`, { method: 'POST', body: { dismissed: true } });
      await queryClient.invalidateQueries({ queryKey });
      notifications.show(t('gettingStarted.hidden'), { severity: 'success', autoHideDuration: 3000 });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };

  return (
    <Card variant="outlined" component="section" aria-labelledby="getting-started-title">
      <CardContent>
        <Stack direction="row" spacing={2} sx={{ alignItems: 'flex-start', justifyContent: 'space-between' }}>
          <div>
            <Typography id="getting-started-title" variant="h6" component="h2">
              {t('gettingStarted.title')}
            </Typography>
            <Typography variant="hint">{t('gettingStarted.progress', { completed: data.completed, total: data.total })}</Typography>
          </div>
          {can('manageMembers') && (
            <Button size="small" onClick={() => void hide()}>
              {t('gettingStarted.hide')}
            </Button>
          )}
        </Stack>
        <LinearProgress
          variant="determinate"
          value={(data.completed / data.total) * 100}
          aria-label={t('gettingStarted.progress', { completed: data.completed, total: data.total })}
          sx={{ my: 2 }}
        />
        <List disablePadding>
          {data.steps.map((step) => {
            const target = stepTarget(step.key, store);
            return (
              <ListItem key={step.key} disableGutters sx={{ flexWrap: 'wrap', columnGap: 1 }}>
                <ListItemIcon sx={{ minWidth: 36 }}>
                  {step.done ? (
                    <CheckCircleRoundedIcon color="success" titleAccess={t('gettingStarted.done')} />
                  ) : (
                    <RadioButtonUncheckedRoundedIcon color="disabled" titleAccess={t('gettingStarted.todo')} />
                  )}
                </ListItemIcon>
                <ListItemText
                  primary={t(`gettingStarted.steps.${step.key}.title`)}
                  secondary={step.done ? null : t(`gettingStarted.steps.${step.key}.hint`)}
                  slotProps={{ primary: { color: step.done ? 'textSecondary' : 'textPrimary' } }}
                  sx={{ flex: '1 1 240px' }}
                />
                {!step.done &&
                  ('to' in target ? (
                    <Button size="small" variant="outlined" component={Link} nativeButton={false} to={target.to}>
                      {t(`gettingStarted.steps.${step.key}.action`)}
                    </Button>
                  ) : (
                    <Button size="small" variant="outlined" href={target.href} target="_blank" rel="noreferrer">
                      {t(`gettingStarted.steps.${step.key}.action`)}
                    </Button>
                  ))}
              </ListItem>
            );
          })}
        </List>
      </CardContent>
    </Card>
  );
}
