# Product attributes and filters

Attributes such as size, colour or brand help shoppers find products and pick a variant.

## Define the attributes

Panel → Stores → a store → **Attributes** → New attribute:

- **Name**: shown to shoppers, in the store's language (like product names).
- **Code**: the key under which products and variants keep the value (`size`). It cannot
  change after saving.
- **Set on**: the **variant** (size, colour: each variant has its own value) or the
  **product** (brand, roast: one value for the product).
- **Filter**: shoppers can filter by it.
- **Values**: the allowed values, in the order shoppers see them. Renaming a value renames
  it on every product and variant (also swaps such as S and M). A value that a product or
  variant uses cannot be removed, and an attribute in use cannot be deleted.

## Set the values

- Product: the attribute selects in **Details** (product-level attributes).
- Variant: the selects in the variant dialog. Other `key=value` lines stay free text: they
  are shown, but not filtered.

The API checks every value against the definition and takes its spelling (`m` becomes
`M`). A product attribute cannot be set on a variant, and the other way round.

## In the storefront

- **Filters** under the search: each filterable attribute with its values and the number of
  products that have them (within the current search and category). Several values of one
  attribute show products with any of them; values of different attributes must all match.
  The filters are in the address (`?attr.size=M&attr.size=L`), so a filtered list can be
  shared.
- **Product page**: one button group per variant attribute. Choosing a value picks the
  variant that has it and keeps as many of the other choices as possible, available
  variants first. Values that no available variant has are disabled. The first variant is
  chosen in the order of the values (S before M). Product-level attributes are listed
  under the price.
