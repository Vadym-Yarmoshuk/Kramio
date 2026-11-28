import type { Meta, StoryObj } from '@storybook/react-vite';
import Box from '@mui/material/Box';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import { paletteVar } from '../utils';

const STATUSES = ['success', 'warning', 'error', 'info'];
const GROUPS = [
  { title: 'Text', roles: ['text.primary', 'text.secondary', 'text.disabled'] },
  { title: 'Surfaces', roles: ['background.default', 'background.paper', 'background.subtle'] },
  { title: 'Borders', roles: ['border.subtle', 'border.default', 'border.strong'] },
  { title: 'Primary and secondary', roles: ['primary.main', 'primary.contrastText', 'secondary.main', 'secondary.contrastText'] },
  ...STATUSES.map((status) => ({
    title: status[0].toUpperCase() + status.slice(1),
    roles: [`${status}.main`, `${status}.soft`, `${status}.softBorder`, `${status}.softText`],
  })),
];

function Swatch({ role }: { role: string }) {
  return (
    <Stack spacing={0.5} sx={{ width: 150 }}>
      <Box sx={{ height: 56, borderRadius: 1, border: '1px solid', borderColor: 'divider', backgroundColor: paletteVar(role) }} />
      <Typography variant="caption">{role}</Typography>
    </Stack>
  );
}

/** The colour roles of colorSchemes.ts. Switch White and Black in the toolbar. */
function Roles() {
  return (
    <Stack spacing={3}>
      {GROUPS.map((group) => (
        <Stack key={group.title} spacing={1}>
          <Typography variant="subtitle2">{group.title}</Typography>
          <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 2 }}>
            {group.roles.map((role) => (
              <Swatch key={role} role={role} />
            ))}
          </Stack>
        </Stack>
      ))}
    </Stack>
  );
}

const meta = { title: 'Theme/Colours', component: Roles } satisfies Meta<typeof Roles>;
export default meta;

export const ColourRoles: StoryObj<typeof meta> = {};
