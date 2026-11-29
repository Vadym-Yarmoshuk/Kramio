# Shipping and parcel lockers

Kramio Core keeps the shipments of an order, their tracking numbers and statuses.
Carriers (parcel services) plug in as adapters (see
[Extending Kramio](../extensions.md#shipping-carriers)). The Core has no real carrier:
InPost is planned as a Pro module. Until then, use delivery methods without a carrier and
type the tracking number by hand.

## Delivery methods and carriers

Panel → Stores → a store → **Delivery methods**. A method can name a carrier and one of
its services, for example "Parcel locker". With a carrier:

- the panel creates the shipment at the carrier and offers the label (PDF);
- for a service with pickup points, the buyer chooses a point at checkout (search by city,
  postal code or point name) and must give a phone number;
- the tracking is read from the carrier (webhooks, and every 15 minutes).

Without a carrier ("None"), the merchant records a tracking number and link by hand and
marks the parcel delivered.

Methods of a carrier that is not installed or not set up for the store are hidden at
checkout.

## Shipping an order

Orders → an order → **Shipments**:

1. Start processing the order (only orders in processing or shipped get shipments).
2. Choose the parcel size (carriers) or type the tracking number and link (no carrier),
   then **Create shipment** or **Record shipment**.
3. Print the label. **Refresh tracking** reads the status at once.

The order follows its shipments: the first parcel on its way marks the order as shipped
(and takes the stock out), and when every parcel is delivered the order is completed.
These changes are recorded as made by the person who created the shipment. If the
carrier refuses a shipment, it stays in the list as "Not created" with the reason; create
a new one after you fix the cause.

The buyer gets the "shipped" email with the tracking numbers and, for pickup points, an
email when the parcel is ready for pickup. The order status page shows the pickup point
and each parcel with its status and tracking number.

## Test carrier

In development (`SHIPPING_FAKE_CARRIER=1`, on by default with the payment simulator) the
**Test carrier (simulator)** has a parcel locker service with a few points (Warsaw,
Kraków, Gdańsk, Poznań) and a courier. Its labels say "TEST LABEL". Each **Refresh
tracking** moves the parcel one step: in transit, ready for pickup, delivered. Never enable
it in production.
