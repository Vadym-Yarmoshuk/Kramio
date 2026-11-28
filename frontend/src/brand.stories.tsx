import type { Meta, StoryObj } from '@storybook/react-vite';
import Stack from '@mui/material/Stack';
import { BrandLogo, BrandMark } from './brand';

/** The product's own logo (VITE_APP_NAME); it follows the theme's primary colour. */
function Brand() {
  return (
    <Stack spacing={2} sx={{ alignItems: 'flex-start' }}>
      <BrandLogo />
      <Stack direction="row" spacing={2} sx={{ alignItems: 'center' }}>
        <BrandMark size={20} />
        <BrandMark size={28} />
        <BrandMark size={48} />
      </Stack>
    </Stack>
  );
}

const meta = { title: 'Brand/Logo', component: Brand } satisfies Meta<typeof Brand>;
export default meta;

export const Logo: StoryObj<typeof meta> = {};
