import * as React from 'react';
import type { Meta, StoryObj } from '@storybook/react-vite';
import Container from '@mui/material/Container';
import Grid from '@mui/material/Grid';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import ImageOutlinedIcon from '@mui/icons-material/ImageOutlined';
import { FloatingToolbar, FramedArea, HeroBackdrop, MediaPlaceholder, SidePanel, ThumbnailButton } from '../layout';

/** Themed layout parts from layout.tsx: pages use them instead of colours in `sx`. */
function Parts() {
  const [selected, setSelected] = React.useState(0);
  return (
    <Stack spacing={4}>
      <Stack spacing={1}>
        <Typography variant="subtitle2">FloatingToolbar</Typography>
        <FloatingToolbar variant="dense" disableGutters>
          <Typography sx={{ fontWeight: 700, px: 1 }}>Kramio Coffee Roasters</Typography>
        </FloatingToolbar>
      </Stack>
      <Stack spacing={1}>
        <Typography variant="subtitle2">HeroBackdrop</Typography>
        <HeroBackdrop>
          <Container sx={{ py: 6, textAlign: 'center' }}>
            <Typography variant="h3">Store name</Typography>
          </Container>
        </HeroBackdrop>
      </Stack>
      <Stack spacing={1}>
        <Typography variant="subtitle2">SidePanel (from the md breakpoint)</Typography>
        <Grid container sx={{ minHeight: 160 }}>
          <SidePanel size={{ xs: 12, md: 4 }}>
            <Typography>Order summary</Typography>
          </SidePanel>
          <Grid size={{ xs: 12, md: 8 }} sx={{ p: 3 }}>
            <Typography>Checkout form</Typography>
          </Grid>
        </Grid>
      </Stack>
      <Stack direction="row" spacing={3}>
        <Stack spacing={1}>
          <Typography variant="subtitle2">MediaPlaceholder</Typography>
          <MediaPlaceholder sx={{ width: 160, height: 120, borderRadius: 2 }}>
            <ImageOutlinedIcon color="disabled" />
          </MediaPlaceholder>
        </Stack>
        <Stack spacing={1}>
          <Typography variant="subtitle2">FramedArea</Typography>
          <FramedArea sx={{ width: 220, height: 90 }}>
            <Typography variant="caption">No logo</Typography>
          </FramedArea>
        </Stack>
        <Stack spacing={1}>
          <Typography variant="subtitle2">ThumbnailButton</Typography>
          <Stack direction="row" spacing={1}>
            {[0, 1, 2].map((index) => (
              <ThumbnailButton key={index} type="button" aria-label={`Image ${index + 1}`} selected={selected === index} onClick={() => setSelected(index)} />
            ))}
          </Stack>
        </Stack>
      </Stack>
    </Stack>
  );
}

const meta = { title: 'Theme/Layout parts', component: Parts } satisfies Meta<typeof Parts>;
export default meta;

export const AllParts: StoryObj<typeof meta> = {};
