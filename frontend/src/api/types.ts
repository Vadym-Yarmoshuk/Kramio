/**
 * Types of the Django API, generated from its OpenAPI schema (src/api/generated, do not
 * edit). This file only gives them the short names the app uses. When the API changes,
 * run `just api-types`; the type checker then shows every place that must follow.
 *
 * Money is a decimal string ("12.50"), never a float.
 */
import type * as Api from './generated/model';

export type Money = string;

export type OrganizationRole = Api.MembershipRoleEnum;
export type CurrentUser = Api.CurrentUser;
export type OrganizationChoice = Api.OrganizationChoice;
export type OrganizationsResponse = Api.OrganizationsResponse;
export type Member = Api.Member;
export type Invitation = Api.Invitation;
export type InvitationCreated = Api.InvitationCreated;

export type StoreStatus = Api.StoreStatusEnum;
export type Store = Api.Store;
export type CheckoutSettings = Api.CheckoutSettings;
export type EmailPreview = Api.EmailPreview;
export type SearchResults = Api.SearchResults;
export type BulkResult = Api.BulkResult;
export type SavedFilter = Api.SavedFilter;
export type Notification = Api.Notification;
export type NotificationPage = Api.NotificationPage;
export type NotificationSettings = Api.NotificationSettings;
export type OnboardingChecklist = Api.OnboardingChecklist;
export type OnboardingStepKey = Api.OnboardingStepKeyEnum;
export type ReportGroup = Api.ReportGroupEnum;
export type OrderSettings = Api.OrderSettings;
export type OrderAllocation = Api.OrderAllocation;
export type Review = Api.Review;
export type ReviewStatus = Api.ReviewStatusEnum;
export type PeriodReport = Api.PeriodReport;
export type PeriodRow = Api.PeriodRow;
export type ProductReport = Api.ProductReport;
export type ProductRow = Api.ProductRow;
export type PaymentReport = Api.PaymentReport;
export type PaymentRow = Api.PaymentRow;
export type ShippingMethod = Api.ShippingMethod;
export type DiscountCode = Api.DiscountCode;
export type DiscountKind = Api.DiscountKindEnum;
export type InvoiceSettings = Api.InvoiceSettings;
export type DomainState = Api.DomainState;
export type StoreDomain = Api.StoreDomain;
export type ProductAttribute = Api.Attribute;

export type ProductStatus = Api.ProductStatusEnum;
export type ProductType = Api.ProductTypeEnum;
export type CategorySummary = Api.CategorySummary;
export type Product = Api.Product;
export type Price = Api.Price;
export type Variant = Api.ProductVariant;
export type ProductImage = Api.ProductImage;
export type Category = Api.Category;

export type Warehouse = Api.Warehouse;
export type StockItem = Api.StockItem;
export type StockMovement = Api.StockMovement;
export type StockableVariant = Api.StockableVariant;

export type Customer = Api.Customer;
export type Address = Api.CustomerAddress;
export type AddressInput = Api.CustomerAddressRequest;

export type OrderStatus = Api.OrderStatusEnum;
export type PaymentStatus = Api.PaymentStatusEnum;
export type OrderItem = Api.OrderItem;
export type Order = Api.Order;
export type OrderStats = Api.OrderStats;
export type Refund = Api.Refund;

export type Carrier = Api.Carrier;
export type Shipment = Api.Shipment;
export type ShipmentStatus = Api.ShipmentStatusEnum;
export type ShipmentOptions = Api.ShipmentOptions;

export type DigitalAsset = Api.DigitalAsset;
export type DigitalDelivery = Api.DigitalDelivery;
export type DigitalDeliveryDetail = Api.DigitalDeliveryDetail;
export type DeliveryAction = Api.DigitalDeliveryActionEnum;
export type DownloadUnavailableReason = Api.DownloadUnavailableReasonEnum;

export type ImportReport = Api.ImportReport;
export type ApiKey = Api.ApiKey;
export type ApiKeyCreated = Api.ApiKeyCreated;
export type ApiKeyRole = Api.ApiKeyRoleEnum;
export type WebhookEndpoint = Api.WebhookEndpoint;
export type WebhookEndpointWithSecret = Api.WebhookEndpointWithSecret;
export type WebhookDelivery = Api.WebhookDelivery;
export type WebhookEvent = Api.WebhookEvent;
export type ActivityEntry = Api.ActivityEntry;
export type PrivacySettings = Api.PrivacySettings;
export type OrganizationSecurity = Api.OrganizationSecurity;
export type Transfer = Api.Transfer;

/** DRF page-number pagination (`count`, `next`, `previous`, `results`). */
export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
