# Stan wdrożenia planu

**Stan na: 20 listopada 2026 r.**
Dokument służy jako punkt wznowienia prac. Opisuje bieżący lokalny prototyp i nie oznacza gotowości produkcyjnej.

## Cel projektu

Projekt to **szablon (starter kit) całego serwera SaaS dla e-commerce**: backend, panel administracyjny, storefront i infrastruktura. Szablon ma dwa cele:

1. **Portfolio.** Pokazać rekruterom umiejętności: architekturę, bezpieczeństwo, niezawodność i jakość kodu. Najważniejsze są działające demo online i czytelne repozytorium.
2. **Sprzedaż i ponowne użycie.** Kupujący to developer, który rozwija szablon do własnego produktu. Najważniejsze są punkty rozszerzeń, konfiguracja zamiast wartości wpisanych w kod, dokumentacja i testy.

Projekt nie obsługuje prawdziwego sklepu. Dlatego wartości podatkowe, wysyłkowe i prawne są **wartościami domyślnymi szablonu** z zastrzeżeniem w dokumentacji. Nie wymagają decyzji księgowego przed wydaniem v1.0.

## Model dystrybucji: open core (decyzja 20.11.2026)

Projekt ma dwie części:

| Część | Repozytorium | Licencja | Zawartość |
|---|---|---|---|
| **Rdzeń (Core)** | publiczne | MIT | Logowanie OIDC, organizacje i role, warstwa `tenancy`, sklepy, katalog, magazyn, klienci, koszyk, checkout, zamówienia, outbox, interfejs `PaymentProvider` z adapterami `fake` i „przelew”, dostawa cyfrowa, panel, storefront, `seed_demo`, środowisko deweloperskie, CI, testy, dokumentacja podstawowa. |
| **Pro** | prywatne | licencja komercyjna | Adaptery prawdziwych operatorów płatności, subskrypcje SaaS z rozliczeniami (M13), panel operatora platformy, pakiet produkcyjny (`compose.prod.yaml`, kontener `db-backup`, monitoring), przewodniki wdrożenia. |

Zasady podziału:

- Rdzeń musi działać sam, bez Pro. Wszystkie testy rdzenia przechodzą bez Pro.
- Rdzeń nie importuje kodu Pro. Pro podłącza się tylko przez udokumentowane punkty rozszerzeń (krok 2).
- Rdzeń pokazuje rekruterom najtrudniejszą część inżynierską. Pro zawiera to, co skraca kupującemu drogę do produkcji.
- Publiczne demo online działa na rdzeniu z Pro, aby pokazać pełny produkt.
- Podział jest wstępny. Można go zmienić do czasu kroku 8.

Porównanie Community i Pro jest w README. Oferta i sprzedaż Pro są opisane w prywatnym
repozytorium Pro.

## Podsumowanie

### Zakończone

- Lokalny szkielet aplikacji: Django + DRF, React + TypeScript + Vite + MUI oraz usługi deweloperskie z tabeli etapów.
- Logowanie OIDC przez Keycloak (BFF, PKCE, mapowanie `(issuer, subject)`), organizacje, członkostwa, role, zaproszenia.
- Katalog (produkty fizyczne i cyfrowe, warianty, ceny, kategorie, prywatne zdjęcia w RustFS), magazyn z audytowanymi korektami, klienci z adresami, zamówienia z panelu.
- Transakcyjny outbox z Celery i RabbitMQ: idempotentni odbiorcy, ponawianie, dead letter. E-maile (zaproszenia, potwierdzenie zamówienia, płatność) idą przez outbox do Mailpit. Opis: [events-outbox.md](events-outbox.md).
- Koszyk gościa i idempotentny checkout gościa (`Idempotency-Key`). Opis: [cart-checkout-design.md](cart-checkout-design.md).
- Ustawienia checkoutu per sklep (VAT, kraje dostawy, metody dostawy z cenami, dane do przelewu, regulamin) i branding sklepu (logo, kolor, hasło). Wartości startowe są w `backend/apps/checkout/config.py`.
- Płatność przelewem (pracownik oznacza zamówienie jako opłacone) i symulator płatności online tylko w trybie deweloperskim.
- Frontend na darmowych szablonach MUI (MIT): React Router z leniwym ładowaniem stron, TanStack Query, i18next (EN/PL), tryb jasny i ciemny. Opis: [frontend.md](frontend.md).
- Testy (20.11.2026): backend 96 (pytest na PostgreSQL 18.7), frontend 43 (Vitest), e2e 5 (Playwright na pełnym stosie). CI w GitHub Actions.

### Pozostało do wydania v1.0

Zobacz sekcję [Plan wydania v1.0](#plan-wydania-v10). Funkcje poza v1.0 są w sekcji [Roadmap v2](#roadmap-v2).

## Zmiany planu z 20 listopada 2026 r.

Poprzedni plan zakładał prawdziwy sklep z prawdziwym biznesem. Nowy plan zakłada szablon i portfolio. Zmiany:

1. **Wartości tymczasowe checkoutu przestają być krokiem 1.** Stają się udokumentowanymi wartościami domyślnymi szablonu z zastrzeżeniem prawnym. KSeF i decyzje księgowe przechodzą do Roadmap v2.
2. **Interfejs dostawcy płatności zamiast jednego operatora.** Interfejs `PaymentProvider` i adapter wzorcowy. Obecny symulator staje się adapterem `fake`. Inne adaptery (np. Przelewy24, PayU) kupujący dodaje według przewodnika.
3. **Nowy etap M13: subskrypcje SaaS i panel operatora.** Sekcja 3.16 specyfikacji opisuje ten moduł, ale poprzednia tabela etapów go nie zawierała. Ten moduł odróżnia szablon SaaS od aplikacji sklepu.
4. **Wspólna warstwa izolacji tenantów przed nowymi modułami.** Obecnie każdy widok sam sprawdza organizację. Funkcja `active_membership` jest w `backend/apps/stores/api.py`, a importują ją moduły `catalog`, `checkout` i `orders`. To wiąże moduły przez warstwę HTTP i zwiększa ryzyko wycieku danych przy każdym nowym endpoincie.
5. **Demo online jako cel v1.0.** Etap M12 obejmuje teraz także publiczne demo z danymi demonstracyjnymi.
6. **Nowy etap M14: jakość i pakiet dla kupującego.** CI, pytest, OpenAPI, typowany klient API, testy frontendu, dokumentacja, licencja.
7. **Backup bazy w osobnym kontenerze zamiast zadania Celery Beat.** Parametry bez zmian: codziennie o 0:00, 7 ostatnich kopii. Powód: zadanie Celery wymaga `pg_dump` w obrazie aplikacji i dostępu workera do wolumenu kopii. Backup to zadanie operacyjne, nie zadanie aplikacji.
8. **Zamknięty zakres v1.0.** Funkcje, które nie są potrzebne do demo ani do sprzedaży, przechodzą do Roadmap v2.
9. **Dokumentacja zgodna z kodem.** Specyfikacja ma teraz oznaczenia statusu (zrobione / v1.0 / v2 / odrzucone). Nazwy w [architecture.md](architecture.md) ujednolicono z kodem (`organizations`, `organization_id`).

## Plan wydania v1.0

Kroki są w kolejności wykonania. Każdy krok kończy się działającym stanem i przechodzącymi testami.

### Krok 1 — fundament jakości (M14) — ukończony 20.11.2026

Wynik:

- **pytest 9 + pytest-django:** `just test` uruchamia wszystkie testy backendu bez wymieniania modułów. Dodano `backend/__init__.py`. 96 testów przechodzi na PostgreSQL 18.7, także bez RabbitMQ (warunki CI).
- **mypy 2.4 + django-stubs + djangorestframework-stubs:** tryb łagodny (funkcje bez adnotacji nie są sprawdzane). 0 błędów w 108 plikach. Poprawki w kodzie: generyczny `UserManager`, adnotacje `ClassVar`, `Meta` formularza zmiany użytkownika, adnotacje pól. Dwa `type: ignore` z komentarzem w modelu `User` (stuby nie obsługują usunięcia pola `username` i własnego menedżera).
- **Obraz backendu:** etap `dev` (z zależnościami deweloperskimi, używany w Compose) i `prod` (domyślny, bez nich).
- **Oxlint zamiast ESLint (decyzja 20.11.2026):** `typescript-eslint` nie obsługuje TypeScript 7 (wymaga TypeScript < 6.1, także w wersji canary). Oxlint ma reguły zgodne z ESLint (react, react-hooks, typescript, jsx-a11y, import, vitest) i tryb z typami (`--type-aware`, tsgolint na TypeScript 7). Konfiguracja: `frontend/.oxlintrc.json`, każde wyłączenie reguły ma komentarz. Powrót do ESLint jest możliwy, gdy `typescript-eslint` obsłuży TypeScript 7.
- **Poprawki z lintera:** jawne `void` dla `navigate()` i asynchronicznych handlerów (12 miejsc), importy samych typów zamiast cykli importów, stabilna pusta lista w `SessionProvider` (kontekst sesji odświeżał się przy każdym renderze), zbędne wartości domyślne, skrypt i18n.
- **Vitest 5 + Testing Library:** 43 testy (klient API i CSRF, macierz uprawnień ról, walidacja koloru marki, formatowanie, ochrona przed otwartym przekierowaniem na stronie logowania).
- **Playwright:** 5 testów e2e na pełnym stosie (health, przekierowanie do logowania, formularz Keycloak, nieznany sklep, logowanie nowego użytkownika i utworzenie organizacji). Użytkownik testowy powstaje i jest usuwany przez API administracyjne Keycloak.
- **CI:** `.github/workflows/ci.yml` (backend i frontend przy każdym pushu i PR), `.github/workflows/e2e.yml` (pełny stos przy PR do `main`, na `main` i na żądanie). **Dependabot:** cotygodniowe, grupowane aktualizacje (uv, npm, Docker, Compose, GitHub Actions).
- **`justfile`:** `up`, `down`, `logs`, `check`, `lint`, `format`, `typecheck`, `test`, `coverage`, `migrations-check`, `makemigrations`, `shell`, `e2e`. Zadanie `seed` dojdzie w kroku 7 razem z `seed_demo`.

Dług techniczny (do spłaty przed wydaniem v1.0):

- 14 ostrzeżeń React Compiler (`set-state-in-effect` ×11, `refs`, `purity`, `preserve-manual-memoization`). Limit `--max-warnings=14` w `package.json` blokuje nowe ostrzeżenia. Po każdej poprawce trzeba obniżyć limit.
- Reguła `typescript/no-unsafe-type-assertion` jest wyłączona (25 miejsc, głównie wartości zdarzeń MUI). Do zastąpienia strażnikami typów.
- mypy w trybie łagodnym: kolejno włączać `check_untyped_defs` i adnotacje w modułach.

### Krok 2 — warstwa izolacji tenantów i punkty rozszerzeń (M2) — ukończony 20.11.2026

Opis dla twórców modułów: [extensions.md](extensions.md).

Wynik:

- **Moduł `backend/apps/tenancy`:** `TenantContext` (aktywne członkostwo z sesji, zapamiętane na czas żądania), klasy uprawnień DRF `TenantMember` i `allows(capability)`, `tenant_permissions()`, tabela ról `Capability` (z `register_capability()` dla modułów), `TenantManager` / `for_tenant()` w 14 modelach z polem `organization`, hak limitów planu `enforce_limit()` (rdzeń bez limitów; błąd 403 z polami `code`, `resource`, `limit`).
- **Wszystkie 30 endpointów panelu** korzysta z nowej warstwy. Usunięto ok. 30 ręcznych kontroli ról, łańcuch importów `orders` → `catalog.api` → `stores.api` i stałe `*_ROLES`. Przed usunięciem automatycznie sprawdzono, że każda kontrola chroniła tylko metody zapisu.
- **Testy izolacji** (`tenancy/tests/test_isolation.py`): każda metoda każdego endpointu z identyfikatorami innej organizacji (brak danych B w udanych odpowiedziach, dane B bez zmian), spójność kluczy obcych między organizacjami, Viewer = 403 dla zapisu, 400 bez wybranej organizacji, utrata dostępu po zawieszeniu. Strażniki: nowy endpoint panelu bez wpisu w teście oraz nowy model z `organization` bez `TenantManager` powodują błąd. Sprawdzono mutacyjnie: usunięcie zakresu w jednym widoku powoduje błąd testu.
- **Punkty rozszerzeń backendu:** zmienna `KRAMIO_EXTENSIONS`, klasa `ExtensionConfig` (`api_urls` montowane pod `/api/v1/<prefix>/`, zarezerwowane prefiksy rdzenia), uprawnienia i limity w `ready()`, odbiorcy zdarzeń przez `handlers.py`. Przykładowe rozszerzenie z testami: `backend/apps/extensions/tests/example_extension/`. Rejestr adapterów płatności powstanie w kroku 4 razem z interfejsem `PaymentProvider`.
- **Punkty rozszerzeń frontendu:** moduły w `frontend/src/modules/<nazwa>/` wykrywane przy budowaniu (trasy, menu, zakładki ustawień sklepu, uprawnienia, tłumaczenia w `locales/`). `check-i18n` sprawdza też tłumaczenia modułów. Sprawdzono na tymczasowym module demo: typy, build, i18n i e2e (menu i strona modułu).
- **Naprawiony błąd (istniał przed krokiem 2):** po nowym zalogowaniu użytkownik z organizacją widział ekran „Create your organization”. Teraz serwer wybiera pierwszą organizację użytkownika, gdy sesja nie ma wyboru. Dodano testy backendu i test e2e.
- **Zmiana zachowania:** przy braku roli i obiekcie innej organizacji odpowiedź to teraz 403 (rola jest sprawdzana przed wyszukaniem obiektu), a nie 404. Nie ujawnia to istnienia obiektu. Komunikat 403 jest jednolity: „Your organization role does not allow this action.”

Testy po kroku 2: backend 124, frontend 54, e2e 6.

Pozostaje (opcjonalnie na końcu v1.0): PostgreSQL Row-Level Security jako dodatkowa warstwa obrony.

### Krok 3 — kontrakt API i operacje (M14, M12) — ukończony 22.11.2026

Wynik (4 commity na gałęzi `step-3-api`):

- **Operacje (3a):** identyfikator żądania `X-Request-ID` (Nginx przekazuje swój `$request_id`, więc logi Nginx i Django mają wspólny identyfikator; podrobione wartości są odrzucane), logi JSON z `request_id` (`LOG_FORMAT`, `LOG_LEVEL`), `/api/health/live` i `/api/health/ready` (baza i cache; 503 bez szczegółów błędu), healthcheck kontenera backendu.
- **Valkey i limity (3b):** cache Django na Valkey (w testach i CI cache w pamięci). Dekorator `rate_limit()` dla zapisu w koszyku (120/min), checkoutu (10/min), symulatora płatności i akceptacji zaproszenia (20/min); odpowiedź 429 z `Retry-After`. IP klienta przez `TRUSTED_PROXY_COUNT` (za Nginx wszyscy klienci mieli wcześniej ten sam adres). Globalne limity DRF: 600/min anonim, 1200/min użytkownik.
- **OpenAPI (3c):** drf-spectacular, `/api/schema/` i `/api/docs/` (publiczne w trybie debug, dla personelu w produkcji, chyba że `API_DOCS_PUBLIC=1`). Każdy endpoint ma typy żądania i odpowiedzi; test pilnuje, że każda trasa `/api/v1/` jest w schemacie; CI waliduje schemat z `--fail-on-warn`. Storefront przeniesiony na DRF z jawną kontrolą CSRF (sprawdzone mutacyjnie i na żywym stosie).
- **Typy frontendu (3d):** Orval generuje typy i typowane funkcje endpointów z `frontend/openapi.json`. Ręczne typy w `types.ts` i `storefront/api.ts` zastąpione aliasami. `just api-types` regeneruje całość; CI wykrywa nieaktualny schemat lub typy.
- **Decyzja — format odpowiedzi (22.11.2026):** bez koperty `{"data": ...}`. Zasoby zwracane bezpośrednio, listy w formacie paginacji DRF, błędy w formacie DRF (`{"detail": ...}` albo błędy pól). Identyfikator żądania w nagłówku `X-Request-ID`, a nie w treści. Powód: standard DRF, prostsze wygenerowane typy, brak dodatkowej warstwy.

Błędy znalezione dzięki schematowi i generatorowi (naprawione):

- `total` i `line_total` zamówienia w panelu były liczbami zmiennoprzecinkowymi JSON; teraz tekst jak wszystkie kwoty.
- Trasy magazynu były dołączone dwa razy (np. `/api/v1/warehouses/items/` obok `/api/v1/inventory/items/`).
- Frontend: typ `CheckoutOptions` miał pole `prices_include_vat`, którego API nie zwraca; formularz adresu używał typu odpowiedzi zamiast typu żądania; link zaproszenia był odczytywany z niewłaściwego typu.
- `.env.example`: `REDIS_URL` wskazywał nieistniejący host `redis`.
- Atrybuty wariantu: kontrakt to teraz słownik tekst → tekst (wcześniej dowolny JSON, a panel zakładał tekst).

Testy po kroku 3: backend 148, frontend 54, e2e 6.

### Krok 4 — płatności (M9, M6) — rdzeń ukończony 22.11.2026

Opis dla twórców adapterów: [extensions.md](extensions.md#payment-providers).

Wynik (moduł `backend/apps/payments`):

- **Interfejs `PaymentProvider` i rejestr** (`register_provider()`): `start()` (instrukcje albo `redirect_url` do strony operatora), `instructions()`, `parse_webhook()`, `refund()`, `payment_deadline()`, `is_available()`. Pomocnik `buyer_return_url()` dla adresu powrotu kupującego.
- **Adaptery rdzenia:** `bank_transfer` (potwierdza pracownik; zwrot zapisywany, pieniądze odsyła sprzedawca) i `fake_online` (symulator z podpisanymi webhookami, ta sama ścieżka co prawdziwy operator).
- **Model `Payment` przeniesiony** z `checkout` do `payments` bez zmiany tabeli (`SeparateDatabaseAndState`, przeniesiony `ContentType`). Sprawdzone na istniejącej bazie.
- **Webhooki** `POST /api/v1/payments/webhooks/<kod>/`: `PaymentEvent` z unikalną parą (dostawca, id zdarzenia), więc powtórzona dostawa nie księguje drugi raz; kontrola kwoty i waluty (`rejected`); płatność za zamkniętą próbę → `needs_review` (decyzja człowieka). Sprawdzone mutacyjnie.
- **Zwroty** `GET/POST /api/v1/orders/{id}/refunds/` (Owner, Admin, Manager, Accountant): pełne i częściowe, status `partially_refunded`, pole `refundable_amount`. Dwie fazy: rezerwacja zwrotu pod blokadą zamówienia, wywołanie operatora poza transakcją.
- **Ponowienie płatności** przez gościa po nieudanej próbie (`.../orders/{id}/payment/retry/`).
- **Wygasanie nieopłaconych zamówień:** Celery Beat co godzinę; przelew: termin sklepu + `BANK_TRANSFER_GRACE_DAYS`, online: `ONLINE_PAYMENT_TIMEOUT_HOURS`. Zwalnia rezerwację i anuluje płatność.
- **E-maile przez outbox:** wysyłka zamówienia, anulowanie z braku płatności, zwrot.
- **Frontend:** przycisk „Zapłać” dla operatorów ze stroną płatności (też automatyczne przekierowanie po checkoucie), ponowienie płatności z wyborem metody, karta zwrotów w szczegółach zamówienia.
- **E2E:** zakup w storefroncie → płatność przez symulator → częściowy zwrot w panelu.
- **Naprawa środowiska:** `celery-worker` i `celery-beat` miały osobne obrazy i po zmianie zależności działały na starym obrazie (worker nie startował od kroku 3, lokalnie bez wpływu na CI). Teraz Django i Celery używają jednego obrazu `kramio-backend:dev`. Zaległe zdarzenia outboxu dotarły po naprawie.

Pro (repozytorium `Kramio-pro`, 22.11.2026): adapter Stripe (Checkout Sessions: karta, BLIK, Przelewy24; weryfikacja podpisu webhooków; zwroty). Test na żywo w sandboxie Stripe: płatność kartą testową → webhook → zamówienie opłacone → częściowy zwrot. Rdzeń uruchamia moduł z innego repozytorium przez `compose.override.yaml` (PR #9).

Testy po kroku 4: backend 173, frontend 54, e2e 7.

### Krok 5 — dostawa cyfrowa (M8) — ukończony 22.11.2026

Wynik (moduł `backend/apps/digital`):

- **Pliki produktu** (`DigitalAsset`) w prywatnym buckecie RustFS, z sumą SHA-256. Produkt może mieć kilka plików. Nowa wersja pliku zwiększa `version`, a kupujący pobierają odtąd nową wersję. Plik, który ktoś kupił, jest archiwizowany zamiast usunięcia: kupujący zachowują dostęp, nowi go nie dostają. Limit rozmiaru: `DIGITAL_MAX_FILE_MB` (200 MB, Nginx 210 MB tylko dla tych adresów).
- **Zasady dostawy na plik:** limit pobrań (domyślnie 5) i okres dostępu w dniach (domyślnie 30). Puste pole oznacza brak limitu. Dostawa zapisuje kopię zasad, więc późniejsza zmiana nie zmienia tego, co sprzedano.
- **Dostawa po `order.paid`** przez outbox (`digital.grant_deliveries`). Unikalna para (pozycja zamówienia, plik), więc powtórzone zdarzenie nic nie tworzy. Zdarzenie `digital.delivery.created` wysyła e-mail z linkiem do strony zamówienia.
- **Pobieranie:** strona zamówienia kupującego (token w `#token=`) prosi o link podpisany przez `TimestampSigner`, ważny `DIGITAL_LINK_TTL_SECONDS` (300 s). Backend sprawdza link, opłacenie zamówienia, status, okres i limit pod blokadą wiersza, a potem przesyła plik strumieniowo (`attachment`, `no-store`). Awaria magazynu plików nie zużywa pobrania. Każde użycie linku liczy się jako pobranie.
- **Rejestr pobrań** (`DownloadRecord`): data, wersja pliku, sieć klienta skrócona do /24 (IPv4) lub /48 (IPv6) i User-Agent.
- **Odebranie dostępu:** pełny zwrot, anulowanie zamówienia albo decyzja sprzedawcy. Częściowy zwrot zachowuje dostęp. Sprzedawca może przywrócić dostęp albo odnowić dostawę (zeruje licznik i liczy okres od nowa).
- **Panel:** zakładka „Pliki” produktu cyfrowego; karta „Dostawa cyfrowa” w zamówieniu z historią pobrań i przyciskiem „Wydaj brakujące pliki” (dla pliku dodanego po zakupie).
- **Storefront:** sekcja „Twoje pliki” na stronie zamówienia.
- **Bezpieczeństwo, sprawdzone mutacyjnie:** zakres tenanta, limit pobrań, wymóg opłacenia, ważność linku i okres dostępu. Nowe endpointy panelu są w teście izolacji.
- **E2E:** sprzedawca dodaje plik → kupujący płaci przez symulator → pobiera plik → licznik w panelu. Test onboardingu jest teraz osobnym projektem Playwrighta, od którego zależą pozostałe testy (wcześniej zależał od kolejności plików).

Ograniczenia v1.0: dostawa tylko dla zamówień ze storefrontu (zamówienie z panelu nie ma strony kupującego). Brak pobierania częściami (`Range`). Prawo odstąpienia od umowy dla treści cyfrowych (zgoda kupującego na natychmiastową dostawę) opisuje krok 8 i musi je sprawdzić prawnik.

Testy po kroku 5: backend 195, frontend 55, e2e 8.

### Krok 6 — subskrypcje SaaS i panel operatora (M13, Pro) — ukończony 23.11.2026

Rdzeń (gałąź `step-6-saas-hooks`):

- **Operator platformy:** `is_platform_operator()` i `IsPlatformOperator` (Root albo grupa `Admin`), pole `is_platform_operator` w `/auth/me/`, pozycje menu modułu z `platformOnly: true`.
- **Test izolacji** pomija endpointy modułów (każdy moduł testuje swoje).
- **`just api-types`** wyłącza moduły, więc lokalny override Pro nie dodaje endpointów Pro do schematu rdzenia.
- **E2E:** każdy test zakłada własną organizację (testy nie dzielą stanu; limity planu Pro liczą się na organizację).

Pro (`kramio_pro.billing`, gałąź `step-6-billing` w `Kramio-pro`):

- **Modele:** `Plan` (cena, limity sklepów, produktów i członków; puste = bez limitu), `Subscription` (stan z Stripe), `Entitlement` (wyjątek operatora od limitu, opcjonalnie do daty), `BillingEvent` (deduplikacja webhooków), `OperatorAction` (dziennik audytu, tylko do odczytu w panelu Django).
- **Plany startowe:** Free 0 zł (1 sklep, 50 produktów, 2 członków), Pro 49 zł (3, 1000, 10), Business 149 zł (10, bez limitu, 50). Edycja w panelu Django, potem `manage.py billing_sync_stripe` (produkty, ceny miesięczne, konfiguracja portalu; polecenie jest idempotentne).
- **Limity:** checker rejestrowany w rdzeniu (`register_limit_checker`). Członkowie to aktywne członkostwa plus oczekujące zaproszenia. Zarchiwizowane produkty się nie liczą. Komunikat 403 mówi, co zrobić. Liczenie i tworzenie nie są jedną transakcją, więc równoległe żądania mogą przekroczyć limit o jeden (limity planu nie są granicą bezpieczeństwa).
- **Stripe Billing:** Checkout (`mode=subscription`, jeden klient Stripe na organizację), portal klienta (zmiana planu, karta, faktury, anulowanie na koniec okresu), webhook `/api/v1/billing/webhooks/stripe/`. Handler zawsze czyta subskrypcję ze Stripe od nowa, więc spóźnione lub przestawione zdarzenia nie cofają stanu. Zdarzenie o starej subskrypcji nie zastępuje aktywnej. `past_due` zachowuje plan, dopóki Stripe ponawia płatność.
- **Panel operatora** (`/operator`, tylko operatorzy): lista organizacji z planem, wykorzystaniem i właścicielem, wyszukiwanie, filtr statusu; zawieszenie i przywrócenie z wymaganym powodem; indywidualne limity; dziennik audytu. Zawieszona organizacja: członkowie tracą dostęp, sklepy nie działają.
- **Strona „Plan i płatności”** (`/billing`): obecny plan, wykorzystanie limitów, plany do wyboru, przejście do Checkout lub portalu.
- **Płatności sklepu (Stripe):** adapter pomija sesje Checkout w trybie subskrypcji (należą do modułu billing).
- **Testy:** Pro 39 (billing 27, płatności 12), sprawdzone mutacyjnie: dostęp tylko dla operatorów, sprawdzanie limitu, zakres organizacji w liczeniu, ochrona przed starym zdarzeniem, status `unpaid`, wygasanie wyjątku. Rdzeń z Pro: 198 testów (plugin `kramio_pro.pytest_plugin` wyłącza limity Pro w testach rdzenia).

Ograniczenia v1.0: tylko plany miesięczne, bez okresu próbnego, jedna waluta planów (PLN). Płatności sklepów idą na konto platformy; Stripe Connect (konto każdego sprzedawcy) to v2.

Testy po kroku 6: backend 198, frontend 56, e2e 8; Pro 39.

### Krok 7 — demo online (M12, M11)

Plan (do zrobienia: 7b i 7c):

- Polecenie `seed_demo`: organizacja, sklep, produkty ze zdjęciami, zamówienia, użytkownik demo w Keycloak.
- Storefront: wyszukiwanie i filtr kategorii.
- Pro: `compose.prod.yaml`: kontenery bez roota, sekrety z otoczenia, TLS, health checki, limity zasobów, zamknięte porty administracyjne.
- Pro: kontener `db-backup`: `pg_dump` codziennie o 0:00, 7 ostatnich kopii, opcjonalnie kopia do S3.
- Reset danych demo co noc. Konto demo nie może zmienić hasła ani zaprosić prawdziwych adresów e-mail.
- Wdrożenie na serwer (decyzja D4).

**7a (rdzeń) — ukończony 23.11.2026**, gałąź `step-7-demo`:

- **Storefront:** wyszukiwanie (`q`: nazwa, opis, dokładny SKU) i filtr kategorii (`category`, z podkategoriami); publiczna lista kategorii z liczbą produktów. Filtry są w adresie URL, więc link można udostępnić.
- **`seed_demo`** (`just seed-demo`): palarnia kawy „Kramio Coffee Roasters”: 6 kategorii, 14 produktów (warianty, zdjęcia generowane przez Pillow, 2 e-booki PDF), stany magazynowe, 16 klientów, 45 zamówień z 30 dni (różne statusy, płatności, rezerwacje stanów, dostawy cyfrowe). Konto demo w Keycloak (`demo@example.com` / `kramio-demo`) połączone z użytkownikiem Django. `--owner` daje organizację demo istniejącemu kontu. Ponowne uruchomienie zastępuje dane (usuwa też pliki w RustFS).
- **Tryb demo (`DEMO_MODE=1`):** reset danych i hasła demo codziennie o 3:00 UTC (Celery Beat); e-maile tylko na adresy przykładowe (RFC 2606), sprawdzone przez Mailpit; zaproszenia tylko na takie adresy; komunikat demo w panelu i sklepie oraz dane logowania na stronie logowania. Reset usuwa organizację demo i organizacje założone przez konto demo, ale nie organizacje z innymi członkami.
- Zmiana hasła w Keycloak przez konto demo jest możliwa, ale reset co noc przywraca hasło.

Testy po 7a: backend 210, frontend 56, e2e 9.

**7b (Pro) — ukończony 23.11.2026**, gałąź `step-7-production` w `Kramio-pro`, folder `deploy/`:

- **`compose.prod.yaml`:** jedna domena za Caddy (automatyczny TLS Let's Encrypt, przekierowanie HTTPS, HSTS); frontend zbudowany z modułami Pro jako pliki statyczne; gunicorn; Keycloak w trybie produkcyjnym pod `/auth` (realm z sekretami ze zmiennych środowiskowych, rejestracja i reset hasła wyłączone). Konsola Keycloak i realm `master` zwracają 404 publicznie; panele administracyjne (Keycloak, Django, Mailpit) tylko przez tunel SSH na `127.0.0.1`. Backend i Celery bez roota z `no-new-privileges`, limity pamięci, health checki, wymagane sekrety (`${VAR:?}`).
- **`db-backup`:** `pg_dump` obu baz codziennie o 0:00 UTC, 7 ostatnich kopii, opcjonalnie kopia do S3; instrukcja odtwarzania.
- **Rdzeń:** `DJANGO_SECURE_PROXY` (HTTPS za proxy) i `DJANGO_CSRF_TRUSTED_ORIGINS`.
- **Sprawdzone lokalnie** (`DOMAIN=localhost`): logowanie kontem demo przez Keycloak, panel, zakup i pobranie e-booka, blokada ścieżek administracyjnych, nagłówki, kopie zapasowe. Zużycie pamięci całego stosu: ok. 2,3 GB, więc wystarczy VPS z 4 GB RAM.

7c (wdrożenie demo) czeka na decyzję D4 (serwer i domena).

### Krok 8 — pakiet dla kupującego i portfolio (M14)

- Dokumentacja głównie po angielsku, z polską wersją: Getting started, architektura, rozszerzanie.
- Przewodniki: zmiana marki, dodanie modułu, dodanie dostawcy płatności, wdrożenie.
- README dla rekrutera: zrzuty ekranu lub GIF, diagram, link do demo, sekcja „kluczowe decyzje inżynierskie” (outbox, idempotencja, współbieżność, BFF, izolacja tenantów).
- `CLAUDE.md` / `AGENTS.md` z konwencjami projektu dla agentów AI.
- Wartości domyślne checkoutu opisane z zastrzeżeniem, że nie są poradą podatkową ani prawną.
- Treści cyfrowe: zgoda kupującego na natychmiastową dostawę i utrata prawa odstąpienia od umowy (checkbox w checkoucie, tekst w e-mailu). Sprawdza prawnik.
- Rdzeń: plik `LICENSE` (MIT). Pro: licencja komercyjna (EULA). Warunki licencji Pro i sprzedaży sprawdza prawnik.
- Sprawdzenie zgodności licencji zależności z MIT i z dystrybucją komercyjną. Aktualizacja `THIRD_PARTY_NOTICES.md`.
- Strona porównania Community / Pro w README i kontakt Enterprise. `CHANGELOG.md` w obu repozytoriach.

**Wynik (23.11.2026)**, gałęzie `step-8-buyer-package` (rdzeń i Pro):

- **Marka:** nazwy widoczne to teraz Kramio (tytuł, panel, nadawca e-maili, Keycloak, nazwy pakietów). Identyfikatory techniczne (`commerce-platform`, baza `commerce`, kolejki `commerce.*`) zostają; przewodnik „Rebranding” opisuje, jak je zmienić przy nowej instalacji. Realm Keycloak jest odczytywany z `OIDC_ISSUER`.
- **Dokumentacja:** nowe README (zrzuty ekranu z danych demo, diagram, „kluczowe decyzje inżynierskie”, porównanie Community/Pro bez cen), `README.pl.md`, `docs/getting-started.md`, `docs/README.md` (spis), przewodniki `guides/rebranding.md`, `guides/checkout-defaults.md` (z zastrzeżeniem: to nie porada podatkowa ani prawna), `guides/deployment.md`; odświeżone `architecture.md`.
- **`AGENTS.md`** z konwencjami dla agentów AI i `CLAUDE.md`, który go importuje.
- **Treści cyfrowe:** checkbox zgody na natychmiastową dostawę i utratę prawa odstąpienia (wymagany, gdy w koszyku jest produkt cyfrowy), data zgody w zamówieniu, tekst w e-mailu i informacja w panelu.
- **Licencje:** `LICENSE` (MIT) w rdzeniu; przegląd licencji zależności w `THIRD_PARTY_NOTICES.md` (brak GPL/AGPL; LGPL `psycopg` i MPL `mozilla-django-oidc` zgodne przy użyciu bez modyfikacji). Pro: szkic EULA (Single Project / Unlimited, 12 miesięcy aktualizacji), oznaczony jako nieobowiązujący do czasu sprawdzenia przez prawnika.
- **`CHANGELOG.md`** w obu repozytoriach.
- **Poprawka:** pola wielowierszowe w panelu rosną z tekstem (motyw miał stałą wysokość, opis produktu nachodził na etykietę).

Pozostaje: link do demo (po D4). Sprawy sprzedaży Pro są w prywatnym repozytorium Pro.

### Krok 9 — przegląd przed publikacją (M12)

- Przegląd bezpieczeństwa: nagłówki, CSP, CORS, audyt zależności, skan sekretów.
- Sprawdzenie odtworzenia bazy z kopii.
- Ostatnia aktualizacja specyfikacji i tego dokumentu.

**Wynik (23.11.2026)**, gałęzie `step-9-security-review` (rdzeń i Pro). Szczegóły: [security.md](security.md).

- **Przegląd kodu** (niezależny audyt obu repozytoriów): brak problemów wysokiej wagi. Naprawione i pokryte testami, sprawdzonymi mutacyjnie:
  - wylogowanie kończy teraz także sesję Keycloak (wcześniej na wspólnym komputerze następna osoba była logowana jako poprzednia); sesja trwa 12 godzin;
  - hasło administratora Keycloak trafia do kontenerów aplikacji tylko w trybie demo (Pro);
  - produkcja (`DEBUG=0`) odmawia startu z publicznymi wartościami deweloperskimi;
  - webhook symulatora odrzucany przy wyłączonym symulatorze, bez błędu 500 dla treści spoza UTF-8;
  - limit szybkości i dzienny limit zaproszeń (50 na organizację);
  - limity planu przy przywróceniu zarchiwizowanego produktu lub zawieszonego członka;
  - codzienne usuwanie nieużywanych koszyków gości; najwyżej 50 sztuk w zamówieniu;
  - zdjęcia i logo bez metadanych EXIF/GPS;
  - szczegóły błędów operatora płatności tylko w logu serwera.
- **Nagłówki:** Nginx (dev): `nosniff`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`. Caddy (Pro): dodatkowo HSTS i ścisła polityka CSP; sprawdzona na stosie produkcyjnym (logowanie, zakup, pobranie, bez naruszeń CSP). Czcionka Inter w paczce aplikacji zamiast Google Fonts (prywatność, CSP). CORS: brak, API tylko dla własnego originu.
- **Zależności:** `npm audit` i baza OSV dla wszystkich pakietów z `uv.lock`: brak znanych podatności.
- **Sekrety:** skan wzorców w obu repozytoriach z pełną historią: brak kluczy i plików `.env` (tylko fikcyjne wartości w testach). Przed publikacją (krok 10) uruchomić dedykowany skaner, np. gitleaks.
- **Kopie zapasowe (Pro):** odtworzenie kopii do skasowanej bazy według instrukcji z `deploy/README.md`; liczby rekordów zgodne, aplikacja działa.
- **Znane ograniczenia** (opisane w security.md): jedno konto Stripe dla wszystkich sklepów (Stripe Connect w v2), brak CAPTCHA w checkoucie, wyłączenie konta w Keycloak działa od następnego logowania, brak RLS w PostgreSQL.

### Krok 10 — publikacja rdzenia

Repozytorium git istnieje od 20.11.2026 (decyzja D2). Ten krok tylko publikuje rdzeń.

- Skan całej historii skanerem sekretów (np. gitleaks).
- Sprawdzenie, czy rdzeń nie zawiera kodu Pro.
- Decyzja: publikacja z pełną historią albo publiczne repozytorium od czystego commita.
- Zmiana widoczności repozytorium rdzenia na publiczne. Repozytorium Pro pozostaje prywatne.

**Wynik (28.11.2026)**, gałęzie `step-10-publication` (rdzeń i Pro):

- **Historia:** decyzja — publikacja z pełną historią (26 commitów, PR-y i CI pokazują proces pracy).
- **Sekrety:** wyszukiwanie wzorców kluczy (Stripe, AWS, GitHub, Slack, Google, klucze prywatne) w każdej wersji każdego pliku z historii: brak. Z plików środowiska w historii jest tylko `.env.example` z publicznymi wartościami deweloperskimi.
- **Dedykowany skaner:** lokalny gitleaks nie został uruchomiony (narzędzie agenta zablokowało obcy obraz Docker). Zamiast niego po publikacji działa GitHub secret scanning: skanuje całą historię i blokuje push z kluczem (push protection).
- **Tożsamość:** w historii są tylko adresy `noreply` (autor, GitHub, Dependabot, współautor AI).
- **Kod Pro:** w historii rdzenia nie ma plików Pro, a rdzeń nie importuje `kramio_pro`.
- **Treści wewnętrzne:** poziomy oferty, decyzje o sprzedaży (Stripe, VAT OSS, księgowy, prawnik) i instrukcja dla agenta AI (`example_sso.md`) przeniesione do repozytorium Pro. Wcześniejsze wersje zostają w historii.
- **`.github/SECURITY.md`:** zgłaszanie podatności przez prywatne zgłoszenie w GitHub (Security Advisories).
- **Publikacja (28.11.2026):** repozytorium rdzenia jest publiczne (https://github.com/Vadym-Yarmoshuk/Kramio), Pro zostaje prywatne. Włączone: opis i tematy, secret scanning z push protection (brak alertów), prywatne zgłaszanie podatności, ochrona `main` (PR i trzy wymagane testy CI: Backend, Frontend, Playwright; bez force-push i usuwania gałęzi).

### Praca z repozytorium

- Repozytorium rdzenia: obecny folder, gałąź `main`, zdalne `origin` = `git@github.com:Vadym-Yarmoshuk/Kramio.git`, publiczne od kroku 10.
- Autor commitów: adres noreply GitHuba (ustawiony lokalnie dla repozytorium), aby prywatny e-mail nie trafił do publicznej historii.
- Repozytorium Pro (`Kramio-pro`): osobne, zawsze prywatne. Powstaje przy pierwszym kodzie Pro (adapter płatności w kroku 4).
- Jedna gałąź na krok planu. Małe commity z opisem w stylu `feat(tenancy): ...`, `fix(...)`, `docs(...)`. Merge po przejściu CI.
- `.gitattributes` wymusza końce linii LF. Skrypty i pliki konfiguracyjne trafiają do kontenerów Linux, gdzie CRLF je psuje.
- Nigdy nie dodawać `.env` ani innych plików z sekretami.

## Roadmap v2

Te funkcje nie są w zakresie v1.0. Ich priorytety, podział na Core i Pro oraz nowe
pomysły są w [planie ulepszeń](improvement-plan.md).

- Realizacja jednego zamówienia z wielu magazynów i wygasanie rezerwacji.
- Faktury, KSeF, stawki VAT per produkt.
- Własne domeny sklepów i weryfikacja domen.
- Federacja Google i Microsoft w Keycloak.
- Topic exchange `commerce.events` dla zewnętrznych konsumentów i webhooki dla klientów platformy.
- Koszyk powiązany z kontem klienta i konto klienta w storefroncie.
- Importy i eksporty katalogu.
- OpenTelemetry i monitoring kolejek.
- Rabaty i ceny promocyjne.

## Decyzje do podjęcia

| ID | Decyzja | Rekomendacja | Stan |
|---|---|---|---|
| D1 | Licencja i widoczność kodu | Open core: publiczny rdzeń na MIT, płatne moduły „Pro” w prywatnym repozytorium. | **Podjęta 20.11.2026** (sekcja [Model dystrybucji](#model-dystrybucji-open-core-decyzja-20112026)) |
| D2 | Moment założenia repozytorium git | Git od teraz, prywatnie. Publikacja rdzenia w kroku 10. | **Podjęta 20.11.2026** |
| D3 | Dostawca płatności dla adaptera Pro | Stripe w trybie testowym. Obsługuje płatności sklepu i subskrypcje SaaS. | **Podjęta 22.11.2026** (Stripe, sandbox) |
| D4 | Serwer dla demo online | VPS z Docker Compose i 4 GB RAM (zmierzone zużycie stosu: ok. 2,3 GB), np. Hetzner CX22, oraz domena. | Odłożona 23.11.2026 (najpierw pakiet produkcyjny 7b) |

## Postęp według etapów

| Etap | Stan | Co jest wdrożone / co pozostało |
|---|---|---|
| M1 — fundament | Ukończony lokalnie | Django + DRF, React + TypeScript + Vite + MUI, PostgreSQL, Docker Compose, Nginx, Keycloak, RustFS, RabbitMQ, Valkey, Mailpit, Celery Worker i Celery Beat. |
| M2 — tożsamość i multi-tenancy | Częściowo ukończony | Logowanie OIDC, organizacje, członkostwa, role, zaproszenia. Krok 2 ukończony: warstwa `tenancy`, testy izolacji wszystkich endpointów, punkty rozszerzeń. v1.0 (opcjonalnie): RLS. v2: federacja Google/Microsoft. |
| M3 — katalog produktów | Częściowo ukończony | Sklepy, produkty, kategorie, warianty, ceny, zdjęcia, publiczny katalog, dostępność. v2: importy i eksporty. |
| M4 — magazyn | Częściowo ukończony | Magazyny, stany, korekty, historia ruchów, rezerwacja w jednym magazynie. v2: wiele magazynów i wygasanie rezerwacji. |
| M5 — klienci i koszyki | Częściowo ukończony | Klienci, adresy, koszyk gościa (HttpOnly, hash tokenu, CSRF, wygaśnięcie po 30 dniach). v2: koszyk powiązany z kontem. |
| M6 — zamówienia i checkout | Częściowo ukończony | Idempotentny checkout gościa, ponowne liczenie cen, rezerwacja, dostawa, VAT w cenie, regulamin, opcjonalny NIP, e-maile. Krok 4: wygasanie nieopłaconych zamówień, ponowienie płatności, e-mail o wysyłce. v2: realizacja z wielu magazynów, przesyłki. |
| M7 — zdarzenia RabbitMQ | Częściowo ukończony | Outbox, dyspozytor, idempotentni odbiorcy, ponawianie, dead letter, czyszczenie. v2: `commerce.events` i monitoring kolejek. |
| M8 — dostawa cyfrowa | Ukończony | Krok 5: pliki w prywatnym buckecie z wersjami, dostawa po `order.paid`, podpisane linki, limity, okres dostępu, rejestr pobrań, odebranie dostępu. |
| M9 — płatności | Rdzeń ukończony | Krok 4: interfejs i rejestr dostawców, przelew, symulator, webhooki z deduplikacją, zwroty, ponowienie, wygasanie. Pro: adapter Stripe. |
| M10 — panel administracyjny | Częściowo ukończony | Pulpit ze statystykami, zamówienia, produkty, kategorie, magazyn, klienci, sklepy z ustawieniami checkoutu i brandingu, organizacja. Testy Vitest i Playwright (krok 1). |
| M11 — storefront | Ukończony (v1.0) | Strona główna z wyszukiwaniem i filtrem kategorii, produkt, koszyk, checkout w 3 krokach (zgoda na dostawę cyfrową), strona zamówienia z pobieraniem plików. v2: domeny sklepów, konta kupujących. |
| M12 — produkcja i demo | Ukończony poza wdrożeniem | Krok 3: rate limiting, logi JSON, request ID, health checki. Krok 7: `seed_demo`, tryb demo, `compose.prod.yaml` i kopie bazy (Pro). Krok 9: przegląd bezpieczeństwa, CSP, test odtworzenia kopii. Pozostaje: demo online (D4). |
| M13 — subskrypcje SaaS i panel operatora | Ukończony (Pro) | Krok 6: plany i limity w bazie, wyjątki operatora, Stripe Billing (Checkout, portal, webhooki), panel operatora z zawieszaniem i dziennikiem audytu. Rdzeń: rola operatora platformy i `platformOnly` w menu modułów. |
| M14 — jakość i pakiet dla kupującego | Ukończony poza sprzedażą | Krok 1: CI, Dependabot, testy. Krok 3: OpenAPI, generowane typy. Krok 8: dokumentacja EN/PL, przewodniki, `AGENTS.md`, LICENSE (MIT), szkic EULA Pro, CHANGELOG. Krok 9: `security.md`. Krok 10: publiczne repozytorium, `SECURITY.md`. Sprzedaż Pro: prywatne repozytorium Pro. |

## Uzgodnione decyzje

- **Cel projektu (18.11.2026):** szablon SaaS do sprzedaży i portfolio, nie prawdziwy sklep.
- **Plan v1.0 (20.11.2026):** kolejność i zakres jak w sekcji [Plan wydania v1.0](#plan-wydania-v10).
- **Open core (20.11.2026):** rdzeń publiczny na MIT, moduły Pro prywatne na licencji komercyjnej. Rdzeń nie zależy od Pro.
- **Marka (20.11.2026):** **Kramio**, od polskiego słowa „kram” (stragan). Nazwa nie zawiera słowa „Django”, bo to znak towarowy Django Software Foundation. Django wolno podać tylko w opisie („starter for Django + React”). Obecne nazwy w kodzie (`Commerce Platform`, realm `commerce-platform`) zmieniamy w kroku 8 według przewodnika „jak zmienić markę”. Przed sprzedażą trzeba sprawdzić nazwę w rejestrach znaków towarowych (np. TMview).
- **Git (20.11.2026):** repozytorium od teraz, prywatne. Publikacja rdzenia w kroku 10. Zmienia decyzję z 18.11.2026 („git na końcu”).
- **Poziomy oferty (20.11.2026):** Community (darmowy) i Pro (dwa warianty licencji: jeden projekt / bez limitu). Enterprise tylko jako kontakt. Bez poziomu Premium na start.
- **Backorder (18.11.2026):** nie sprzedajemy towaru fizycznego bez wolnego stanu. Koszyk blokuje taki wariant. Ustawienie sklepu można dodać później.
- **Rynek domyślny (18.11.2026):** Polska. Nowe sklepy mają domyślnie PLN, `pl-PL` i `Europe/Warsaw`.
- **Wersje zależności (18.11.2026):** zawsze najnowsze stabilne wersje, jeśli działają razem w Dockerze.
- Backend pozostaje **Django + Django REST Framework**. FastAPI nie zastępuje Django w tym projekcie.
- **Keycloak** obsługuje logowanie, hasła, MFA i federację. Django przechowuje lokalny rekord użytkownika jako principal aplikacji; nie jest drugim źródłem haseł.
- Dostęp do organizacji wynika z aktywnego członkostwa Django `Membership`. Grupy Keycloak nie nadają uprawnień tenantowych.
- Role platformowe Django (`Root`, `Admin`, `User`) są odrębne od ról organizacji (`Owner`, `Admin`, `Manager`, `Sales`, `Warehouse`, `Accountant`, `Viewer`). `Root` platformy i `Owner` organizacji to różne uprawnienia.
- Architektura pozostaje modularnym monolitem.
- Klienci i ich adresy są współdzieleni w obrębie organizacji, nie osobno dla każdego sklepu. Zamówienie zapisuje migawkę adresu.
- Publiczne zdjęcia: bucket RustFS pozostaje prywatny. Backend przesyła zdjęcie tylko dla aktywnego produktu w aktywnym sklepie (`Cache-Control: public, max-age=300`, `ETag`). Po archiwizacji produktu cache może podawać zdjęcie jeszcze do 5 minut.
- Dostępność: publiczne API zwraca tylko `available: true/false`. Produkty cyfrowe są zawsze dostępne. Koszyk nie rezerwuje stanu.
- Storefront identyfikuje sklep przez UUID, nie slug, bo slug jest unikalny tylko wewnątrz organizacji.

## Uwagi techniczne i ograniczenia

- Valkey (licencja BSD) działa w Compose, ale Django go jeszcze nie używa. Krok 3 podłącza go do cache i rate limitingu. Redis 8 zastąpiono Valkey ze względu na licencję AGPL/RSAL/SSPL, niewygodną dla szablonu na sprzedaż.
- Wersje (18.11.2026): Python 3.14.10, uv 0.13.9, Django 6.1.3, DRF 3.18.3, Celery/Kombu 5.7.0, psycopg 3.3.9, Pillow 13, gunicorn 27, PostgreSQL 18.7, RabbitMQ 4.4.1, Valkey 9.1.3, nginx 1.31.9, Keycloak 26.8.2, RustFS 1.0.6, Mailpit 1.34.0, Node 26.13.1, React 19.3, TypeScript 7.0, Vite 8.3, MUI 9.5, React Router 8.5. Celery obsługuje Pythona najwyżej do 3.14, dlatego nie użyto Pythona 3.15.
- Django 6.1: konfiguracja poczty przez `MAILERS` (ustawienia `EMAIL_*` są przestarzałe).
- PostgreSQL 18: wolumen `postgres18_data` montowany w `/var/lib/postgresql`. Stary wolumen `postgres_data` (PostgreSQL 17) został jako kopia i można go usunąć.
- Compose uruchamia `celery-worker` (kolejki `commerce.default`, `commerce.outbox`, `commerce.notifications`, 2 procesy), `celery-beat` i `mailpit` (<http://localhost:8025/>).
- Rezerwacja zamówienia wymaga, by wszystkie fizyczne pozycje były dostępne w jednym magazynie.
- Testy współbieżności (`test_concurrency.py`) używają `TransactionTestCase` i wątków. Na innej bazie niż PostgreSQL są pomijane. SQLite nie zastępuje PostgreSQL w testach blokad i transakcji.
- Testy publicznych zdjęć zastępują RustFS atrapą. Przesyłania zdjęć z prawdziwego RustFS przez endpoint publiczny nie sprawdzono ręcznie.
- Gdy `DJANGO_DEBUG` nie jest `1`, aplikacja nie uruchomi się bez `DJANGO_SECRET_KEY`.
- Ruff, mypy i `makemigrations --check` przechodzą dla całego backendu i działają w CI.
- Serwer Vite w Dockerze używa pollingu (`VITE_USE_POLLING=1`), bo Docker Desktop na Windows nie przekazuje zdarzeń zmian plików.
- Nie odczytywać ani nie modyfikować `.env`. Nie umieszczać jego sekretów w dokumentacji.

### Polecenia

Zadania są w [`justfile`](../justfile) i opisane w [README](../README.md#development-tasks): `just check` (lint, typy, testy), `just test`, `just e2e`. Bez `just`: `docker compose run --rm backend uv run --no-sync pytest`.

## Punkt wznowienia

Ostatnia praca (28 listopada 2026 r.): krok 10 ukończony, rdzeń jest publiczny. Kroki 1–10 i U1 (motywy White i Black) są na `main` w obu repozytoriach.

U4 (sklep i panel jako osobne aplikacje, dwie domeny), U3.8 (SEO sklepu), U2.7 (miniatury zdjęć) i U3.19 (Storybook) są na `main`. U2.1–U2.2 (obrazy w GHCR ze skanem Trivy i SBOM w Core i Pro, wydania z tagów) są na `main`. U3.1 (kody rabatowe) jest na `main`. U3.2 (stawki VAT per produkt) jest na `main`. U3.3 (faktury PDF) i U3.3a (faktury korygujące) są na `main`. U3.5 (przesyłki i przewoźnicy w Core, moduł InPost w Pro) jest na `main` w obu repozytoriach. U3.9 (konta kupujących, adresy, koszyk na koncie) jest na `main` w Core, realm kupujących we wdrożeniu Pro. U2.3 (raportowanie błędów) i U2.6 (szyfrowane kopie poza serwerem, test odtworzenia) są na `main` w Core i Pro. U3.10 (atrybuty i filtry produktów) i U3.13 (import i eksport CSV) są na `main`. U2.10 (klucze API) i U2.11 (webhooki wychodzące) są na `main` w Core i Pro. U2.12 (dziennik aktywności) i U2.13 (RODO w panelu i na koncie kupującego) są na `main` w Core i Pro. U2.14 (weryfikacja dwuetapowa wymagana przez organizację) jest na `main` w Core i Pro. U2.15 (e-maile HTML z brandingiem i językiem sklepu) jest na `main` w Core i Pro. U2.9 (wyszukiwanie z literówkami, ranking i sortowanie) jest na `main`. U2.8 (cache katalogu w Valkey z ETag) jest na `main`. U3.15 (wyszukiwarka globalna Ctrl+K) jest na `main`. U3.14a (akcje masowe) jest na `main`. U3.14 (akcje masowe i zapisane filtry) jest na `main`. U3.16 (centrum powiadomień), U3.17 (lista startowa) i U3.18 (raporty sprzedaży) są na `main`. U3.20 i U3.21 (testy dostępności i testy wizualne) są na `main`. U3.6 (wiele magazynów, wygasanie rezerwacji) jest na `main`. U3.11 (opinie o produktach) jest na `main`. U2.5 (OpenTelemetry) jest na `main`. U2.4 (endpoint metryk w Core; Prometheus, Grafana i alerty w Pro) jest na `main` w Core i Pro. U3.12 (własne domeny sklepów w Core, Caddy on-demand TLS w Pro) jest na `main` w Core i Pro. Z planu ulepszeń zostały U3.4 (KSeF) i U3.7 (Stripe Connect).

**Następne kroki:** krok 7c (wdrożenie demo) po decyzji D4; kolejne etapy [planu ulepszeń](improvement-plan.md).

Do uruchomienia środowiska lokalnego służy instrukcja w [README](../README.md). Specyfikację docelową opisuje [spec.md](spec.md), a decyzje architektoniczne [architecture.md](architecture.md).
