import type { Meta, StoryObj } from '@storybook/react-vite';
import Box from '@mui/material/Box';
import type { CatalogProduct } from './api';
import ProductCard from './ProductCard';

const coffee: CatalogProduct = {
  id: '00000000-0000-4000-8000-000000000001',
  slug: 'brazil-santos-espresso',
  name: 'Brazil Santos Espresso',
  description: 'Chocolate, hazelnut and a long, sweet finish.',
  product_type: 'physical',
  currency: 'PLN',
  available: true,
  images: [],
  attributes: [],
  options: [],
  rating: { average: '4.6', count: 12 },
  variants: [
    { id: 'v1', sku: 'BR-250', attributes: { size: '250 g' }, price: '39.00', currency: 'PLN', available: true },
    { id: 'v2', sku: 'BR-1000', attributes: { size: '1 kg' }, price: '129.00', currency: 'PLN', available: true },
  ],
};

/** A storefront product card. Stories make no API calls ("Add to cart" does nothing). */
const meta = {
  title: 'Storefront/ProductCard',
  component: ProductCard,
  decorators: [
    (Story) => (
      <Box sx={{ width: 340 }}>
        <Story />
      </Box>
    ),
  ],
  args: { product: coffee, storeId: 'demo', onAdded: () => {} },
} satisfies Meta<typeof ProductCard>;
export default meta;
type Story = StoryObj<typeof meta>;

export const WithVariants: Story = {};

export const DigitalProduct: Story = {
  args: {
    product: {
      ...coffee,
      slug: 'home-brewing-guide',
      name: 'Home brewing guide (PDF)',
      product_type: 'digital',
      rating: { average: null, count: 0 },
      variants: [{ id: 'v3', sku: 'EBOOK', attributes: { format: 'PDF' }, price: '29.00', currency: 'PLN', available: true }],
    },
  },
};

export const SoldOut: Story = {
  args: {
    product: {
      ...coffee,
      available: false,
      variants: coffee.variants.map((variant) => ({ ...variant, available: false })),
    },
  },
};
