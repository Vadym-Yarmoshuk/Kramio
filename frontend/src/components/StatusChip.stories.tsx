import type { Meta, StoryObj } from '@storybook/react-vite';
import Stack from '@mui/material/Stack';
import StatusChip from './StatusChip';

const meta = {
  title: 'Components/StatusChip',
  component: StatusChip,
  args: { kind: 'order', value: 'completed' },
  argTypes: {
    kind: { control: 'select', options: ['order', 'payment', 'product', 'store', 'member', 'refund'] },
  },
} satisfies Meta<typeof StatusChip>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Single: Story = {};

const ORDER = ['draft', 'confirmed', 'processing', 'shipped', 'completed', 'cancelled', 'refunded'];
const PAYMENT = ['pending', 'paid', 'failed', 'cancelled', 'partially_refunded', 'refunded', 'not_required'];

/** Every order and payment status, translated (switch the language in the toolbar). */
export const OrderAndPaymentStatuses: Story = {
  render: () => (
    <Stack spacing={1.5}>
      <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
        {ORDER.map((value) => (
          <StatusChip key={value} kind="order" value={value} />
        ))}
      </Stack>
      <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
        {PAYMENT.map((value) => (
          <StatusChip key={value} kind="payment" value={value} />
        ))}
      </Stack>
    </Stack>
  ),
};
