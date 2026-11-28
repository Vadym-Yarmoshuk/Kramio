// Data Grid (adapted from the MUI dashboard template, MIT).
import type { Theme } from '@mui/material/styles';
import type { DataGridComponents } from '@mui/x-data-grid/themeAugmentation';
import { checkboxClasses } from '@mui/material/Checkbox';
import { iconButtonClasses } from '@mui/material/IconButton';
import { inputBaseClasses } from '@mui/material/InputBase';
import { listClasses } from '@mui/material/List';
import { listItemIconClasses } from '@mui/material/ListItemIcon';
import { menuItemClasses } from '@mui/material/MenuItem';
import { paperClasses } from '@mui/material/Paper';
import { tablePaginationClasses } from '@mui/material/TablePagination';
import { gridClasses } from '@mui/x-data-grid';
import { tokens } from '../utils';

/** Borderless icon buttons inside the grid (sort, menu, filter). */
const quietIconButton = (theme: Theme) => ({
  border: 'none',
  backgroundColor: 'transparent',
  color: tokens(theme).palette.text.secondary,
  '&:hover': { backgroundColor: tokens(theme).palette.action.hover },
  '&:active': { backgroundColor: tokens(theme).palette.action.selected },
});

export const dataGridCustomizations: DataGridComponents<Theme> = {
  MuiDataGrid: {
    styleOverrides: {
      root: ({ theme }) => ({
        '--DataGrid-overlayHeight': '300px',
        overflow: 'clip',
        borderColor: tokens(theme).palette.divider,
        backgroundColor: tokens(theme).palette.background.default,
        [`& .${gridClasses.columnHeader}`]: { backgroundColor: tokens(theme).palette.background.paper },
        [`& .${gridClasses.footerContainer}`]: { backgroundColor: tokens(theme).palette.background.paper },
        [`& .${checkboxClasses.root}`]: {
          padding: theme.spacing(0.5),
          '& > svg': { fontSize: '1rem' },
        },
        [`& .${tablePaginationClasses.root}`]: {
          marginRight: theme.spacing(1),
          [`& .${iconButtonClasses.root}`]: {
            maxHeight: 32,
            maxWidth: 32,
            '& > svg': { fontSize: '1rem' },
          },
        },
      }),
      cell: ({ theme }) => ({ borderTopColor: tokens(theme).palette.divider }),
      menu: ({ theme }) => ({
        borderRadius: theme.shape.borderRadius,
        backgroundImage: 'none',
        [`& .${paperClasses.root}`]: { border: '1px solid', borderColor: tokens(theme).palette.divider },
        [`& .${menuItemClasses.root}`]: { margin: '0 4px' },
        [`& .${listItemIconClasses.root}`]: { marginRight: 0 },
        [`& .${listClasses.root}`]: { paddingLeft: 0, paddingRight: 0 },
      }),
      row: ({ theme }) => ({
        '&:last-of-type': { borderBottom: '1px solid', borderColor: tokens(theme).palette.divider },
        '&:hover': { backgroundColor: tokens(theme).palette.action.hover },
        '&.Mui-selected': {
          background: tokens(theme).palette.action.selected,
          '&:hover': { backgroundColor: tokens(theme).palette.action.hover },
        },
      }),
      iconButtonContainer: ({ theme }) => ({ [`& .${iconButtonClasses.root}`]: quietIconButton(theme) }),
      menuIconButton: ({ theme }) => quietIconButton(theme),
      filterForm: ({ theme }) => ({ gap: theme.spacing(1), alignItems: 'flex-end' }),
      columnsManagementHeader: ({ theme }) => ({ paddingRight: theme.spacing(3), paddingLeft: theme.spacing(3) }),
      columnHeaderTitleContainer: { flexGrow: 1, justifyContent: 'space-between' },
      columnHeaderDraggableContainer: { paddingRight: 2 },
      toolbar: ({ theme }) => ({ backgroundColor: tokens(theme).palette.background.paper }),
      toolbarQuickFilter: {
        [`& .${inputBaseClasses.root}`]: { marginLeft: 6, marginRight: 6 },
        [`& .${iconButtonClasses.root}`]: { height: '36px', width: '36px' },
        [`& .${iconButtonClasses.edgeEnd}`]: { border: 'none', height: '28px', width: '28px' },
      },
    },
  },
};
