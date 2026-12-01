import * as React from 'react';
import Avatar from '@mui/material/Avatar';
import Divider from '@mui/material/Divider';
import IconButton from '@mui/material/IconButton';
import ListItemIcon from '@mui/material/ListItemIcon';
import ListItemText from '@mui/material/ListItemText';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import Select from '@mui/material/Select';
import Stack from '@mui/material/Stack';
import Tooltip from '@mui/material/Tooltip';
import LogoutRoundedIcon from '@mui/icons-material/LogoutRounded';
import OpenInNewRoundedIcon from '@mui/icons-material/OpenInNewRounded';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import { useTranslation } from 'react-i18next';
import LanguageSwitcher from '../../components/LanguageSwitcher';
import NotificationBell from './NotificationBell';
import { useSession } from '../../session/SessionProvider';
import useNotifications from '../../hooks/useNotifications/useNotifications';

export default function HeaderControls({ onSearch }: { onSearch?: () => void }) {
  const { t } = useTranslation();
  const session = useSession();
  const notifications = useNotifications();
  const [anchor, setAnchor] = React.useState<HTMLElement | null>(null);
  const initials = (session.user?.display_name || session.user?.email || '?').slice(0, 1).toUpperCase();

  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
      {onSearch && <NotificationBell />}
      {onSearch && (
        <Tooltip title={t('commandPalette.open')}>
          <IconButton onClick={onSearch} aria-label={t('commandPalette.open')}>
            <SearchRoundedIcon />
          </IconButton>
        </Tooltip>
      )}
      {session.organizations.length > 0 && (
        <Select
          size="small"
          value={session.organization?.id ?? ''}
          aria-label={t('layout.organization')}
          displayEmpty
          onChange={(event) => {
            session.selectOrganization(event.target.value).catch((error: Error) =>
              notifications.show(error.message, { severity: 'error', autoHideDuration: 5000 }),
            );
          }}
          sx={{ minWidth: { xs: 120, sm: 180 }, display: { xs: 'none', sm: 'flex' } }}
        >
          {session.organizations.map((organization) => (
            <MenuItem key={organization.id} value={organization.id}>
              {organization.name}
            </MenuItem>
          ))}
        </Select>
      )}
      {session.stores.length > 0 && (
        <Select
          size="small"
          value={session.store?.id ?? ''}
          aria-label={t('layout.store')}
          onChange={(event) => session.selectStore(event.target.value)}
          sx={{ minWidth: { xs: 120, sm: 160 } }}
        >
          {session.stores.map((store) => (
            <MenuItem key={store.id} value={store.id}>
              {store.name}
            </MenuItem>
          ))}
        </Select>
      )}
      {session.store?.status === 'active' && (
        <Tooltip title={t('layout.openStorefront')}>
          <IconButton size="small" href={session.store.storefront_url} target="_blank" rel="noreferrer">
            <OpenInNewRoundedIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      )}
      <LanguageSwitcher />
      <IconButton size="small" onClick={(event) => setAnchor(event.currentTarget)} aria-label={t('layout.account')}>
        <Avatar sx={{ width: 28, height: 28, fontSize: 14 }}>{initials}</Avatar>
      </IconButton>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        <MenuItem disabled>
          <ListItemText
            primary={session.user?.display_name || session.user?.email}
            secondary={session.organization ? t(`roles.${session.organization.role}`) : undefined}
          />
        </MenuItem>
        <Divider />
        <MenuItem onClick={() => void session.logout()}>
          <ListItemIcon>
            <LogoutRoundedIcon fontSize="small" />
          </ListItemIcon>
          {t('layout.signOut')}
        </MenuItem>
      </Menu>
    </Stack>
  );
}
