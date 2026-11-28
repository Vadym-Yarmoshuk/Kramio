// Theme menu: White, Black or the system setting (adapted from the MUI templates, MIT).
import * as React from 'react';
import DarkModeIcon from '@mui/icons-material/DarkModeRounded';
import LightModeIcon from '@mui/icons-material/LightModeRounded';
import IconButton, { type IconButtonOwnProps } from '@mui/material/IconButton';
import Menu from '@mui/material/Menu';
import MenuItem from '@mui/material/MenuItem';
import Skeleton from '@mui/material/Skeleton';
import Tooltip from '@mui/material/Tooltip';
import { useColorScheme } from '@mui/material/styles';
import { useTranslation } from 'react-i18next';

type Mode = 'system' | 'light' | 'dark';

export default function ColorModeMenu(props: IconButtonOwnProps) {
  const { t } = useTranslation();
  const { mode, systemMode, setMode } = useColorScheme();
  const [anchorEl, setAnchorEl] = React.useState<null | HTMLElement>(null);
  const open = Boolean(anchorEl);

  if (!mode) {
    // The mode is known only after the first render; keep the place of the button.
    return <Skeleton variant="rounded" width="2.25rem" height="2.25rem" />;
  }
  const resolvedMode = (mode === 'system' ? systemMode : mode) ?? 'light';
  const choose = (target: Mode) => () => {
    setMode(target);
    setAnchorEl(null);
  };
  const options: { mode: Mode; label: string }[] = [
    { mode: 'system', label: t('theme.system') },
    { mode: 'light', label: t('theme.white') },
    { mode: 'dark', label: t('theme.black') },
  ];

  return (
    <React.Fragment>
      <Tooltip title={t('theme.label')} enterDelay={1000}>
        <IconButton
          onClick={(event) => setAnchorEl(event.currentTarget)}
          size="small"
          aria-label={t('theme.label')}
          aria-controls={open ? 'color-scheme-menu' : undefined}
          aria-haspopup="true"
          aria-expanded={open ? 'true' : undefined}
          {...props}
        >
          {resolvedMode === 'dark' ? <DarkModeIcon /> : <LightModeIcon />}
        </IconButton>
      </Tooltip>
      <Menu
        anchorEl={anchorEl}
        id="color-scheme-menu"
        open={open}
        onClose={() => setAnchorEl(null)}
        transformOrigin={{ horizontal: 'right', vertical: 'top' }}
        anchorOrigin={{ horizontal: 'right', vertical: 'bottom' }}
      >
        {options.map((option) => (
          <MenuItem key={option.mode} selected={mode === option.mode} onClick={choose(option.mode)}>
            {option.label}
          </MenuItem>
        ))}
      </Menu>
    </React.Fragment>
  );
}
