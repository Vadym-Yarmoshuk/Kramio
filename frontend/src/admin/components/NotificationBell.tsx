import * as React from 'react';
import Badge from '@mui/material/Badge';
import Button from '@mui/material/Button';
import Divider from '@mui/material/Divider';
import IconButton from '@mui/material/IconButton';
import List from '@mui/material/List';
import ListItemButton from '@mui/material/ListItemButton';
import ListItemText from '@mui/material/ListItemText';
import Popover from '@mui/material/Popover';
import Stack from '@mui/material/Stack';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import NotificationsNoneRoundedIcon from '@mui/icons-material/NotificationsNoneRounded';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api } from '../../api/client';
import type { Notification, NotificationPage } from '../../api/types';
import { useSession } from '../../session/SessionProvider';
import { formatDateTime } from '../../utils/format';

/** The notification centre in the header (plan U3.16). Refreshes every minute. */
export default function NotificationBell() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { organization } = useSession();
  const [anchor, setAnchor] = React.useState<HTMLElement | null>(null);
  const queryKey = ['org', organization?.id, 'notifications'];
  const query = useQuery({
    queryKey,
    queryFn: () => api<NotificationPage>('/api/v1/notifications/'),
    refetchInterval: 60_000,
  });
  const unread = query.data?.unread ?? 0;

  const markRead = async (ids?: string[]) => {
    await api('/api/v1/notifications/read/', { method: 'POST', body: ids ? { ids } : {} });
    await queryClient.invalidateQueries({ queryKey });
  };
  const open = (item: Notification) => {
    setAnchor(null);
    if (!item.read) void markRead([item.id]);
    if (item.link) void navigate(item.link);
  };

  return (
    <>
      <Tooltip title={t('notifications.title')}>
        <IconButton onClick={(event) => setAnchor(event.currentTarget)} aria-label={t('notifications.open', { count: unread })}>
          {/* The button's name already says the count; screen readers skip the badge. */}
          <Badge badgeContent={unread || null} color="error" max={99} slotProps={{ badge: { 'aria-hidden': true } }}>
            <NotificationsNoneRoundedIcon />
          </Badge>
        </IconButton>
      </Tooltip>
      <Popover
        open={!!anchor}
        anchorEl={anchor}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
        transformOrigin={{ vertical: 'top', horizontal: 'right' }}
        slotProps={{ paper: { sx: { width: { xs: 'calc(100vw - 32px)', sm: 380 } } } }}
      >
        <Stack direction="row" sx={{ alignItems: 'center', justifyContent: 'space-between', px: 2, py: 1 }}>
          <Typography variant="subtitle1">{t('notifications.title')}</Typography>
          <Button size="small" disabled={unread === 0} onClick={() => void markRead()}>
            {t('notifications.markAll')}
          </Button>
        </Stack>
        <Divider />
        <List dense sx={{ maxHeight: 420, overflowY: 'auto' }} aria-label={t('notifications.title')}>
          {(query.data?.results ?? []).map((item) => (
            <ListItemButton key={item.id} selected={!item.read} onClick={() => open(item)}>
              <ListItemText
                primary={t(`notifications.kinds.${item.kind}`, item.params as Record<string, unknown>)}
                secondary={formatDateTime(item.created_at)}
                slotProps={{ primary: { sx: { fontWeight: item.read ? 400 : 600 } } }}
              />
            </ListItemButton>
          ))}
          {query.data?.results.length === 0 && (
            <Typography variant="hint" sx={{ px: 2, py: 2 }}>
              {t('notifications.empty')}
            </Typography>
          )}
        </List>
      </Popover>
    </>
  );
}
