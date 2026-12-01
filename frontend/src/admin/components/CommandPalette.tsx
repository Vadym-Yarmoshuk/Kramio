import * as React from 'react';
import Autocomplete from '@mui/material/Autocomplete';
import Dialog from '@mui/material/Dialog';
import InputAdornment from '@mui/material/InputAdornment';
import ListItemIcon from '@mui/material/ListItemIcon';
import ListItemText from '@mui/material/ListItemText';
import type { PopperProps } from '@mui/material/Popper';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import ArrowForwardRoundedIcon from '@mui/icons-material/ArrowForwardRounded';
import Inventory2RoundedIcon from '@mui/icons-material/Inventory2Rounded';
import PersonRoundedIcon from '@mui/icons-material/PersonRounded';
import ReceiptLongRoundedIcon from '@mui/icons-material/ReceiptLongRounded';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { api, withQuery } from '../../api/client';
import type { SearchResults } from '../../api/types';
import type { SidebarNavigationItem } from '../../layout/dashboard/DashboardSidebar';
import { useSession } from '../../session/SessionProvider';

interface Entry {
  key: string;
  group: 'pages' | 'orders' | 'products' | 'customers';
  title: string;
  detail?: string;
  href: string;
  icon: React.ReactNode;
}

/** Lower case, no accents, ł as l: "Łódź" → "lodz". */
export function plain(text: string): string {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').replace(/ł/gi, 'l').toLowerCase();
}

function useDebounced(value: string, delay = 200): string {
  const [debounced, setDebounced] = React.useState(value);
  React.useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

/** The result list stays in the window under the field instead of floating over the page. */
function InlinePopup({ children, className, id }: PopperProps) {
  return (
    <div className={className} id={id}>
      {children as React.ReactNode}
    </div>
  );
}

/**
 * Ctrl+K window: pages of the panel and the organization's orders, products and customers
 * (plan U3.15). MUI Autocomplete gives the combobox and listbox roles and the keyboard.
 */
export default function CommandPalette({ open, onClose, pages }: { open: boolean; onClose: () => void; pages: SidebarNavigationItem[] }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { organization } = useSession();
  const [text, setText] = React.useState('');
  const query = useDebounced(text.trim());
  const search = useQuery({
    queryKey: ['org', organization?.id, 'global-search', query],
    queryFn: () => api<SearchResults>(withQuery('/api/v1/search/', { q: query })),
    enabled: open && query.length >= 2,
    staleTime: 30_000,
  });

  const entries = React.useMemo<Entry[]>(() => {
    const wanted = plain(text.trim());
    const pageEntries: Entry[] = pages
      .filter((item): item is Extract<SidebarNavigationItem, { kind: 'page' }> => item.kind === 'page')
      .filter((item) => !wanted || plain(item.title).includes(wanted))
      .map((item) => ({ key: `page-${item.id}`, group: 'pages', title: item.title, href: item.href, icon: item.icon ?? <ArrowForwardRoundedIcon /> }));
    const data = query.length >= 2 ? search.data : undefined;
    return [
      ...pageEntries,
      ...(data?.orders ?? []).map<Entry>((order) => ({
        key: `order-${order.id}`,
        group: 'orders',
        title: `${t('commandPalette.order')} ${order.number}`,
        detail: `${order.customer} · ${order.total} ${order.currency} · ${t(`status.order.${order.status}`, { defaultValue: order.status })}`,
        href: `/orders/${order.id}`,
        icon: <ReceiptLongRoundedIcon />,
      })),
      ...(data?.products ?? []).map<Entry>((product) => ({
        key: `product-${product.id}`,
        group: 'products',
        title: product.name,
        detail: product.store,
        href: `/products/${product.id}`,
        icon: <Inventory2RoundedIcon />,
      })),
      ...(data?.customers ?? []).map<Entry>((customer) => ({
        key: `customer-${customer.id}`,
        group: 'customers',
        title: customer.name || customer.email,
        detail: customer.name ? customer.email : undefined,
        href: `/customers/${customer.id}`,
        icon: <PersonRoundedIcon />,
      })),
    ];
  }, [pages, text, query, search.data, t]);

  const close = () => {
    setText('');
    onClose();
  };

  return (
    <Dialog open={open} onClose={close} fullWidth maxWidth="sm" slotProps={{ paper: { sx: { alignSelf: 'flex-start', mt: { xs: 2, sm: 10 } } } }}>
      <Autocomplete<Entry>
        open
        autoHighlight
        forcePopupIcon={false}
        options={entries}
        value={null}
        inputValue={text}
        filterOptions={(options) => options} // pages are filtered above, data on the server
        groupBy={(entry) => t(`commandPalette.groups.${entry.group}`)}
        getOptionLabel={(entry) => entry.title}
        getOptionKey={(entry) => entry.key}
        isOptionEqualToValue={(option, value) => option.key === value.key}
        onInputChange={(_, value, reason) => {
          if (reason === 'input' || reason === 'clear') setText(value);
        }}
        onChange={(_, entry) => {
          if (!entry) return;
          close();
          void navigate(entry.href);
        }}
        onClose={(_, reason) => {
          if (reason === 'escape') close();
        }}
        loading={search.isFetching && entries.length === 0}
        loadingText={t('commandPalette.searching')}
        noOptionsText={t(query.length >= 2 ? 'commandPalette.noResults' : 'commandPalette.empty')}
        slots={{ popper: InlinePopup }}
        slotProps={{ paper: { elevation: 0, square: true }, listbox: { sx: { maxHeight: 420 } } }}
        renderOption={(props, entry) => {
          const { key, ...optionProps } = props;
          return (
            <li key={key} {...optionProps}>
              <ListItemIcon>{entry.icon}</ListItemIcon>
              <ListItemText primary={entry.title} secondary={entry.detail} />
            </li>
          );
        }}
        renderInput={(params) => (
          <TextField
            {...params}
            autoFocus
            placeholder={t('commandPalette.placeholder')}
            slotProps={{
              ...params.slotProps,
              htmlInput: { ...params.slotProps.htmlInput, 'aria-label': t('commandPalette.label'), maxLength: 100 },
              input: {
                ...params.slotProps.input,
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchRoundedIcon />
                  </InputAdornment>
                ),
              },
            }}
          />
        )}
        sx={{ p: 1 }}
      />
      <Typography variant="caption" color="textSecondary" sx={{ px: 3, pb: 1.5 }}>
        {t('commandPalette.hint')}
      </Typography>
    </Dialog>
  );
}
