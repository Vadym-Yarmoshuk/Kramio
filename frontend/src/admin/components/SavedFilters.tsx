import * as React from 'react';
import Button from '@mui/material/Button';
import Checkbox from '@mui/material/Checkbox';
import Chip from '@mui/material/Chip';
import Divider from '@mui/material/Divider';
import FormControlLabel from '@mui/material/FormControlLabel';
import IconButton from '@mui/material/IconButton';
import ListItemText from '@mui/material/ListItemText';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import BookmarksOutlinedIcon from '@mui/icons-material/BookmarksOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutlineOutlined';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { SavedFilter } from '../../api/types';
import FormDialog from '../../components/FormDialog';
import useNotifications from '../../hooks/useNotifications/useNotifications';
import { useSession } from '../../session/SessionProvider';

type ListName = 'orders' | 'products' | 'customers';

/**
 * Saved filters of a list (plan U3.14b): apply one, save the current filters, delete.
 * `current` holds the list's filters now; empty values are left out.
 */
export default function SavedFilters({ list, current, onApply }: { list: ListName; current: Record<string, string>; onApply: (query: Record<string, string>) => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const notifications = useNotifications();
  const { organization, can } = useSession();
  const [anchor, setAnchor] = React.useState<HTMLElement | null>(null);
  const [saving, setSaving] = React.useState(false);
  const [form, setForm] = React.useState({ name: '', shared: false });
  const queryKey = ['org', organization?.id, 'saved-filters', list];
  const query = useQuery({ queryKey, queryFn: () => api<SavedFilter[]>(withQuery('/api/v1/saved-filters/', { list })) });
  const active = Object.fromEntries(Object.entries(current).filter(([, value]) => value));
  const share = can('manageMembers');

  const remove = async (item: SavedFilter) => {
    try {
      await api(`/api/v1/saved-filters/${item.id}/`, { method: 'DELETE' });
      await queryClient.invalidateQueries({ queryKey });
    } catch (error) {
      notifications.show((error as Error).message, { severity: 'error', autoHideDuration: 6000 });
    }
  };

  return (
    <>
      <Button variant="outlined" startIcon={<BookmarksOutlinedIcon />} onClick={(event) => setAnchor(event.currentTarget)}>
        {t('savedFilters.button')}
      </Button>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        {(query.data ?? []).map((item) => (
          <MenuItem
            key={item.id}
            onClick={() => {
              setAnchor(null);
              onApply(item.query);
            }}
          >
            <ListItemText primary={item.name} secondary={item.mine ? undefined : item.owner_name} />
            {item.shared && <Chip size="small" label={t('savedFilters.team')} sx={{ ml: 1 }} />}
            {(item.mine || (item.shared && share)) && (
              <IconButton
                size="small"
                edge="end"
                aria-label={t('savedFilters.delete', { name: item.name })}
                onClick={(event) => {
                  event.stopPropagation();
                  void remove(item);
                }}
                sx={{ ml: 1 }}
              >
                <DeleteOutlineIcon fontSize="small" />
              </IconButton>
            )}
          </MenuItem>
        ))}
        {query.data?.length === 0 && (
          <MenuItem disabled>
            <Typography variant="hint">{t('savedFilters.none')}</Typography>
          </MenuItem>
        )}
        <Divider />
        <MenuItem
          disabled={Object.keys(active).length === 0}
          onClick={() => {
            setAnchor(null);
            setForm({ name: '', shared: false });
            setSaving(true);
          }}
        >
          {t('savedFilters.save')}
        </MenuItem>
      </Menu>
      <FormDialog
        open={saving}
        onClose={() => setSaving(false)}
        title={t('savedFilters.save')}
        submitLabel={t('common.save')}
        submitDisabled={!form.name.trim()}
        onSubmit={async () => {
          await api('/api/v1/saved-filters/', { method: 'POST', body: { list, name: form.name, query: active, shared: form.shared } });
          await queryClient.invalidateQueries({ queryKey });
          notifications.show(t('savedFilters.saved'), { severity: 'success', autoHideDuration: 3000 });
        }}
      >
        <TextField label={t('common.name')} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} autoFocus required slotProps={{ htmlInput: { maxLength: 80 } }} />
        {share && <FormControlLabel control={<Checkbox checked={form.shared} onChange={(event) => setForm({ ...form, shared: event.target.checked })} />} label={t('savedFilters.share')} />}
      </FormDialog>
    </>
  );
}
