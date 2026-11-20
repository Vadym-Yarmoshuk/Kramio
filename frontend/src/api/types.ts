/** Shapes returned by the Django API. Money is a decimal string to avoid float rounding. */

export type Money = string;

export type OrganizationRole =
  | 'owner'
  | 'admin'
  | 'manager'
  | 'sales'
  | 'warehouse'
  | 'accountant'
  | 'viewer';

export interface CurrentUser {
  id: string;
  email: string;
  display_name: string;
  is_superuser: boolean;
  groups: string[];
}

export interface OrganizationChoice {
  id: string;
  name: string;
  slug: string;
  role: OrganizationRole;
}

export interface OrganizationsResponse {
  organizations: OrganizationChoice[];
  selected_organization_id: string | null;
}

export interface Member {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: OrganizationRole;
  status: 'active' | 'suspended';
  joined_at: string | null;
  can_manage: boolean;
}

export interface Invitation {
  id: string;
  email: string;
  role: OrganizationRole;
  expires_at: string;
  created_at?: string;
  invitation_url?: string;
}

export type StoreStatus = 'draft' | 'active' | 'suspended';

export interface Store {
  id: string;
  organization: string;
  name: string;
  slug: string;
  default_currency: string;
  default_locale: string;
  timezone: string;
  status: StoreStatus;
  tagline: string;
  /** "#RRGGBB" or empty. */
  primary_color: string;
  logo_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface CheckoutSettings {
  vat_rate_percent: string;
  shipping_countries: string[];
  bank_transfer_enabled: boolean;
  bank_recipient: string;
  bank_account: string;
  bank_transfer_due_days: number;
  terms_url: string;
  terms_version: string;
  withdrawal_days: number;
  updated_at: string;
}

export interface ShippingMethod {
  id: string;
  code: string;
  name: string;
  price: Money;
  free_from: Money | null;
  is_active: boolean;
  position: number;
}

export type ProductStatus = 'draft' | 'active' | 'archived';
export type ProductType = 'physical' | 'digital';

export interface CategorySummary {
  id: string;
  name: string;
  slug: string;
  status: string;
}

export interface Product {
  id: string;
  organization_id: string;
  store_id: string;
  product_type: ProductType;
  name: string;
  slug: string;
  description: string;
  status: ProductStatus;
  categories: CategorySummary[];
  created_at: string;
  updated_at: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Price {
  id: string;
  variant_id: string;
  amount: Money;
  currency: string;
}

export interface Variant {
  id: string;
  product_id: string;
  sku: string;
  attributes: Record<string, string>;
  status: 'active' | 'archived';
  prices: Price[];
}

export interface ProductImage {
  id: string;
  product_id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  width: number;
  height: number;
  alt_text: string;
  position: number;
  image_url: string;
}

export interface Category {
  id: string;
  store_id: string;
  parent_id: string | null;
  name: string;
  slug: string;
  description: string;
  status: 'active' | 'archived';
}

export interface Warehouse {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface StockItem {
  id: string;
  warehouse_id: string;
  warehouse: string;
  variant_id: string;
  sku: string;
  product: string;
  quantity: number;
  reserved_quantity: number;
}

export interface StockMovement {
  id: string;
  warehouse: string;
  sku: string;
  product: string;
  delta: number;
  reason: string;
  created_by: string;
  created_at: string;
}

export interface Customer {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  created_at: string;
}

export interface Address {
  id?: string;
  address_type?: 'billing' | 'shipping';
  first_name: string;
  last_name: string;
  company?: string;
  line1: string;
  line2?: string;
  city: string;
  region?: string;
  postal_code: string;
  country_code: string;
  phone?: string;
  is_default?: boolean;
}

export type OrderStatus =
  | 'draft'
  | 'confirmed'
  | 'processing'
  | 'shipped'
  | 'completed'
  | 'cancelled'
  | 'refunded';

export type PaymentStatus =
  | 'not_required'
  | 'pending'
  | 'paid'
  | 'failed'
  | 'cancelled'
  | 'refunded';

export interface OrderItem {
  id: string;
  variant_id: string;
  product_name: string;
  sku: string;
  product_type: ProductType;
  quantity: number;
  unit_price: Money;
  line_total: Money;
}

export interface Order {
  id: string;
  number: string;
  store_id: string;
  store_name: string;
  warehouse_name: string | null;
  customer: Customer;
  shipping_address: Partial<Address>;
  billing_address: Partial<Address>;
  status: OrderStatus;
  source: 'panel' | 'checkout';
  payment_status: PaymentStatus;
  currency: string;
  items: OrderItem[];
  shipping_method: string;
  shipping_method_name: string;
  shipping_total: Money;
  tax_total: Money;
  total: Money;
  invoice_requested: boolean;
  buyer_tax_id: string;
  status_history: { from_status: string; to_status: string; changed_by: string; created_at: string }[];
  created_at: string;
  updated_at: string;
}

export interface OrderStats {
  store_id: string;
  currency: string;
  days: number;
  current: { orders: number; revenue: Money; average_order_value: Money };
  previous: { orders: number; revenue: Money; average_order_value: Money };
  awaiting_payment: number;
  by_status: Partial<Record<OrderStatus, number>>;
  series: { date: string; orders: number; revenue: Money }[];
  top_products: { product_name: string; quantity: number; revenue: Money }[];
}
