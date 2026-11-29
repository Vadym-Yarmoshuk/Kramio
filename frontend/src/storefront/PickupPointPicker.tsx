import * as React from 'react';
import Button from '@mui/material/Button';
import CircularProgress from '@mui/material/CircularProgress';
import FormControlLabel from '@mui/material/FormControlLabel';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import QueryError from '../components/QueryError';
import { type PickupPoint, storefrontBase } from './api';

/** One line for a pickup point: "WAW01T, ul. Marszałkowska 10, 00-001 Warszawa". */
export const pointLabel = (point: Pick<PickupPoint, 'name' | 'address'>) => [point.name, ...point.address].join(', ');

/**
 * Search for a pickup point (parcel locker) of a delivery method by city, postal code or
 * point name. The search runs on submit, not on every key: each search may call the carrier.
 */
export default function PickupPointPicker({
  storeId,
  method,
  value,
  onChange,
}: {
  storeId: string;
  method: string;
  value: PickupPoint | null;
  onChange: (point: PickupPoint | null) => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = React.useState('');
  const [query, setQuery] = React.useState('');
  const pointsQuery = useQuery({
    queryKey: ['storefront', storeId, 'pickup-points', method, query],
    queryFn: () =>
      api<PickupPoint[]>(`${storefrontBase(storeId)}/pickup-points/?${new URLSearchParams({ method, q: query }).toString()}`),
    enabled: query.length >= 2,
    staleTime: 5 * 60_000,
  });
  const points = pointsQuery.data ?? [];
  // The chosen point stays in the list when a new search does not find it.
  const shown = value && !points.some((point) => point.id === value.id) ? [value, ...points] : points;

  return (
    <Stack spacing={1.5}>
      <Stack
        component="form"
        direction="row"
        spacing={1}
        onSubmit={(event: React.FormEvent) => {
          event.preventDefault();
          setQuery(text.trim());
        }}
      >
        <TextField
          fullWidth
          size="small"
          label={t('pickupPoints.search')}
          placeholder={t('pickupPoints.placeholder')}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit" variant="outlined" disabled={text.trim().length < 2}>
          {t('pickupPoints.find')}
        </Button>
      </Stack>
      <QueryError error={pointsQuery.error} />
      {pointsQuery.isFetching && <CircularProgress size={24} />}
      {query.length >= 2 && pointsQuery.isSuccess && points.length === 0 && (
        <Typography variant="hint">{t('pickupPoints.none')}</Typography>
      )}
      {shown.length > 0 && (
        <RadioGroup
          aria-label={t('pickupPoints.title')}
          value={value?.id ?? ''}
          onChange={(event) => onChange(shown.find((point) => point.id === event.target.value) ?? null)}
        >
          {shown.map((point) => (
            <FormControlLabel
              key={point.id}
              value={point.id}
              control={<Radio />}
              label={
                <Stack>
                  <Typography variant="body2">{pointLabel(point)}</Typography>
                  {point.description && <Typography variant="caption">{point.description}</Typography>}
                </Stack>
              }
            />
          ))}
        </RadioGroup>
      )}
    </Stack>
  );
}
