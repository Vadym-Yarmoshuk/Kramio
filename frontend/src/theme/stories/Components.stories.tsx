import * as React from 'react';
import type { Meta, StoryObj } from '@storybook/react-vite';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Checkbox from '@mui/material/Checkbox';
import Chip from '@mui/material/Chip';
import FormControlLabel from '@mui/material/FormControlLabel';
import LinearProgress from '@mui/material/LinearProgress';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import Tab from '@mui/material/Tab';
import Tabs from '@mui/material/Tabs';
import TextField from '@mui/material/TextField';
import ToggleButton from '@mui/material/ToggleButton';
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup';
import Typography from '@mui/material/Typography';

/** MUI components as the theme overrides (components/) style them. */
function Showcase({ children }: { children: React.ReactNode }) {
  return <Stack spacing={2}>{children}</Stack>;
}

const meta = { title: 'Theme/Components', component: Showcase } satisfies Meta<typeof Showcase>;
export default meta;
type Story = StoryObj<typeof meta>;

const COLORS = ['primary', 'secondary', 'success', 'warning', 'error', 'info'] as const;

export const Buttons: Story = {
  args: {
    children: (['contained', 'outlined', 'text'] as const).map((variant) => (
      <Stack key={variant} direction="row" spacing={1} sx={{ flexWrap: 'wrap' }}>
        {COLORS.map((color) => (
          <Button key={color} variant={variant} color={color}>
            {color}
          </Button>
        ))}
        <Button variant={variant} disabled>
          disabled
        </Button>
      </Stack>
    )),
  },
};

export const ChipsAndAlerts: Story = {
  args: {
    children: (
      <>
        <Stack direction="row" spacing={1}>
          <Chip label="default" />
          {COLORS.map((color) => (
            <Chip key={color} label={color} color={color} />
          ))}
        </Stack>
        {(['success', 'info', 'warning', 'error'] as const).map((severity) => (
          <Alert key={severity} severity={severity}>
            A {severity} message with the soft colour of its status.
          </Alert>
        ))}
      </>
    ),
  },
};

export const FormFields: Story = {
  args: {
    children: (
      <Stack spacing={3} sx={{ maxWidth: 420 }}>
        <TextField label="Store name" defaultValue="Kramio Coffee Roasters" />
        <TextField label="Tagline" placeholder="Shown under the store name" helperText="Optional" />
        <TextField label="Brand colour" defaultValue="blue" error helperText="Use a hex colour such as #3157D5." />
        <TextField label="Currency" select defaultValue="PLN">
          <MenuItem value="PLN">PLN</MenuItem>
          <MenuItem value="EUR">EUR</MenuItem>
        </TextField>
        <TextField label="Disabled" defaultValue="Read only" disabled />
        <FormControlLabel control={<Checkbox defaultChecked />} label="I accept the store terms" />
      </Stack>
    ),
  },
};

export const SurfacesAndNavigation: Story = {
  args: {
    children: (
      <>
        <Stack direction="row" spacing={2}>
          <Card sx={{ width: 260 }}>
            <CardContent>
              <Typography variant="subtitle2">Card</Typography>
              <Typography variant="hint">Paper surface with a border.</Typography>
            </CardContent>
          </Card>
          <Card variant="outlined" sx={{ width: 260 }}>
            <CardContent>
              <Typography variant="subtitle2">Outlined card</Typography>
              <Typography variant="hint">Sits on the page colour.</Typography>
            </CardContent>
          </Card>
        </Stack>
        <Tabs value={0}>
          <Tab label="General" />
          <Tab label="Branding" />
          <Tab label="Checkout" />
        </Tabs>
        <ToggleButtonGroup exclusive value="30">
          <ToggleButton value="7">7 days</ToggleButton>
          <ToggleButton value="30">30 days</ToggleButton>
          <ToggleButton value="90">90 days</ToggleButton>
        </ToggleButtonGroup>
        <LinearProgress variant="determinate" value={60} sx={{ maxWidth: 420 }} />
      </>
    ),
  },
};
