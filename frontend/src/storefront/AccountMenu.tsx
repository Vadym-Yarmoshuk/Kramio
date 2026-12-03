import * as React from 'react';
import Button from '@mui/material/Button';
import Divider from '@mui/material/Divider';
import IconButton from '@mui/material/IconButton';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import Tooltip from '@mui/material/Tooltip';
import PersonOutlineRoundedIcon from '@mui/icons-material/PersonOutlineRounded';
import { useQueryClient } from '@tanstack/react-query';
import { Link, useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { storePath } from './storeAddress';
import { api } from '../api/client';
import { accountLoginUrl, storefrontBase, useBuyerAccount } from './api';

/** Sign in, or the signed-in buyer's menu (my account, sign out). Hidden when buyer accounts are off. */
export default function AccountMenu({ storeId }: { storeId: string }) {
  const { t } = useTranslation();
  const location = useLocation();
  const queryClient = useQueryClient();
  const accountQuery = useBuyerAccount(storeId);
  const [anchor, setAnchor] = React.useState<HTMLElement | null>(null);
  const state = accountQuery.data;
  if (!state?.enabled) return null;

  if (!state.account) {
    return (
      <Button size="small" href={accountLoginUrl(storeId, location.pathname)} startIcon={<PersonOutlineRoundedIcon />}>
        {t('account.signIn')}
      </Button>
    );
  }

  const signOut = async () => {
    setAnchor(null);
    const { logout_url } = await api<{ logout_url: string }>(`${storefrontBase(storeId)}/account/logout/`, { method: 'POST' });
    await queryClient.invalidateQueries({ queryKey: ['storefront', storeId, 'account'] });
    window.location.assign(logout_url);
  };

  return (
    <>
      <Tooltip title={state.account.email}>
        <IconButton aria-label={t('account.menu')} onClick={(event) => setAnchor(event.currentTarget)}>
          <PersonOutlineRoundedIcon />
        </IconButton>
      </Tooltip>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        <MenuItem disabled>{state.account.email}</MenuItem>
        <Divider />
        <MenuItem component={Link} to={storePath(storeId, 'account')} onClick={() => setAnchor(null)}>
          {t('account.title')}
        </MenuItem>
        <MenuItem onClick={() => void signOut()}>{t('account.signOut')}</MenuItem>
      </Menu>
    </>
  );
}
