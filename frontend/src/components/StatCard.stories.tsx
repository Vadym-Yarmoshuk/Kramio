import type { Meta, StoryObj } from '@storybook/react-vite';
import Box from '@mui/material/Box';
import StatCard from './StatCard';

const labels = Array.from({ length: 30 }, (_, index) => `Day ${index + 1}`);
const rising = labels.map((_, index) => 200 + index * 12 + ((index * 37) % 90));

const meta = {
  title: 'Components/StatCard',
  component: StatCard,
  decorators: [
    (Story) => (
      <Box sx={{ width: 300 }}>
        <Story />
      </Box>
    ),
  ],
  args: {
    title: 'Revenue',
    value: 'PLN 7,217.64',
    interval: 'Last 30 days',
    trend: 'up',
    trendLabel: '+18%',
    data: rising,
    labels,
  },
} satisfies Meta<typeof StatCard>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Up: Story = {};
export const Down: Story = { args: { title: 'Orders', value: '40', trend: 'down', trendLabel: '-12%', data: rising.toReversed() } };
export const Neutral: Story = { args: { title: 'Average order value', value: 'PLN 180.44', trend: 'neutral', trendLabel: null } };
