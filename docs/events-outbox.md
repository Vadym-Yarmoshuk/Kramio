# Zdarzenia domenowe i outbox

**Status:** wdrożone lokalnie (18 listopada 2026 r.). Kod: `backend/apps/events/`.

## Przepływ

1. Widok zmienia dane i w **tej samej transakcji** wywołuje `record_event(...)`. Funkcja zapisuje wiersz `OutboxEvent`. Wywołanie poza `transaction.atomic()` zwraca błąd `RuntimeError`.
2. Po commicie `transaction.on_commit` prosi workera o natychmiastowe przekazanie zdarzeń (`events.dispatch_outbox`). Błąd brokera w tym miejscu nie przerywa żądania HTTP, bo dane są już zapisane.
3. Celery Beat co 15 sekund uruchamia `events.dispatch_outbox`. To rezerwa na wypadek, gdy natychmiastowe żądanie zginie, na przykład przy awarii RabbitMQ.
4. Dyspozytor blokuje zaległe zdarzenia (`SELECT ... FOR UPDATE SKIP LOCKED`). Dla każdego odbiorcy wysyła zadanie `events.handle_event` do kolejki tego odbiorcy. Po sukcesie ustawia `published_at`. Po błędzie zwiększa `attempts` i odkłada próbę: 10 s, 20 s, 40 s ... maksymalnie 15 min.
5. `events.handle_event` uruchamia odbiorcę i zapisuje wynik w `EventDelivery`. Para (zdarzenie, odbiorca) jest unikalna, więc powtórne dostarczenie nie uruchamia odbiorcy drugi raz.
6. Błąd odbiorcy: Celery ponawia zadanie do 6 razy z rosnącym odstępem. Po ostatniej próbie `EventDelivery.status = failed`. To jest kolejka „martwych listów” (dead letter), widoczna w panelu Django admin (`Domain events`).

RabbitMQ przenosi tylko odwołanie (`event_id`, nazwa odbiorcy). Źródłem prawdy jest PostgreSQL. Publikacja ma potwierdzenia brokera (`confirm_publish`). Kolejki Celery są trwałe (durable), a wiadomości są zapisywane na dysku (persistent).

## Gwarancje i ograniczenia

- Dostarczenie jest typu at-least-once. Odbiorca jest idempotentny dzięki `EventDelivery`. Wyjątek: gdy e-mail zostanie wysłany, ale worker przerwie pracę przed zapisem wyniku, ten sam e-mail może przyjść drugi raz.
- `sensitive_payload` przechowuje krótkotrwałe sekrety, na przykład surowy token zaproszenia. Pole nie jest częścią koperty zdarzenia ani widoku w panelu admin. System czyści je, gdy wszyscy odbiorcy skończą pracę (sukces lub ostateczny błąd), a najpóźniej po 8 dniach.
- `events.purge_outbox` (co godzinę) usuwa opublikowane zdarzenia starsze niż 30 dni. Zdarzenia z dostarczeniem `pending` lub `failed` zostają do sprawdzenia.
- Zdarzenia bez danych osobowych: `order.created` zawiera `customer_id`, ale nie e-mail ani nazwisko.
- Jeden proces `celery-beat`. Kilka procesów beat nie zepsuje danych, ale podwoi wywołania.
- Spec. 7.1 opisuje topic exchange `commerce.events` dla zewnętrznych konsumentów. Na razie odbiorcy są w monolicie i nie potrzebują go. Exchange można dodać jako kolejnego odbiorcę outboxu.

## Zdarzenia

| Typ | Źródło | Odbiorcy |
|---|---|---|
| `organization.invitation.created` | utworzenie zaproszenia | `notifications.send_invitation_email` (kolejka `commerce.notifications`) |
| `order.created` | utworzenie zamówienia | brak (na przyszłe płatności, analitykę, powiadomienia) |
| `order.status_changed` | zmiana statusu zamówienia | brak |

## Dodanie odbiorcy

W pliku `handlers.py` modułu:

```python
from backend.apps.events.registry import NOTIFICATIONS_QUEUE, subscribe


@subscribe("order.status_changed", name="notifications.order_shipped", queue=NOTIFICATIONS_QUEUE)
def send_shipping_email(event):
    # Odbiorca musi być idempotentny: to samo zdarzenie może przyjść ponownie.
    if event.payload["to_status"] != "shipped":
        return
```

Moduł `events` automatycznie importuje pliki `handlers.py`. Nowa kolejka musi być na liście `-Q` workera w `compose.yaml`.

## E-mail lokalnie

Compose uruchamia Mailpit. Mailpit przechwytuje wszystkie wiadomości i nic nie wysyła na zewnątrz. Skrzynka: <http://localhost:8025/>. Przed produkcją trzeba wybrać dostawcę SMTP i ustawić `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS=1` i `DEFAULT_FROM_EMAIL` oraz skonfigurować SPF/DKIM dla domeny nadawcy.
