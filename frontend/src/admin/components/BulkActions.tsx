import * as React from 'react';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import ArrowDropDownRoundedIcon from '@mui/icons-material/ArrowDropDownRounded';
import type { GridRowId, GridRowSelectionModel } from '@mui/x-data-grid';
import { useTranslation } from 'react-i18next';
import type { BulkResult } from '../../api/types';

const EMPTY: GridRowSelectionModel = { type: 'include', ids: new Set() };

/** Row selection of a server-paginated DataGrid; "select all" means the visible rows. */
export function useBulkSelection(visibleIds: string[]) {
  const [model, setModel] = React.useState<GridRowSelectionModel>(EMPTY);
  const ids = React.useMemo(() => {
    if (model.type === 'include') return [...model.ids].map(String);
    return visibleIds.filter((id) => !model.ids.has(id as GridRowId));
  }, [model, visibleIds]);
  return { model, setModel, ids, clear: () => setModel(EMPTY) };
}

/** The bar above a list while rows are selected: the count, the actions, "clear". */
export function BulkBar({ count, onClear, children }: { count: number; onClear: () => void; children: React.ReactNode }) {
  const { t } = useTranslation();
  if (count === 0) return null;
  return (
    <Alert severity="info" icon={false} action={<Button onClick={onClear}>{t('bulk.clear')}</Button>}>
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: { sm: 'center' } }}>
        <Typography variant="subtitle2">{t('bulk.selected', { count })}</Typography>
        {children}
      </Stack>
    </Alert>
  );
}

/** A button with a menu of choices (for example the new status). */
export function BulkMenu({ label, options, onChoose, disabled }: { label: string; options: { value: string; label: string }[]; onChoose: (value: string) => void; disabled?: boolean }) {
  const [anchor, setAnchor] = React.useState<HTMLElement | null>(null);
  return (
    <>
      <Button size="small" variant="outlined" endIcon={<ArrowDropDownRoundedIcon />} disabled={disabled} onClick={(event) => setAnchor(event.currentTarget)}>
        {label}
      </Button>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        {options.map((option) => (
          <MenuItem
            key={option.value}
            onClick={() => {
              setAnchor(null);
              onChoose(option.value);
            }}
          >
            {option.label}
          </MenuItem>
        ))}
      </Menu>
    </>
  );
}

/** What a bulk action did: the number changed and each item left unchanged with the reason. */
export function BulkResultDialog({ result, onClose }: { result: BulkResult | null; onClose: () => void }) {
  const { t } = useTranslation();
  return (
    <Dialog open={!!result} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>{t('bulk.resultTitle')}</DialogTitle>
      <DialogContent>
        {result && (
          <Stack spacing={1}>
            <Alert severity={result.skipped.length || result.not_found ? 'warning' : 'success'}>
              {t('bulk.changed', { count: result.changed })}
              {result.skipped.length > 0 && ` · ${t('bulk.skipped', { count: result.skipped.length })}`}
              {result.not_found > 0 && ` · ${t('bulk.notFound', { count: result.not_found })}`}
            </Alert>
            {result.skipped.length > 0 && (
              <List dense disablePadding>
                {result.skipped.map((item) => (
                  <ListItem key={item.id} disableGutters>
                    <ListItemText primary={item.title} secondary={item.reason} />
                  </ListItem>
                ))}
              </List>
            )}
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t('common.close')}</Button>
      </DialogActions>
    </Dialog>
  );
}
