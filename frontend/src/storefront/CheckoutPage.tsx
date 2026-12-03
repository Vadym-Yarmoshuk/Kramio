// Two-column layout and stepper adapted from the MUI Checkout template (MIT).
import * as React from 'react';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Checkbox from '@mui/material/Checkbox';
import CircularProgress from '@mui/material/CircularProgress';
import Divider from '@mui/material/Divider';
import FormControlLabel from '@mui/material/FormControlLabel';
import Grid from '@mui/material/Grid';
import Link from '@mui/material/Link';
import MenuItem from '@mui/material/MenuItem';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Stack from '@mui/material/Stack';
import Step from '@mui/material/Step';
import StepLabel from '@mui/material/StepLabel';
import Stepper from '@mui/material/Stepper';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import ChevronLeftRoundedIcon from '@mui/icons-material/ChevronLeftRounded';
import ChevronRightRoundedIcon from '@mui/icons-material/ChevronRightRounded';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, Link as RouterLink, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { storePath, useStoreId } from './storeAddress';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import { SidePanel } from '../theme/layout';
import { formatMoney } from '../utils/format';
import { ratesList } from '../utils/vat';
import {
  type CheckoutOptions,
  type GuestOrder,
  type PickupPoint,
  accountLoginUrl,
  resetCart,
  storefrontBase,
  addressLine,
  useBuyerAccount,
  useCart,
  useSavedAddresses,
} from './api';
import { useStoreTitle } from './useStoreTitle';
import DiscountCodeForm from './DiscountCodeForm';
import PickupPointPicker, { pointLabel } from './PickupPointPicker';

const emptyAddress = { company: '', line1: '', line2: '', postal_code: '', city: '', country_code: 'PL' };

function savedAddressPhone(saved: { id: string; phone: string; is_default: boolean }[], savedId: string | null): string | undefined {
  if (savedId === '') return undefined;
  return (saved.find((item) => item.id === savedId) ?? saved.find((item) => item.is_default))?.phone || undefined;
}

interface Contact {
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
}

export default function CheckoutPage() {
  const { t } = useTranslation();
  const storeId = useStoreId();
  useStoreTitle(storeId);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const cartQuery = useCart(storeId);
  const optionsQuery = useQuery({
    queryKey: ['storefront', storeId, 'checkout', 'options'],
    queryFn: () => api<CheckoutOptions>(`${storefrontBase(storeId)}/checkout/options/`),
  });
  const [step, setStep] = React.useState(0);
  const buyer = useBuyerAccount(storeId).data;
  // Fields the buyer has not touched show the signed-in account's details.
  const [edited, setContact] = React.useState<Partial<Contact>>({});
  const account = buyer?.account;
  // Saved addresses (signed in): the default one, or the one chosen, fills the untouched fields.
  const saved = useSavedAddresses(storeId, !!account).data ?? [];
  const [savedId, setSavedId] = React.useState<string | null>(null);
  const savedAddress = savedId === '' ? undefined : (saved.find((item) => item.id === savedId) ?? saved.find((item) => item.is_default));
  const [editedAddress, setAddress] = React.useState<Partial<typeof emptyAddress>>({});
  const address = {
    ...emptyAddress,
    ...(savedAddress && {
      company: savedAddress.company,
      line1: savedAddress.line1,
      line2: savedAddress.line2,
      postal_code: savedAddress.postal_code,
      city: savedAddress.city,
      country_code: savedAddress.country_code,
    }),
    ...editedAddress,
  };
  const [saveAddress, setSaveAddress] = React.useState(true);
  const contact: Contact = {
    email: edited.email ?? account?.email ?? '',
    first_name: edited.first_name ?? account?.first_name ?? '',
    last_name: edited.last_name ?? account?.last_name ?? '',
    phone: edited.phone ?? savedAddressPhone(saved, savedId) ?? '',
  };
  const [shippingMethod, setShippingMethod] = React.useState('');
  const [pickupPoint, setPickupPoint] = React.useState<PickupPoint | null>(null);
  const [paymentMethod, setPaymentMethod] = React.useState('');
  const [invoice, setInvoice] = React.useState({ requested: false, taxId: '' });
  const [acceptTerms, setAcceptTerms] = React.useState(false);
  const [acceptDigital, setAcceptDigital] = React.useState(false);
  const [error, setError] = React.useState('');
  const [busy, setBusy] = React.useState(false);
  // Options with a discount code applied (checked by the server), or null without a code.
  const [discounted, setDiscounted] = React.useState<CheckoutOptions | null>(null);
  // One key per checkout attempt: a double click or a lost response cannot create two orders.
  const idempotencyKey = React.useRef(crypto.randomUUID());

  const options = discounted ?? optionsQuery.data;
  const cart = cartQuery.data;
  React.useEffect(() => {
    if (!options) return;
    setShippingMethod((current) => current || options.shipping_methods[0]?.code || '');
    setPaymentMethod((current) => current || options.payment_methods[0]?.code || '');
  }, [options]);

  if (cartQuery.data && cartQuery.data.items.length === 0 && !busy) return <Navigate to={storePath(storeId)} replace />;
  if (!options || !cart) {
    return (
      <Box sx={{ display: 'grid', placeItems: 'center', py: 10 }}>
        {optionsQuery.error || cartQuery.error ? <QueryError error={optionsQuery.error ?? cartQuery.error} /> : <CircularProgress />}
      </Box>
    );
  }

  const shipping = options.requires_shipping ? options.shipping_methods.find((method) => method.code === shippingMethod) : undefined;
  const discount = options.discount;
  const total = Number(options.items_total) - Number(options.discount_total) + Number(shipping?.cost ?? 0);
  const currency = options.currency;
  const needsAddress = options.requires_shipping || invoice.requested;
  const steps = [t('checkout.steps.details'), t('checkout.steps.delivery'), t('checkout.steps.review')];
  // Delivery method names are written by the merchant, so they are shown as they are.
  const shippingName = (_code: string, name: string) => name;
  const paymentName = (code: string, name: string) => t(`payment.${code}`, { defaultValue: name });

  const stepValid = [
    !!contact.email && !!contact.first_name && !!contact.last_name && (!options.requires_shipping || !!contact.phone) &&
      (!needsAddress || (!!address.line1 && !!address.city && !!address.postal_code)),
    (!options.requires_shipping || (!!shippingMethod && (!shipping?.pickup_point || !!pickupPoint))) && !!paymentMethod,
    acceptTerms && (!options.has_digital_items || acceptDigital),
  ];

  const placeOrder = async () => {
    setBusy(true);
    setError('');
    try {
      const fullAddress = { ...address, first_name: contact.first_name, last_name: contact.last_name, phone: contact.phone };
      const result = await api<{ order: GuestOrder; access_token: string }>(`${storefrontBase(storeId)}/checkout/`, {
        method: 'POST',
        headers: { 'Idempotency-Key': idempotencyKey.current },
        body: {
          ...contact,
          shipping_method: options.requires_shipping ? shippingMethod : '',
          payment_method: paymentMethod,
          shipping_address: options.requires_shipping ? fullAddress : null,
          billing_address: !options.requires_shipping && invoice.requested ? fullAddress : null,
          invoice_requested: invoice.requested,
          buyer_tax_id: invoice.requested ? invoice.taxId : '',
          accept_terms: acceptTerms,
          accept_digital_delivery: options.has_digital_items && acceptDigital,
          discount_code: discount?.code ?? '',
          pickup_point_id: shipping?.pickup_point ? (pickupPoint?.id ?? '') : '',
          save_address: !!account && needsAddress && saveAddress,
        },
      });
      resetCart(queryClient, storeId);
      // Hosted payment page (e.g. a card gateway): the provider sends the buyer back to the order page.
      const payment = result.order.payment;
      if (payment?.type === 'online' && payment.redirect_url) {
        window.location.assign(payment.redirect_url);
        return;
      }
      // The access token stays in the URL fragment, which browsers never send to the server.
      void navigate(`${storePath(storeId, `order/${result.order.id}`)}#token=${encodeURIComponent(result.access_token)}`);
    } catch (submitError) {
      setError((submitError as Error).message);
      setBusy(false);
    }
  };

  const field = (value: string, onChange: (value: string) => void, label: string, extra: object = {}) => (
    <TextField fullWidth size="small" label={label} value={value} onChange={(event) => onChange(event.target.value)} {...extra} />
  );

  const summary = (
    <>
      <Typography variant="subtitle2" color="textSecondary">
        {t('checkout.total')}
      </Typography>
      <Typography variant="h4" gutterBottom>
        {formatMoney(total, currency)}
      </Typography>
      <List disablePadding>
        {cart.items.map((item) => (
          <ListItem key={item.id} sx={{ py: 1, px: 0 }}>
            <ListItemText sx={{ mr: 2 }} primary={item.product_name} secondary={`${item.sku} × ${item.quantity}`} />
            <Typography sx={{ fontWeight: 'medium' }}>{formatMoney(item.line_total, item.currency)}</Typography>
          </ListItem>
        ))}
        {discount && Number(options.discount_total) > 0 && (
          <ListItem sx={{ py: 1, px: 0 }}>
            <ListItemText primary={t('checkout.discount.line')} secondary={discount.code} />
            <Typography sx={{ fontWeight: 'medium' }}>−{formatMoney(options.discount_total, currency)}</Typography>
          </ListItem>
        )}
        {shipping && (
          <ListItem sx={{ py: 1, px: 0 }}>
            <ListItemText primary={t('checkout.delivery')} secondary={shippingName(shipping.code, shipping.name)} />
            <Typography sx={{ fontWeight: 'medium' }}>{Number(shipping.cost) === 0 ? t('checkout.free') : formatMoney(shipping.cost, currency)}</Typography>
          </ListItem>
        )}
      </List>
      <Box sx={{ mt: 1, mb: 1.5 }}>
        <DiscountCodeForm storeId={storeId} applied={discount} onApplied={setDiscounted} />
      </Box>
      <Typography variant="caption">
        {t('checkout.vatNote', { rates: ratesList(options.vat_rates.length ? options.vat_rates : [options.vat_rate_percent]) })}
      </Typography>
    </>
  );

  return (
    <Grid container sx={{ minHeight: { md: 'calc(100dvh - 112px)' } }}>
      <SidePanel size={{ xs: 12, md: 5, lg: 4 }}>
        <Box sx={{ width: '100%', maxWidth: 500 }}>{summary}</Box>
      </SidePanel>
      <Grid size={{ xs: 12, md: 7, lg: 8 }} sx={{ display: 'flex', flexDirection: 'column', alignItems: 'start', pt: { xs: 2, md: 6 }, px: { xs: 2, sm: 6 }, pb: 8, gap: 4 }}>
        <Stepper activeStep={step} alternativeLabel sx={{ width: '100%', maxWidth: 600 }}>
          {steps.map((label) => (
            <Step key={label}>
              <StepLabel>{label}</StepLabel>
            </Step>
          ))}
        </Stepper>
        <Card sx={{ display: { xs: 'flex', md: 'none' }, width: '100%' }}>
          <CardContent sx={{ width: '100%' }}>{summary}</CardContent>
        </Card>
        <Stack spacing={2.5} sx={{ width: '100%', maxWidth: 600 }}>
          {!options.checkout_available && <Alert severity="warning">{t('checkout.unavailable', { currency: options.currency })}</Alert>}
          {error && <Alert severity="error">{error}</Alert>}

          {step === 0 && (
            <>
              <Typography variant="h6">{t('checkout.contact')}</Typography>
              {buyer?.enabled && !account && (
                <Typography variant="body2">
                  {t('account.haveAccount')}{' '}
                  <Link href={accountLoginUrl(storeId, storePath(storeId, 'checkout'))}>{t('account.signIn')}</Link>
                </Typography>
              )}
              {account && (
                <Typography variant="body2">
                  {t('account.signedInAs', { email: account.email })}{' '}
                  <Link component={RouterLink} to={storePath(storeId, 'account')}>
                    {t('account.title')}
                  </Link>
                </Typography>
              )}
              {field(contact.email, (email) => setContact({ ...contact, email }), t('common.email'), { type: 'email', required: true, autoComplete: 'email' })}
              <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                {field(contact.first_name, (first_name) => setContact({ ...contact, first_name }), t('common.firstName'), { required: true, autoComplete: 'given-name' })}
                {field(contact.last_name, (last_name) => setContact({ ...contact, last_name }), t('common.lastName'), { required: true, autoComplete: 'family-name' })}
              </Stack>
              {field(contact.phone, (phone) => setContact({ ...contact, phone }), t('common.phone'), { required: options.requires_shipping, autoComplete: 'tel' })}
              <FormControlLabel
                control={<Checkbox checked={invoice.requested} onChange={(event) => setInvoice({ ...invoice, requested: event.target.checked })} />}
                label={t('checkout.invoice')}
              />
              {invoice.requested && field(invoice.taxId, (taxId) => setInvoice({ ...invoice, taxId }), t('checkout.taxId'), { placeholder: '123-456-32-18', helperText: t('checkout.taxIdHint') })}
              {needsAddress && (
                <>
                  <Typography variant="h6">{options.requires_shipping ? t('checkout.deliveryAddress') : t('checkout.billingAddress')}</Typography>
                  {saved.length > 0 && (
                    <TextField
                      select
                      fullWidth
                      size="small"
                      label={t('account.savedAddress')}
                      value={savedAddress?.id ?? ''}
                      onChange={(event) => {
                        setSavedId(event.target.value);
                        setAddress({});
                      }}
                    >
                      {saved.map((item) => (
                        <MenuItem key={item.id} value={item.id}>
                          {addressLine(item)}
                        </MenuItem>
                      ))}
                      <MenuItem value="">{t('account.newAddress')}</MenuItem>
                    </TextField>
                  )}
                  {field(address.company, (company) => setAddress({ ...address, company }), t('address.company'), { autoComplete: 'organization' })}
                  {field(address.line1, (line1) => setAddress({ ...address, line1 }), t('address.line1'), { required: true, autoComplete: 'address-line1' })}
                  {field(address.line2, (line2) => setAddress({ ...address, line2 }), t('address.line2'), { autoComplete: 'address-line2' })}
                  <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                    {field(address.postal_code, (postal_code) => setAddress({ ...address, postal_code }), t('address.postalCode'), { required: true, placeholder: '00-000', autoComplete: 'postal-code' })}
                    {field(address.city, (city) => setAddress({ ...address, city }), t('address.city'), { required: true, autoComplete: 'address-level2' })}
                  </Stack>
                  <Typography variant="caption">
                    {t('checkout.countries', { countries: options.shipping_countries.join(', ') })}
                  </Typography>
                  {account && (
                    <FormControlLabel
                      control={<Checkbox checked={saveAddress} onChange={(event) => setSaveAddress(event.target.checked)} />}
                      label={t('account.saveAddress')}
                    />
                  )}
                </>
              )}
            </>
          )}

          {step === 1 && (
            <>
              {options.requires_shipping && (
                <>
                  <Typography variant="h6">{t('checkout.delivery')}</Typography>
                  <RadioGroup
                    value={shippingMethod}
                    onChange={(event) => {
                      setShippingMethod(event.target.value);
                      setPickupPoint(null);
                    }}
                  >
                    {options.shipping_methods.map((method) => (
                      <FormControlLabel
                        key={method.code}
                        value={method.code}
                        control={<Radio />}
                        label={`${shippingName(method.code, method.name)} · ${Number(method.cost) === 0 ? t('checkout.free') : formatMoney(method.cost, currency)}${
                          method.free_from ? ` (${t('checkout.freeFrom', { amount: formatMoney(method.free_from, currency) })})` : ''
                        }`}
                      />
                    ))}
                  </RadioGroup>
                  {shipping?.pickup_point && (
                    <>
                      <Typography variant="subtitle2">{t('pickupPoints.title')}</Typography>
                      <PickupPointPicker storeId={storeId} method={shipping.code} value={pickupPoint} onChange={setPickupPoint} />
                    </>
                  )}
                </>
              )}
              <Typography variant="h6">{t('checkout.payment')}</Typography>
              <RadioGroup value={paymentMethod} onChange={(event) => setPaymentMethod(event.target.value)}>
                {options.payment_methods.map((method) => (
                  <FormControlLabel key={method.code} value={method.code} control={<Radio />} label={paymentName(method.code, method.name)} />
                ))}
              </RadioGroup>
            </>
          )}

          {step === 2 && (
            <>
              <Typography variant="h6">{t('checkout.steps.review')}</Typography>
              <Stack spacing={1}>
                <Typography>
                  {contact.first_name} {contact.last_name} · {contact.email}
                </Typography>
                {needsAddress && (
                  <Typography variant="hint">
                    {[address.company, address.line1, address.line2, `${address.postal_code} ${address.city}`].filter(Boolean).join(', ')}
                  </Typography>
                )}
                {shipping && <Typography variant="hint">{shippingName(shipping.code, shipping.name)}</Typography>}
                {shipping?.pickup_point && pickupPoint && (
                  <Typography variant="hint">{t('pickupPoints.chosen', { point: pointLabel(pickupPoint) })}</Typography>
                )}
                <Typography variant="hint">
                  {paymentName(paymentMethod, options.payment_methods.find((method) => method.code === paymentMethod)?.name ?? '')}
                </Typography>
              </Stack>
              <Divider />
              <FormControlLabel
                control={<Checkbox checked={acceptTerms} onChange={(event) => setAcceptTerms(event.target.checked)} />}
                label={
                  <Typography variant="body2">
                    {t('checkout.acceptTerms', { days: options.withdrawal_days })}
                    {options.terms_url && (
                      <>
                        {' '}
                        <a href={options.terms_url} target="_blank" rel="noreferrer">
                          {t('checkout.readTerms')}
                        </a>
                      </>
                    )}
                  </Typography>
                }
              />
              {options.has_digital_items && (
                <FormControlLabel
                  control={<Checkbox checked={acceptDigital} onChange={(event) => setAcceptDigital(event.target.checked)} />}
                  label={<Typography variant="body2">{t('checkout.acceptDigitalDelivery')}</Typography>}
                />
              )}
            </>
          )}

          <Box sx={{ display: 'flex', justifyContent: step === 0 ? 'flex-end' : 'space-between', gap: 1 }}>
            {step > 0 && (
              <Button startIcon={<ChevronLeftRoundedIcon />} onClick={() => setStep(step - 1)} disabled={busy}>
                {t('common.back')}
              </Button>
            )}
            {step < 2 ? (
              <Button variant="contained" endIcon={<ChevronRightRoundedIcon />} disabled={!stepValid[step]} onClick={() => setStep(step + 1)}>
                {t('common.next')}
              </Button>
            ) : (
              <Button variant="contained" disabled={!stepValid[2] || busy || !options.checkout_available} onClick={() => void placeOrder()}>
                {busy ? t('checkout.placing') : t('checkout.placeOrder', { total: formatMoney(total, currency) })}
              </Button>
            )}
          </Box>
        </Stack>
      </Grid>
    </Grid>
  );
}
