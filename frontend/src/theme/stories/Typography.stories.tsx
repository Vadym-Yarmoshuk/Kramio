import type { Meta, StoryObj } from '@storybook/react-vite';
import Stack from '@mui/material/Stack';
import Typography, { type TypographyProps } from '@mui/material/Typography';

const VARIANTS: TypographyProps['variant'][] = [
  'h1',
  'h2',
  'h3',
  'h4',
  'h5',
  'h6',
  'subtitle1',
  'subtitle2',
  'body1',
  'body2',
  'hint',
  'caption',
  'overline',
];

/** Typography from primitives.ts. `hint`, `caption` and `overline` are secondary text. */
function Scale() {
  return (
    <Stack spacing={1.5}>
      {VARIANTS.map((variant) => (
        <Typography key={variant} variant={variant}>
          {variant}: Fresh specialty coffee, roasted every Monday
        </Typography>
      ))}
    </Stack>
  );
}

const meta = { title: 'Theme/Typography', component: Scale } satisfies Meta<typeof Scale>;
export default meta;

export const TypeScale: StoryObj<typeof meta> = {};
