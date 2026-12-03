# Plan ulepszeń po v1.0

Ten plan opisuje rozwój Kramio po wydaniu v1.0. Plan v1.0, krok 10 (publikacja rdzenia)
i wdrożenie demo zostają w [implementation-status.md](implementation-status.md). Funkcje
z sekcji „Roadmap v2” są tutaj z priorytetem i podziałem na Core i Pro.

Plan ma cztery części:

- **U1:** własne motywy „White” i „Black”. Kolory przychodzą z motywu, a nie z kodu stron.
- **U2:** rozbudowa serwera: obserwowalność, wydania, kopie, wydajność, integracje.
- **U3:** rozbudowa backendu i frontendu: nowe funkcje sprzedaży, klienta i panelu.
- **U4:** dwie aplikacje frontendowe (sklep dla klientów, panel dla firmy) na jednym backendzie.

## Zasady

- Jeden etap to jedna gałąź i jeden PR, tak jak w planie v1.0.
- Każdy punkt ma oznaczenie **Core** (MIT, to repozytorium) albo **Pro** (prywatne
  repozytorium). Podział to propozycja (decyzja P2).
- Rozmiar: **S** (do 1 dnia), **M** (kilka dni), **L** (tydzień lub więcej).
- Każda zmiana zachowania ma testy. Każda zmiana API przechodzi przez `just api-types`.

## U1 — motywy „White” i „Black” (Core, M) — ukończony 28.11.2026

### Wynik

- Motyw szablonu MUI zastąpiony. Wszystkie kolory są w `frontend/src/theme/`:
  - skale w `tokens.ts`;
  - role w `colorSchemes.ts`;
  - wygląd komponentów w `components/`;
  - części układu w `layout.tsx`.
- Strony nie mają już kolorów w `sx`:
  - 59 tekstów drugorzędnych używa wariantu `hint` albo domyślnego koloru `caption`;
  - tła i ramki dają `SidePanel`, `MediaPlaceholder`, `MediaThumb`, `ThumbnailButton`,
    `FramedArea`, `HeroBackdrop`, `GradientPage` i `FloatingToolbar`.
- Menu motywu (Biały, Czarny, Systemowy) jest w panelu, sklepie i na stronie logowania.
  Prefiks zmiennych CSS: `--kramio-`.
- Kolor marki sklepu działa w obu motywach. `branding.ts` dopasowuje go do kontrastu 3:1
  z tłem strony.
- `npm run theme:check` działa w `just lint` i CI. Sprawdza też moduły frontendu (Pro).
  Zgłasza też `color="text.secondary"`, bo MUI 9 ignoruje ścieżki palety w propie `color`.
- Testy (34): kontrast WCAG w obu motywach, te same role w obu schematach, brak
  powtórzonych komponentów w grupach nadpisań, kolor marki. Strażnik i testy sprawdzone
  mutacjami.
- Naprawione błędy szablonu:
  - każdy alert był pomarańczowy;
  - `MuiDrawer` w dwóch plikach gubił tło menu;
  - pole z błędem nie miało czerwonej ramki.
- Przewodnik: [guides/theming.md](guides/theming.md).
- Zrzuty ekranu w obu motywach zostały sprawdzone ręcznie. Automatyczne testy wizualne
  zostają w U3.21.

### Stan przed zmianą (zmierzony 28.11.2026)

- Motyw pochodzi z szablonu MUI Dashboard: niebieski kolor `brand`, schematy jasny
  i ciemny w `frontend/src/theme/shared/`.
- Strony mają 277 propsów `sx` w 44 plikach.
- 83 miejsca w 28 plikach ustawiają kolor, tło albo kolor ramki w `sx`, np.
  `backgroundColor: 'background.paper'` i `borderColor: 'divider'` w `CheckoutPage.tsx`.
- 13 literałów kolorów (`hsl()`, `#fff`) w 7 plikach poza motywem. Przykłady: gradienty
  w `SignInPage.tsx` i `StorefrontHome.tsx`, tło w `theme/dashboard/charts.ts`.
- 8 ramek `1px solid` jest ustawionych ręcznie w 5 plikach.

### Założenie

- **White:** białe tło, czarny tekst, czarny kolor główny (przyciski, linki, zaznaczenie).
- **Black:** czarne tło, biały tekst, biały kolor główny.
- Kolory statusów (sukces, ostrzeżenie, błąd) zostają kolorowe, ale stonowane. Sama
  czerń i biel nie odróżnią „opłacone” od „anulowane” dla każdego użytkownika (WCAG 1.4.1).
- Kolor marki sklepu (`primary_color`) dalej zastępuje kolor główny w sklepie, w obu
  motywach.

### Projekt

1. **Tokeny w jednym pliku** (`frontend/src/theme/tokens.ts`). Skala neutralna (od bieli
   do czerni), kolory statusów, promienie, cienie. Rebranding szablonu to zmiana tego
   jednego pliku.
2. **Tokeny semantyczne w palecie.** Rozszerzenie typów MUI o nazwy według roli, np.
   `background.subtle`, `border.default`, `border.strong`, `surface.raised`. Strony
   używają roli („panel boczny”), a nie konkretnego koloru.
3. **Dwa schematy kolorów MUI** (`light` = White, `dark` = Black) w trybie zmiennych CSS.
   Obecny `ThemeSwitcher` (`useColorScheme`) dalej działa. W menu: „Biały”, „Czarny”,
   „Systemowy”.
4. **Wygląd komponentów w motywie.** `styleOverrides` i warianty w
   `frontend/src/theme/components/`. Nowe warianty zastępują powtarzane `sx`, np.
   `<Paper variant="panel">`, `<Card variant="summary">`, `<Chip variant="status">`.
5. **Małe komponenty układu** dla powtarzanych układów: `SidePanel`, `PageSection`,
   `SummaryCard`, `StatusChip` (mapowanie statusu zamówienia na kolor w jednym miejscu).
6. **Usunięcie literałów kolorów** z `SignInPage`, `StorefrontHome` i `charts.ts`.
   Gradienty i kolory wykresów stają się tokenami.
7. **Branding sklepu** (`storefront/branding.ts`): kolor sklepu dostaje wariant dla obu
   schematów i kontrolę kontrastu w każdym z nich.
8. **Strażnik w CI:** `npm run theme:check`.
   - Błąd przy literale koloru poza `src/theme/`.
   - Limit użyć kolorów palety w `sx`, który maleje do zera, tak jak limit ostrzeżeń Oxlint.
9. **Testy:**
   - Vitest: kontrast tekstu do tła co najmniej 4,5:1 (WCAG AA) w obu schematach,
     także dla przycisku głównego.
   - Playwright: zrzuty kluczowych stron (pulpit, zamówienie, sklep, checkout) w obu
     schematach.
10. **Dokumentacja:** nowy przewodnik `docs/guides/theming.md` (zmiana tokenów, nowy
    schemat, wariant komponentu). Aktualizacja przewodnika o rebrandingu i zrzutów
    ekranu w README.

### Przykład (zaznaczony fragment `CheckoutPage.tsx`)

Teraz strona sama ustawia kolory:

```tsx
<Grid size={{ xs: 12, md: 5, lg: 4 }} sx={{
  display: { xs: 'none', md: 'flex' }, flexDirection: 'column',
  backgroundColor: 'background.paper',
  borderRight: { md: '1px solid' }, borderColor: { md: 'divider' },
  pt: 6, px: 6, gap: 4,
}}>
```

Po zmianie strona podaje tylko rolę elementu:

```tsx
<SidePanel size={{ xs: 12, md: 5, lg: 4 }}>
```

`SidePanel` jest w `theme/components/layout.tsx` i bierze tło oraz ramkę z tokenów
(`surface.subtle`, `border.default`). Zmiana motywu zmienia wszystkie panele naraz.

### Kryterium ukończenia

- Brak literałów kolorów poza `src/theme/`. `theme:check` działa w CI.
- Liczba kolorów w `sx` spada do zera albo do udokumentowanych wyjątków.
- Oba motywy przechodzą test kontrastu i przegląd zrzutów.
- `just check` i `just e2e` są zielone.

## U2 — rozbudowa serwera

| # | Ulepszenie | Po co | Core/Pro | Rozmiar |
|---|---|---|---|---|
| U2.1 | **Obrazy kontenerów w CI** (GHCR), tagi wersji, skan Trivy, SBOM — **ukończony 29.11.2026** (Core i Pro) | Serwer pobiera gotowe obrazy i nie buduje ich sam. To mniej RAM na VPS i powtarzalne wdrożenia. | Core (CI), Pro (wdrożenie) | M |
| U2.2 | **Proces wydań:** tagi semver, GitHub Releases z CHANGELOG — **ukończony 28.11.2026** | Kupujący wie, którą wersję ma i co się zmieniło | Core | S |
| U2.3 | **Raportowanie błędów** zgodne z Sentry (włączane przez DSN, np. GlitchTip) — **ukończony 29.11.2026** (Core i Pro) | Błędy produkcji są widoczne bez czytania logów | Core (hak), Pro (konfiguracja) | S |
| U2.4 | **Metryki i pulpity:** Prometheus (Django, Celery, RabbitMQ, PostgreSQL), Grafana, alerty — **ukończony 03.12.2026** (U2.4a Core, U2.4b Pro) | Opóźnienie outboxa, kolejka dead letter i błędy płatności są widoczne od razu | Pro | M |
| U2.5 | **OpenTelemetry:** śledzenie żądania od API przez outbox do workera — **ukończony 02.12.2026** | Diagnoza wolnych żądań i zadań | Core | M |
| U2.6 | **Kopie poza serwerem:** `pg_dump` i pliki do S3, szyfrowanie, retencja, comiesięczny test odtworzenia — **ukończony 30.11.2026** | Kopia przetrwa utratę serwera | Pro | M |
| U2.7 | **Miniatury obrazów** (WebP/AVIF, kilka rozmiarów) generowane w workerze — **ukończony 28.11.2026** (WebP) | Szybszy sklep, mniej transferu | Core | M |
| U2.8 | **Cache katalogu** w Valkey, unieważniany przez zdarzenia outboxa, ETag w API sklepu | Mniej zapytań do bazy przy ruchu w sklepie | Core | M |
| U2.9 | **Lepsze wyszukiwanie:** `pg_trgm` (literówki) i ranking wyników | Klient znajduje produkt mimo błędu w nazwie | Core | S |
| U2.10 | **API dla integracji:** klucze API organizacji z zakresami uprawnień — **ukończony 30.11.2026** | Sprzedawca łączy sklep z ERP lub hurtownią | Core | M |
| U2.11 | **Webhooki wychodzące:** podpisane, z ponawianiem i historią dostarczeń (z Roadmap v2) — **ukończony 30.11.2026** | Zewnętrzne systemy dostają zdarzenia zamówień | Core | M |
| U2.12 | **Dziennik aktywności organizacji** (kto, co, kiedy zmienił) — **ukończony 30.11.2026** | Audyt i wsparcie | Core | M |
| U2.13 | **RODO:** eksport i usunięcie danych klienta, okresy przechowywania — **ukończony 30.11.2026** (U2.13a panel, U2.13b konto kupującego) | Obowiązki administratora danych | Core | M |
| U2.14 | **2FA i passkeys** wymagane przez organizację (polityka w Keycloak) | Ochrona kont sprzedawców | Core | S |
| U2.15 | **E-maile HTML** z brandingiem sklepu, w języku sklepu (PL/EN) | Profesjonalny wygląd powiadomień | Core | M |
| U2.16 | **Kubernetes:** chart Helm (aplikacja, Caddy z TLS, opcjonalnie usługi danych w klastrze), obraz `kramio-web`, test w kind w CI — **U2.16a (Core) 03.12.2026**, U2.16b (wartości i dodatki Pro) w następnym kroku | Wdrożenie jednym poleceniem w dowolnym klastrze; usługi zarządzane zamiast własnych | Core (chart), Pro (wartości) | L |

**Wynik U2.16a — chart Helm w Core (03.12.2026):**

- Decyzje (03.12.2026): chart w Core i wartości w Pro; Helm; usługi danych zewnętrzne
  albo opcjonalnie w klastrze; Caddy jako brama w klastrze (zostaje on-demand TLS dla
  domen sklepów); test lokalny i w CI w kind.
- Nowy obraz `kramio-web` (`deploy/web`): Caddy i zbudowany frontend, użytkownik 10001.
  Adresy backendu i Keycloak przychodzą ze zmiennych, więc ten sam Caddyfile działa
  w Compose i w Kubernetes. Binarka Caddy nie ma już file capability: kontener bez
  uprawnień jej nie uruchamia. Porty 80 i 443 otwiera sysctl poda.
- Chart `deploy/helm/kramio`: backend, worker, beat, Job migracji na każdą rewizję
  (pody aplikacji czekają na `migrate --check`), Caddy, opcjonalnie PostgreSQL,
  RabbitMQ, Valkey, RustFS, Keycloak (oba realmy) i Mailpit. Każdy pod spełnia poziom
  Pod Security „restricted”. NetworkPolicy otwiera tylko Caddy. Są też PDB, opcjonalne
  HPA, `values.schema.json` i `helm test`.
- Sprawdzenie lokalne w kind (Kubernetes 1.37, przestrzeń z wymuszonym „restricted”):
  wszystkie pody działają, `helm test` przechodzi, pełne logowanie do panelu (Keycloak →
  callback → sesja) działa przez Caddy. Na WSL2 kindnet nie wymusza NetworkPolicy
  (brak części nftables w jądrze), więc ta część testu działa tylko w CI.
- `just helm-check`, `just kind-up`; workflow **Helm chart**; obraz web i chart OCI
  w GHCR po tagu wydania; skrypt wydań sprawdza wersję chartu.

**Wynik U2.4b — monitoring we wdrożeniu Pro (03.12.2026):**

- Profil `monitoring` w `compose.prod.yaml` (Kramio-pro PR #19): Prometheus, Grafana
  z pulpitem **Kramio** (18 paneli), Alertmanager (alerty e-mailem przez SMTP aplikacji)
  i eksporter PostgreSQL. Konsole tylko na `127.0.0.1` (tunel SSH).
- Prometheus czyta `/api/metrics/` backendu (token), metryki HTTP Caddy (wewnętrzny port
  2020) i wtyczkę RabbitMQ. Strona panelu odpowiada 404 dla `/api/metrics`.
- Dziewięć alertów z testami jednostkowymi (`promtool test rules`) i nowy workflow CI,
  który sprawdza plik Compose, Caddyfile, reguły, Alertmanagera i pulpit.
- Poprawka CI obrazów: warstwa `apk upgrade` buduje się od nowa każdego dnia
  (`PACKAGES_REFRESHED`), więc skan Trivy nie widzi starych pakietów z cache.

**Wynik U2.4a — endpoint metryk w Core (03.12.2026):**

- Decyzje właściciela: metryki aplikacji z endpointu w Core, metryki infrastruktury
  z eksporterów w Pro; alerty przez Alertmanager na e-mail; monitoring w profilu
  `monitoring`, dostęp przez tunel SSH.
- `GET /api/metrics/` (`prometheus-client`, Apache-2.0) z tokenem `METRICS_TOKEN`
  (co najmniej 32 znaki, porównanie w stałym czasie; bez tokenu 404). Wartości liczone
  z bazy przy każdym odczycie, więc gunicorn nie potrzebuje trybu wieloprocesowego.
- Metryki: zaległość i wiek outboksu, dostarczenia nieudane po wszystkich próbach (dead
  letter) i czekające na ponowienie, nieudane płatności i zwroty, płatności w toku,
  zamówienia według źródła, nieudane webhooki i wyłączone endpointy. Bez etykiet
  organizacji. Metryki HTTP dają Caddy, kolejki RabbitMQ.
- Nginx w Core odpowiada 404 dla `/api/metrics/`; śledzenie pomija odczyty metryk.
- Testy: 5 (dostęp tokenem, wartości z danych, brak danych organizacji; 6/6 mutacji wykrytych).

**Wynik U2.5 — OpenTelemetry (02.12.2026):**

- Decyzje właściciela: śledzenie backendu (Django, Celery, PostgreSQL, Valkey,
  wychodzące HTTP); handler zdarzenia w workerze w tym samym trace co żądanie API;
  eksport OTLP tylko przy ustawionym `OTEL_EXPORTER_OTLP_ENDPOINT`, lokalnie Jaeger
  w profilu `tools`; `trace_id` w logach.
- `backend/apps/observability/tracing.py`: dostawca spanów, eksporter OTLP/HTTP,
  instrumentacje; start w każdym procesie, który pracuje (WSGI, ASGI, `manage.py`, proces
  workera Celery po forku, Beat). Standardowe zmienne `OTEL_*` (próbkowanie, nagłówki,
  nazwa usługi).
- Outbox: nowe pole `OutboxEvent.trace_context` (W3C `traceparent`); handler działa
  w spanie `outbox <zdarzenie> <handler>`, dziecku spanu żądania, z linkiem do zadania
  Celery. Spany serwera mają `kramio.request_id`; logi JSON mają `trace_id` i `span_id`.
- Bez danych osobowych w spanach: adresy bez query string (kod logowania), SQL
  z placeholderami bez wartości, komendy Valkey oczyszczone.
- Zależności: OpenTelemetry 1.45 i instrumentacje 0.66 (Apache-2.0). Przegląd licencji
  uzupełniony też o `@axe-core/playwright` (MPL-2.0, tylko testy, z U3.20) i Jaeger.
- Sprawdzenie ręczne: trace z jednorazowego kontenera trafił przez OTLP do Jaegera; span
  handlera outboksu jest dzieckiem spanu żądania.
- Wdrożenie stopniowe: kolumna `trace_context` dopuszcza NULL. E2E pokazało, że worker
  z poprzednią wersją kodu nie mógł zapisać zdarzenia do kolumny NOT NULL bez wartości
  domyślnej w bazie; test sprawdza obsługę takiego zdarzenia.
- Testy: 7 dla śledzenia (8/9 mutacji wykrytych; jedna nie zmienia zachowania: podwójne
  sprawdzenie endpointu w `init_for`).

**Wynik U3.11 — opinie o produktach (02.12.2026):**

- Decyzje właściciela: opinię pisze tylko kupujący z kontem i z wysłanym lub zakończonym
  zamówieniem produktu (jedna na produkt, odrzuconą można poprawić); moderacja przed
  publikacją; ocena 1–5, tytuł, treść i publiczna odpowiedź sklepu; średnia na stronie
  produktu, na karcie produktu i w SEO.
- Aplikacja `backend/apps/reviews`: model `Review`, API sklepu (lista opublikowanych opinii
  z rozkładem ocen i częścią dla zalogowanego kupującego; wysyłanie z limitem zapytań) i
  panelu (lista, publikacja lub odrzucenie z powodem, odpowiedź). Zdarzenie
  `review.submitted` i powiadomienie dla ról katalogu.
- Dane produktu w sklepie mają `rating`; publikacja, odrzucenie i odpowiedź czyszczą cache
  katalogu. JSON-LD produktu ma `AggregateRating`.
- Dane osobowe: opinie są w eksporcie danych kupującego i znikają z kontem.
- Panel: Katalog → Opinie (zakładki według statusu, akcje w tabeli). Sklep: sekcja opinii
  na stronie produktu i gwiazdki na karcie; nowy element motywu `ReplyBox`.
- **Do sprawdzenia przez prawnika:** informacja o weryfikacji opinii wymagana przez
  dyrektywę Omnibus (w Polsce ustawa o przeciwdziałaniu nieuczciwym praktykom rynkowym).
- Testy: 13 w backendzie (13/13 mutacji wykrytych) i wpisy w teście izolacji (z opinią w danych obu organizacji);
  E2E: kupujący z kontem kupuje i otrzymuje produkt → pisze opinię → sprzedawca publikuje
  i odpowiada → opinia, średnia i odpowiedź w sklepie. Zrzuty karty produktu odnowione.

**Wynik U3.6 — realizacja z wielu magazynów i wygasanie rezerwacji (02.12.2026):**

- Decyzje właściciela: najpierw jeden magazyn z całym zamówieniem, a gdy go nie ma,
  podział pozycji według priorytetu; flaga „sprzedaje” dla magazynu; zamówienia z panelu
  wygasają po okresie organizacji (domyślnie 14 dni, 0 wyłącza) z powiadomieniem.
- Model: `Warehouse.priority`, `Warehouse.sellable`, nowy `OrderAllocation` (zamówienie ×
  magazyn × wariant × ilość), `Organization.panel_order_expiry_days`. Migracja danych
  tworzy przydziały dla zamówień zarezerwowanych wcześniej w jednym magazynie.
- Rezerwacja, wydanie i anulowanie działają na przydziałach. Zamówienie pokazuje listę
  kompletacji według magazynu; `allocations` w API i w zdarzeniu `order.status_changed`.
- Dostępność w sklepie liczy tylko magazyny, które sprzedają (wcześniej sklep mógł
  pokazać „dostępny”, gdy towar leżał w kilku magazynach, a zamówienie się nie udawało).
- Wygasanie: zadanie `orders.expire_panel_orders` co godzinę; zdarzenie `order.expired`
  ze źródłem; powiadomienie dla ról zamówień (bez e-maila do kupującego). Poprawka:
  wygasanie zamówień ze sklepu sprawdzało tylko 500 najstarszych otwartych zamówień.
- Panel: magazyny z priorytetem i przełącznikiem „Sprzedaje” (dodawanie i edycja),
  Organizacja → Zamówienia: okres rezerwacji.
- Testy: 17 w backendzie plus test wygasania płatności (14/14 mutacji wykrytych), wpisy w teście izolacji; E2E:
  magazyn zwrotów bez sprzedaży → zamówienie 4 sztuk dzieli się 2 + 2 → lista kompletacji
  → ustawienie okresu rezerwacji.

**Wynik U3.20 i U3.21 — testy dostępności i testy wizualne (02.12.2026):**

- Decyzje właściciela: axe na kluczowych stronach panelu i sklepu w obu motywach, każde
  naruszenie WCAG 2.1 A/AA to błąd (wyjątki tylko opisane w teście); zrzuty historii
  Storybook w obu motywach w oficjalnym obrazie Playwright (Linux), lokalnie i w CI.
- U3.20: `e2e/accessibility.spec.ts` (`@axe-core/playwright`): panel (pulpit, zamówienia,
  zamówienie, produkty, produkt, ustawienia sklepu, raporty, organizacja) i sklep (strona
  główna, produkt, koszyk, checkout). Test znalazł i naprawiliśmy 3 problemy: tytuł strony
  panelu nie był nagłówkiem `h1`; plakietka dzwonka psuła nazwę przycisku; link obrazu
  w karcie produktu nie miał nazwy (teraz ukryty, bo nazwa produktu jest linkiem).
- U3.21: `visual/stories.spec.ts`: 16 historii × 2 motywy = 32 wzorce w
  `visual/__screenshots__`. `just visual` i `just visual-update` w obrazie
  `mcr.microsoft.com/playwright`; nowe zadanie CI „Visual” z raportem różnic jako
  artefaktem i kontrolą zgodności tagu obrazu z wersją `@playwright/test`.
- Sprawdzenie testów: cofnięcie poprawki dzwonka daje błąd axe; zmiana koloru `success`
  w motywie Black daje 8 różnych zrzutów.
- Ręczne sprawdzenia (klawiatura, czytnik ekranu, powiększenie) opisuje
  `docs/guides/accessibility-and-visual-tests.md`.

**Wynik U3.18 — raporty sprzedaży (02.12.2026):**

- Decyzje właściciela: sprzedaż liczona jak na Przeglądzie (bez szkiców i anulowanych,
  data złożenia zamówienia), udane zwroty w osobnej kolumnie; trzy widoki (okres, produkt,
  kanał płatności) z netto, VAT i brutto; raporty dla właściciela, admina, managera
  i księgowego; zakres dat do 366 dni ze skrótami; CSV liczony od razu.
- Aplikacja `backend/apps/reports` (bez modeli): `GET /api/v1/reports/sales/periods|products|payments/`
  i `GET /api/v1/reports/sales/export/` (CSV z U3.13: separator, ochrona przed formułami).
  Nowe uprawnienie `view_reports` sprawdzane także przy odczycie. Dni w strefie czasowej
  sklepu; puste okresy z zerami; kanał = dostawca, który przyjął płatność, a dla
  nieopłaconego zamówienia ostatnia próba.
- Poprawka: zamówienie z panelu zapisuje VAT jak checkout (stawka produktu lub sklepu,
  rozbicie na stawki). Wcześniej faktura i raport pokazywały dla niego VAT 0. Starsze
  zamówienia z panelu zostają bez rozbicia.
- Panel: strona Sprzedaż → Raporty (także w Ctrl+K): okres, grupowanie, sumy, tabela
  i eksport CSV dla każdej zakładki.
- **Do sprawdzenia przez księgowego:** kwoty VAT w raporcie, przypisanie zwrotów do daty
  zamówienia (nie do daty zwrotu), VAT produktu liczony przed rabatem zamówienia.
- Testy: 11 w backendzie (11/11 mutacji wykrytych), wpisy w teście izolacji, Vitest dla zakresów dat; E2E:
  zamówienie z panelu → sumy netto, VAT i brutto → zakładki produktów i płatności →
  plik CSV.

**Wynik U3.17 — lista startowa (02.12.2026):**

- Decyzje właściciela: rozszerzony zestaw 6 kroków (sklep aktywny, produkt do kupienia,
  metoda płatności, własne metody dostawy, link do regulaminu, pierwsze zamówienie);
  karta na Przeglądzie, która znika po wykonaniu wszystkich kroków, a właściciel lub
  admin może ją ukryć wcześniej; stan kroków liczony z danych wybranego sklepu.
- Aplikacja `backend/apps/onboarding`: `GET /api/v1/onboarding/?store_id=` i
  `POST /api/v1/onboarding/dismiss/` (pole `Organization.onboarding_dismissed_at`, wpis w
  dzienniku aktywności). Dane przykładowe nowego sklepu (konto `PL00 0000 ...`, kurier i
  paczkomat z ceną domyślną) oraz bramka testowa (nowy atrybut dostawcy `test_only`) nie
  zaliczają kroku. Sklep tylko z produktami cyfrowymi pomija krok dostawy.
- Panel: karta „Pierwsze kroki” z paskiem postępu, wskazówką i przyciskiem do strony,
  na której wykonuje się krok.
- Testy: 16 w backendzie i wpisy w teście izolacji; E2E: nowy sklep → link do metod
  dostawy → link do regulaminu zalicza krok → „Ukryj” ukrywa kartę po przeładowaniu.

**Wynik U3.16 — centrum powiadomień (01.12.2026):**

- Decyzje właściciela: zestaw podstawowy (nowe zamówienie ze sklepu, nieudana płatność,
  płatność do decyzji, zwrot, niski stan, wyłączony endpoint webhooków); odbiorcy według
  roli; próg niskiego stanu w organizacji, domyślnie 5 (0 wyłącza).
- Aplikacja `backend/apps/notifications`: wiersz na odbiorcę z własnym stanem
  „przeczytane”, bez kluczy API i zawieszonych członków; powtórzone zdarzenie nic nie
  dodaje (unikalne `event_id` i użytkownik). Nowe zdarzenie `stock.low` z sygnałów
  modelu stanu: raz przy spadku do progu, ponownie dopiero po wzroście ponad próg.
  Usuwanie po 90 dniach (`notifications.purge`); poza dziennikiem aktywności.
- Panel: dzwonek z licznikiem w nagłówku (odświeżanie co minutę), lista z linkami do
  zamówienia, magazynu lub organizacji, „Oznacz wszystkie jako przeczytane”;
  Organizacja → Powiadomienia: próg niskiego stanu.
- Testy: 9 w backendzie (6/6 mutacji wykrytych) i wpisy w teście izolacji (oznaczanie jako przeczytane to dane
  członka); E2E: korekta stanu do 3 sztuk → powiadomienie od workera → przejście do
  magazynu i licznik 0.

**Wynik U3.14b — zapisane filtry list (01.12.2026):**

- Model `SavedFilter` (organizacja, autor, lista, nazwa, filtry, udostępnienie); nazwa
  unikalna dla autora i listy (409). Zapisywane są tylko klucze filtrów danej listy
  (zamówienia: status, status płatności, wyszukiwanie; produkty i klienci:
  wyszukiwanie), z kontrolą wartości statusów.
- Każdy członek, także przeglądający, zapisuje własne filtry; właściciel i admin mogą
  udostępnić filtr zespołowi. Zmienia go tylko autor; właściciel i admin mogą usunąć
  cudzy udostępniony. Prywatne filtry innych są niewidoczne (404).
- Test izolacji: nowa flaga `personal` dla danych członka (przeglądający może zapisywać
  własne filtry, ale nigdy cudzych); filtr w danych obu organizacji.
- Panel: przycisk „Zapisane filtry” na listach zamówień, produktów i klientów (zastosuj,
  zapisz bieżące, usuń, oznaczenie „Zespół”).
- Testy: 8 w backendzie, 6/6 mutacji wykrytych; E2E: zapis filtra statusu zamówień z udostępnieniem,
  zastosowanie i usunięcie. U3.14 jest ukończony.

**Wynik U3.14a — akcje masowe (01.12.2026):**

- Decyzje właściciela: produkty (status, ceny) i zamówienia (status); każdy element
  osobno z raportem pominiętych; zapisane filtry w bazie dla użytkownika (U3.14b,
  osobny PR).
- Endpointy `POST /api/v1/products/bulk/status/`, `/products/bulk/prices/` (procent od
  -90 do 1000 z zaokrągleniem do 0,01 albo jedna kwota; wszystkie aktywne warianty
  w walucie sklepu) i `/orders/bulk/status/` (`change_status` z blokadą wiersza, osobna
  transakcja na zamówienie). Do 200 ID; przywrócenie z archiwum sprawdza limit planu.
  Odpowiedź: liczba zmienionych, pominięte z powodem, liczba nieznalezionych (bez ID,
  aby nic nie wyciekło do innej organizacji, co wykrył test izolacji).
- Panel: pola wyboru na listach produktów i zamówień, pasek „Zaznaczono N” z akcjami,
  okno zmiany cen i okno wyniku z powodami.
- Testy: 11 w backendzie (status, limit planu, inne organizacje, limity i role, procent
  z zaokrągleniem, ustawienie kwoty, brak ceny lub wariantów, zakresy, zamówienia
  z niedozwolonym przejściem, zaokrąglanie połówek w górę, zamówienia innej organizacji);
  test izolacji z ID organizacji B; 5/6 mutacji wykrytych (`set_rollback` po błędzie
  reguły to zabezpieczenie jak w endpoincie jednego zamówienia: reguły sprawdzają
  wszystko przed zapisem, więc mutacji nie da się zaobserwować); E2E: aktywacja dwóch
  produktów i podwyżka cen o 10%.

**Wynik U3.15 — wyszukiwarka globalna Ctrl+K (01.12.2026):**

- Decyzje właściciela: dane (zamówienia, produkty, klienci) i skróty do stron menu; jeden
  nowy endpoint zamiast trzech list.
- `GET /api/v1/search/?q=` (`backend/apps/search`): po 5 lekkich wyników na typ, zawsze
  w wybranej organizacji; produkty z wyszukiwaniem U2.9 (bez zarchiwizowanych), zamówienia
  po początku numeru, e-mailu i nazwisku klienta (wspólna funkcja `order_search`
  z listą zamówień), klienci po e-mailu, telefonie i imieniu lub nazwisku bez polskich
  znaków. Kwoty jako tekst.
- Panel: okno otwierane Ctrl+K / ⌘K lub przyciskiem w nagłówku; strony menu filtrowane
  w przeglądarce, wyniki z opóźnieniem 200 ms; strzałki, Enter, Esc; `Autocomplete` z MUI
  (dostępny combobox i lista) z listą wyników w oknie zamiast nad stroną.
- Testy: 6 w backendzie i wpis w teście izolacji; 5/5 mutacji wykrytych (po dopisaniu
  sprawdzenia zarchiwizowanych produktów); Vitest dla normalizacji tekstu; E2E: Ctrl+K,
  produkt z literówką, strona „Magazyn” z klawiatury.

**Wynik U2.8 — cache katalogu (01.12.2026):**

- Decyzje właściciela: unieważnianie sygnałami modeli i `on_commit` zamiast zdarzeń
  outboxa (zmiany katalogu nie zapisują zdarzeń, a przychodzą z wielu miejsc); TTL
  5 minut; zmiana stanu magazynowego unieważnia od razu.
- `backend/apps/catalog/cache.py`: wersja katalogu organizacji w Valkey, podnoszona od
  razu i po zatwierdzeniu transakcji przy każdym zapisie lub usunięciu produktu,
  wariantu, ceny, zdjęcia, kategorii, atrybutu i jego wartości, magazynu, stanu
  i sklepu. Sklep i organizacja są sprawdzane przy każdym żądaniu poza cache, więc
  nieaktywny sklep lub zawieszona organizacja znika od razu. Utracony klucz wersji startuje od zegara, więc wersja nigdy się nie
  cofa. Zmiana nazw wartości atrybutów (`update()`) unieważnia jawnie.
- Lista produktów (każde zapytanie osobno), strona produktu, kategorie i dane sklepu:
  odpowiedź z cache po jednym zapytaniu do bazy (sklep), `ETag` i `Cache-Control:
  public, no-cache`, `If-None-Match` daje 304 (także słaby ETag po gzip). Błędy nie są
  zapisywane. Nagłówek `X-Catalog-Cache: hit|miss`.
- Testy: 12 nowych w backendzie (trafienie z 1 zapytaniem, 304, zmiany nazwy, ceny
  i stanu, kategorie, dane sklepu, archiwizacja i zawieszenie organizacji, osobne wpisy
  dla zapytań i organizacji, błędy, drugie podniesienie po commit, utracona wersja,
  wartości atrybutów); 6/6 mutacji wykrytych (obserwowanie organizacji usunięte jako
  zbędne po teście mutacyjnym).

**Wynik U2.9 — lepsze wyszukiwanie (01.12.2026):**

- Decyzje właściciela: to samo wyszukiwanie w sklepie i na liście produktów w panelu;
  w sklepie trafność przy wyszukiwaniu i wybór sortowania.
- `backend/apps/catalog/search.py`: `unaccent` i `lower` po obu stronach (polskie znaki
  i wielkość liter bez znaczenia), podobieństwo słów z `pg_trgm` (próg 0,45, od 4 znaków)
  dla literówek, ranking: dokładne SKU, nazwa równa zapytaniu, zaczynająca się od niego,
  zawierająca je, potem najbardziej podobne nazwy, na końcu trafienie tylko w opisie.
  Panel szuka też po fragmencie sluga.
- Sklep: lista „Sortuj” (najtrafniejsze, nazwa, cena rosnąco i malejąco, najnowsze),
  parametr `sort` w API (inna wartość: 400); cena to najniższa cena aktywnych wariantów
  w walucie sklepu, produkty bez ceny na końcu.
- Migracja `catalog.0009` tworzy rozszerzenia `pg_trgm` i `unaccent` (zaufane od
  PostgreSQL 13, wystarczą uprawnienia właściciela bazy). Bez indeksu trigramowego:
  wyszukiwanie działa w obrębie jednego sklepu lub organizacji.
- Testy: 9 nowych w backendzie (literówki, polskie znaki, ranking, SKU, krótkie
  zapytania, sortowanie, panel; 5/5 mutacji wykrytych), poprawiony 1 istniejący (fragment
  SKU); E2E: literówka,
  „zolta” i sortowanie po cenie w sklepie.

**Wynik U2.15 — e-maile HTML z brandingiem sklepu (01.12.2026):**

- Decyzje właściciela: HTML dla e-maili do kupujących (branding i język sklepu) oraz do
  sprzedawców (branding produktu, `PANEL_EMAIL_LANGUAGE`, domyślnie angielski); teksty
  PL/EN w słowniku w Pythonie, jak etykiety faktur; stopka z danymi sprzedawcy
  z ustawień faktur i podgląd w panelu.
- Aplikacja `backend/apps/emails`: bloki treści (akapit, uwaga, pozycje, dane, przycisk),
  z których powstaje część HTML (tabele i style inline, tryb ciemny przez
  `prefers-color-scheme`) i część tekstowa. Nadawca ma nazwę sklepu, przycisk ma kolor
  sklepu i tekst o większym kontraście (czarny lub biały). Kwoty i daty w formacie języka.
- 11 e-maili przeniesionych do nowego układu (9 do kupujących, 2 do sprzedawców);
  potwierdzenie zamówienia ma teraz przycisk do strony zamówienia.
- Ustawienia sklepu → E-maile: podgląd potwierdzenia z przykładowym zamówieniem (waluta,
  stawka VAT, dane przelewu, okres zwrotu i sprzedawca sklepu), w wersji jasnej
  i ciemnej, w ramce `sandbox`.
- Bezpieczeństwo: szablon zawsze escapuje wartości, przyciski tylko do `http(s)`, kolor
  tylko `#RRGGBB`.
- Testy: 15 nowych w backendzie (te same klucze i parametry w obu językach, escapowanie,
  nadawca, kontrast, linki, załączniki, podgląd); istniejące testy e-maili sprawdzają
  teraz polskie teksty (sklepy testowe mają `pl-PL`). Teksty o prawie odstąpienia
  i produktach cyfrowych wymagają sprawdzenia przez prawnika.

**Wynik U2.14 — weryfikacja dwuetapowa wymagana przez organizację (30.11.2026):**

- Decyzje właściciela: aplikacja OTP oraz klucz bezpieczeństwa lub passkey (WebAuthn);
  członek bez drugiego etapu widzi stronę konfiguracji zamiast panelu; zasadę zmienia
  właściciel i admin.
- Keycloak: przepływ logowania `kramio browser` (hasło, potem drugi etap, gdy użytkownik
  go ma) z referencjami `amr` (`pwd`, `otp`, `hwk`) i mapper `amr` w kliencie panelu.
  Import JSON i skrypt `enable-two-factor.sh` (dla istniejących realmów) dają ten sam
  przepływ; sprawdzone na tymczasowych realmach, skrypt można uruchomić ponownie.
- Django czyta `amr` ze zweryfikowanego ID tokenu w sesji. `current_tenant()` i endpointy
  członków zwracają 403 `two_factor_required`, gdy organizacja wymaga drugiego etapu,
  a sesja go nie użyła. Klucze API nie podlegają zasadzie.
- Organizacja → Bezpieczeństwo: stan sesji, konfiguracja drugiego etapu, przełącznik
  zasady (włączenie tylko z sesji z drugim etapem; wpis w dzienniku aktywności). Strona
  blokady z przyciskami: aplikacja, klucz lub passkey, ponowne logowanie.
- Testy: 19 w backendzie i niezmiennik w teście izolacji (każdy endpoint panelu zwraca
  403 bez drugiego etapu); 7/7 zabezpieczeń sprawdzonych mutacjami. E2E z prawdziwym
  Keycloak: właściciel konfiguruje OTP (kod TOTP liczony w teście), loguje się ponownie
  i włącza zasadę; zaproszony członek widzi blokadę, rejestruje passkey (wirtualny
  uwierzytelniacz Chromium) i po ponownym logowaniu wchodzi do panelu.
- Ograniczenia: logowanie przez Google lub Microsoft nie spełnia zasady; brak kodów
  odzyskiwania (administrator Keycloak usuwa utracony drugi etap).

**Wynik U2.13b — dane z konta kupującego (30.11.2026):**

- Strona konta w sklepie: „Pobierz moje dane” (konto, adresy i zamówienia w danym
  sklepie) i „Usuń moje konto”. Kramio od razu usuwa konto (adresy we wszystkich
  sklepach, koszyk) i wylogowuje; zamówienia zostają w sklepach. Keycloak prosi o hasło
  i potwierdzenie, potem usuwa dane logowania (akcja `delete_account` uruchamiana z
  aplikacji, bez uprawnień administratora w aplikacji).
- Realm kupujących: włączona akcja „Delete Account” i rola `delete-account` w rolach
  domyślnych; import sprawdzony na tymczasowym realmie; dla istniejących realmów dwa
  polecenia `kcadm` w przewodniku. Pro: ten sam plik realmu we wdrożeniu (osobny PR).
- Testy: 7 w backendzie (zabezpieczenia sprawdzone mutacjami: `state` przepływu
  usuwania, zakres eksportu do sklepu, wylogowanie po usunięciu, przepływ usuwania nigdy
  nie loguje), test e2e z prawdziwym Keycloak (logowanie → pobranie danych → usunięcie
  → ponowne hasło → użytkownik usunięty w realmie).

**Wynik U2.13a — RODO w panelu (30.11.2026):**

- Decyzje właściciela: anonimizacja zamiast usuwania (zamówienia i faktury zostają);
  eksport i usuwanie w panelu oraz z konta kupującego (dwa kroki: U2.13a panel, U2.13b
  konto kupującego); automatyczne usuwanie nieaktywnych klientów jako ustawienie
  organizacji, domyślnie wyłączone.
- Aplikacja `backend/apps/privacy`: eksport JSON wszystkiego, co organizacja ma o kliencie
  (z wpisem w dzienniku), i anonimizacja w jednej transakcji: dane kontaktowe zastąpione,
  adresy usunięte, migawki adresów w zamówieniach tylko z krajem, NIP i powiązanie z kontem
  kupującego usunięte, IP i przeglądarka pobrań, treści webhooków i wpisy dziennika
  wyczyszczone. Dziennik dostaje jeden wpis „dane usunięte” bez danych (automatyczne wpisy
  są wtedy wyłączone).
- Klientów z otwartymi zamówieniami nie można usunąć; potwierdzenie wymaga wpisania
  e-maila klienta; tylko właściciel i admin.
- Retencja: ustawienie „usuwaj nieaktywnych klientów po N miesiącach” (12–120 lub nigdy)
  i nocne zadanie; IP i przeglądarka pobrań cyfrowych 90 dni.
- Panel: przyciski na stronie klienta, zakładka „Prywatność” w organizacji.
- Testy: 10 w backendzie (zabezpieczenia sprawdzone mutacjami: otwarte zamówienia,
  potwierdzenie e-mailem, brak kopii w dzienniku, czyszczenie dziennika, webhooków,
  pobrań i migawek adresów, tenant, dostęp, wyłączone ustawienie), test izolacji z 3
  nowymi endpointami, test e2e (eksport → usunięcie z potwierdzeniem).
- Do weryfikacji przez specjalistę: okres przechowywania faktur i danych zamówień,
  podstawa prawna zachowania zamówień po anonimizacji, proces obsługi żądań klientów.

**Wynik U2.12 — dziennik aktywności (30.11.2026):**

- Decyzje właściciela: po integracjach zaufanie i zgodność (U2.12, potem U2.13); wpisy
  automatycznie ze zmian w panelu; retencja 365 dni (ustawiana); dostęp dla właściciela
  i admina.
- Aplikacja `backend/apps/activity`: `ActivityMiddleware` oznacza żądania zapisu do API
  panelu, a sygnały modeli zapisują `ActivityEntry` dla każdej zmiany danych organizacji
  (autor albo klucz API, akcja, obiekt, zmienione pola stara → nowa wartość, ID żądania).
  Wpis powstaje w tej samej transakcji co zmiana, więc wycofana zmiana nie zostawia wpisu.
- Sekrety, tokeny, skróty i hasła są maskowane; sklep, webhooki dostawców i zadania w tle
  nie są zmianami panelu. `QuerySet.update()` nie jest widoczne (opisane w przewodniku).
- Panel: zakładka „Aktywność” w organizacji z filtrami typu, akcji i wyszukiwaniem.
  Nocne zadanie usuwa wpisy starsze niż `ACTIVITY_RETENTION_DAYS`.
- Testy: 11 w backendzie (zabezpieczenia sprawdzone mutacjami: maskowanie, filtr
  organizacji, dostęp tylko właściciel/admin, tylko zmienione pola, nazwa klucza jako
  autor, tylko żądania zapisu do panelu), test izolacji z nowymi endpointami, test e2e
  (zmiana nazwy produktu → wpis w zakładce → filtr typu).
- Do U2.13: wpisy mogą zawierać dane osobowe klienta; usunięcie danych klienta (RODO)
  musi objąć też dziennik.

**Wynik U2.11 — webhooki wychodzące (30.11.2026):**

- Decyzje właściciela: istniejące zdarzenia biznesowe (zamówienia, płatności, przesyłki,
  faktury); koperta z aktualnym stanem obiektu; 8 prób w ciągu około doby, wyłączenie
  endpointu po 3 dobach błędów z e-mailem do właścicieli.
- Modele `WebhookEndpoint` (adres, zdarzenia, sekret, stan błędów) i `WebhookDelivery`
  (treść, status, próby z historią). Handler outboxa tworzy jedno dostarczenie na
  endpoint (unikalne, więc powtórzenie handlera nic nie dodaje); zadanie Celery wysyła je
  poza blokadą bazy; beat co minutę ponawia zaległe; dostarczenia są trzymane 30 dni.
- Podpis `Kramio-Signature: t=…,v1=HMAC-SHA256("t." + treść)`; sekret widoczny raz,
  z rotacją. Ochrona przed SSRF: tylko publiczne adresy https, sprawdzane przy każdej
  próbie, połączenie do sprawdzonego IP z weryfikacją TLS, bez przekierowań (lokalnie
  `WEBHOOKS_ALLOW_HTTP` i `WEBHOOKS_ALLOW_PRIVATE`).
- Panel: zakładka „Webhooki” w organizacji (tworzenie, zdarzenia, test, włączanie,
  rotacja sekretu, dostarczenia z ponowieniem). Klucze API nie mają dostępu.
- Testy: 13 w backendzie z prawdziwym lokalnym odbiorcą HTTP (zabezpieczenia sprawdzone
  mutacjami: adresy prywatne, tylko https, dane logowania w adresie, przekierowania,
  filtr organizacji i zdarzeń, jedno dostarczenie na endpoint, podpis ze znacznikiem
  czasu, wyłączanie, odbiorcy e-maila, limit prób), test izolacji z 7 nowymi
  endpointami i test e2e (endpoint → sekret → zdarzenie testowe → próba w historii).

**Wynik U2.10 — klucze API (30.11.2026):**

- Decyzje właściciela: po U3.13 integracje (U2.10, potem U2.11); klucz dostaje rolę
  (bez Owner i Admin) zamiast osobnych zakresów; dostęp do całego API panelu bez
  administracji; opcjonalna data wygaśnięcia.
- Aplikacja `backend/apps/integrations`: model `ApiKey` (nazwa, prefiks, skrót SHA-256,
  autor, wygaśnięcie, ostatnie użycie, unieważnienie). Klucz to techniczny członek
  organizacji (`User.is_service_account`), więc sprawdzanie ról, izolacja tenantów i pola
  „utworzył” działają bez zmian.
- `Authorization: Bearer kramio_…` (bez CSRF i sesji); zły klucz → 401, brak roli → 403.
  Klucz nie sięga do członków, zaproszeń, organizacji, kluczy, sesji, sklepu ani
  webhooków; moduły wyłączają klucze przez `api_key_access = False`.
- Panel: zakładka „Klucze API” w organizacji (tworzenie, klucz widoczny raz z
  kopiowaniem, unieważnianie, ostatnie użycie). Lista członków nie pokazuje kluczy, a ich
  roli nie można zmienić.
- Testy: 12 w backendzie (zabezpieczenia sprawdzone mutacjami: blokowane ścieżki,
  porównanie sekretu, unieważnienie, wygaśnięcie, status organizacji, brak roli Admin,
  zmiana roli przez listę członków, tenant z klucza), test izolacji z nowymi
  endpointami i test e2e (tworzenie → użycie bez ciasteczek → unieważnienie → 401).
- Do zrobienia w Pro: `api_key_access = False` dla rozliczeń i limit członków bez kont
  technicznych.

**Wynik U2.3 w Core (29.11.2026):**

- Decyzja właściciela: po U3.9 najpierw raportowanie błędów i kopie poza serwerem
  (U2.3, U2.6).
- `sentry-sdk` (MIT) z integracjami Django i Celery, włączany przez `SENTRY_DSN` (Sentry
  albo GlitchTip). Zdarzenia mają ID żądania, środowisko i wersję (`kramio@<wersja>`).
  Śledzenie wydajności domyślnie wyłączone (`SENTRY_TRACES_SAMPLE_RATE`).
- Dane osobowe i sekrety nie opuszczają serwera: ustawienia zbierania danych SDK
  (bez danych użytkownika, ciasteczek, treści żądań, parametrów adresu, zmiennych
  lokalnych, parametrów SQL; nagłówki tylko z listy dozwolonych), a potem `before_send`
  sprawdza każde zdarzenie jeszcze raz.
- Testy: filtr zdarzeń, brak raportowania bez DSN, pełna ścieżka z SDK (błąd w żądaniu
  Django bez ciasteczka, tokenu zamówienia i klucza z adresu).
- Pro: `SENTRY_DSN`, `SENTRY_ENVIRONMENT` i wersja `kramio@<KRAMIO_VERSION>` w kontenerach
  aplikacji (Kramio-pro PR #14).

**Wynik U2.6 — kopie poza serwerem (30.11.2026, Pro):**

- Zrzuty baz opuszczają serwer tylko zaszyfrowane `age` dla `BACKUP_AGE_RECIPIENT`; serwer
  ma tylko klucz publiczny. S3 bez klucza: kontener się nie uruchamia.
- Retencja poza serwerem (`BACKUP_S3_KEEP_DAYS`, 30 dni), kopia plików z bucketu (zdjęcia,
  produkty cyfrowe) do `<prefix>/files/` (szyfrowanie po stronie dostawcy: `BACKUP_S3_SSE`).
- `kramio-backup once` (kod wyjścia zgłasza błąd) i `restore-check` (profil `tools`,
  tymczasowy PostgreSQL bez sieci, co miesiąc przez cron na hoście).
- Naprawiony błąd: nieudany `pg_dump` zostawiał pusty zrzut, który wypierał dobre kopie z
  rotacji i trafiał do S3.
- Test integracyjny w izolowanej sieci Dockera (PostgreSQL 18.7, RustFS jako S3):
  szyfrowanie i odszyfrowanie, retencja, pliki, obsługa błędu, test odtworzenia.
  **Nie sprawdzono:** prawdziwego dostawcy S3.

**Wynik U2.7 (28.11.2026):**

- Każde zdjęcie produktu dostaje kopie WebP 320, 640 i 1280 px (`PRODUCT_IMAGE_WIDTHS`), tylko
  mniejsze od oryginału. Pole `ProductImage.renditions` (migracja 0006).
- Upload zapisuje zdarzenie `product_image.uploaded` w outboxie; handler w workerze tworzy
  brakujące kopie i można go powtórzyć. Zdjęcie usunięte w trakcie pracy nie zostawia plików.
- Adresy zdjęć (sklep i panel) przyjmują `?w=`: najmniejsza pasująca kopia albo oryginał,
  osobny ETag dla każdej kopii, 400 dla złej wartości. Sklep używa `srcset` i `sizes`
  (`utils/images.ts`), Open Graph wskazuje kopię 1280 px.
- Usunięcie zdjęcia i reset demo kasują też kopie. `make_image_renditions` uzupełnia stare
  zdjęcia; seed demo tworzy kopie od razu.
- Pomiar na danych demo (zdjęcia 800 px): strona sklepu ładuje kopie 640 px po 4–7 KB
  zamiast PNG po 21 KB. Przy zdjęciach z aparatu różnica będzie większa.
- Testy: 6 testów kopii (sklep, upload, usuwanie, brak osieroconych plików), zabezpieczenia
  sprawdzone mutacjami; sprawdzone na żywo przez outbox i worker.
- AVIF na później: Pillow 13 go obsługuje, ale wybór formatu wymaga nagłówka `Accept`
  (i `Vary` dla cache), a kodowanie jest wolniejsze. WebP obsługują wszystkie aktualne
  przeglądarki. AVIF można dodać jako drugi format.

**Wynik U2.1–U2.2 w Core (28.11.2026):**

- Workflow `Images` buduje obraz produkcyjny backendu (`backend/Dockerfile`, cel `prod`).
  PR: tylko build i skan. `main`: `ghcr.io/<owner>/kramio-backend:edge` i `sha-<commit>`.
  Tag `v1.2.3`: `1.2.3`, `1.2`, `latest` (wersje `-rc` bez `latest`).
- Skan Trivy zatrzymuje build przy krytycznej lub wysokiej podatności z dostępną poprawką.
  Wyjątki tylko w `.trivyignore.yaml`, z powodem i datą końca. Pełny raport trafia do
  zakładki Security (nie na PR).
- SBOM CycloneDX jako artefakt i załącznik wydania. Obraz w rejestrze ma też SBOM
  i provenance z BuildKit oraz atestację GitHub (`gh attestation verify`).
- Wydanie: `scripts/release_notes.py` sprawdza, że tag, wersje w `pyproject.toml`
  i `frontend/package.json` oraz datowana sekcja CHANGELOG są zgodne. Sprawdzenie działa,
  zanim cokolwiek zostanie wysłane. GitHub Release dostaje sekcję CHANGELOG, polecenie
  `docker pull` i SBOM. Przewodnik: [guides/releasing.md](guides/releasing.md).
- Akcje zewnętrzne są przypięte do commitów (incydent `trivy-action` z marca 2026,
  CVE-2026-33634). Dependabot aktualizuje przypięcia.
- `.dockerignore` pomija frontend i dokumentację, więc kontekst budowania backendu jest
  mniejszy.
- Pierwszy skan znalazł 6 wysokich podatności z poprawką. Żadna nie dotyczyła zależności
  projektu: `libzstd1` w obrazie bazowym Debiana oraz `urllib3`, `msgpack` i `setuptools`
  wbudowane w `pip`, którego aplikacja nie używa. Poprawki: `apt-get upgrade` przy
  budowaniu i usunięcie `pip`. Przy okazji z obrazu zniknął cache uv (148 MB) i warstwa
  `chown -R` (196 MB). W obrazie prod kod i pakiety należą do roota, a aplikacja zapisuje
  tylko `staticfiles/` i `media/`.
- **Część Pro (ukończona 29.11.2026):** CI w Pro buduje `kramio-pro-backend` (na obrazie
  Core `sha-<commit>` z `deploy/core-ref`), `kramio-pro-web` (Caddy z frontendem tego
  samego commitu Core) i `kramio-pro-db-backup`, ze skanem Trivy i SBOM, do prywatnego
  GHCR. Serwer tylko pobiera obrazy (`KRAMIO_VERSION`, token `read:packages`) i nie
  potrzebuje repozytorium Core; `compose.build.yaml` buduje na serwerze (demo). Skan
  wymusił: Caddy 2.11.9 przebudowany z `golang.org/x/net` 0.62.0, obraz kopii na Alpine
  z samym klientem PostgreSQL (297 MB zamiast 689 MB). Dependabot w Pro.
- **Pierwsze wydanie `v1.0.0`:** decyzja właściciela (zmiana wersji z 0.1.0, data
  w CHANGELOG, tag).

## U3 — rozbudowa backendu i frontendu

### Sprzedaż i zamówienia

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.1 | **Kody rabatowe i promocje:** procent, kwota, darmowa dostawa, limity użyć, daty (z Roadmap v2) — **kody ukończone 29.11.2026** | Core | M |
| U3.2 | **Stawki VAT per produkt** (23/8/5/0 %) — **ukończony 29.11.2026** | Core | S |
| U3.3 | **Faktury PDF** z numeracją per sklep — **ukończony 29.11.2026**; korekty (U3.3a) — **ukończone 29.11.2026** | Core | M |
| U3.4 | **KSeF** (wysyłka faktur do systemu MF) | Pro | L |
| U3.5 | **InPost (Paczkomaty) i kurierzy:** wybór punktu w checkoucie, etykiety, śledzenie przesyłki — **ukończony 29.11.2026** (Core: U3.5a, moduł InPost w Pro: U3.5b) | Core + Pro | L |
| U3.6 | **Realizacja z wielu magazynów** i wygasanie rezerwacji (z Roadmap v2) — **ukończony 02.12.2026** | Core | M |
| U3.7 | **Stripe Connect:** płatności na konto każdego sprzedawcy (z Roadmap v2) | Pro | L |

**Wynik U3.5b — moduł InPost w Pro (29.11.2026):**

- Decyzja właściciela: każdy sklep ma własne konto ShipX (ID organizacji i token). Token
  zaszyfrowany kluczem `KRAMIO_SECRETS_KEY` (Fernet, lista kluczy pozwala na rotację),
  API nigdy go nie zwraca. Klucz jest wymagany w produkcji.
- Wcześniej mała zmiana w Core (PR #32), wymuszona przez dokumentację ShipX: numer
  przesyłki może przyjść później (tworzenie jest asynchroniczne), etykieta dopiero gdy
  przewoźnik ją ma (`label_ready`), adres webhooka odpowiada na GET.
- Moduł `kramio_pro.inpost`: wyszukiwanie paczkomatów (miasto, kod, nazwa punktu),
  sprawdzenie punktu w InPost przed zamówieniem, przesyłki paczkomatowe (gabaryty A, B, C)
  i kurierskie (3 stałe pudełka) w trybie uproszczonym, mapowanie statusów ShipX,
  odpytywanie i webhooki. Zakładka „InPost” w ustawieniach sklepu.
- Webhooki InPost nie są podpisane: adres ma tajny klucz sklepu, a status jest zawsze
  czytany ponownie z ShipX tokenem sklepu, nigdy z treści webhooka.
- Testy: 19 na udawanym ShipX (zabezpieczenia sprawdzone mutacjami: klucz webhooka, sklep
  przesyłki, status z ShipX, token tylko do zapisu). Core i Pro razem: 384 testy.
- **Do sprawdzenia w sandboxie InPost przed prawdziwymi przesyłkami:** format `parcels`,
  szablon `medium`, parametry etykiety, autoryzacja API punktów, adres publicznej strony
  śledzenia. Wymiary pudełek kurierskich to założenie (do sprawdzenia z umową).

**Wynik U3.5a — przesyłki w Core (29.11.2026):**

- Decyzje właściciela: najpierw Core (punkt rozszerzeń), potem moduł InPost w Pro; wybór
  punktu przez własną wyszukiwarkę (bez mapy i skryptu InPost); testy na mockach i
  symulatorze (bez konta ShipX na razie); InPost Paczkomat i Kurier.
- Aplikacja `shipping`: interfejs przewoźnika (usługi, punkty odbioru, przesyłka, etykieta,
  śledzenie przez odpytywanie i webhooki), rejestr jak dla płatności. Przewoźnicy w Core:
  `manual` (numer przesyłki ręcznie, „doręczona” ręcznie) i symulator
  (`SHIPPING_FAKE_CARRIER`, punkty, etykieta PDF, podpisane webhooki, krok statusu przy
  każdym odświeżeniu).
- Metoda dostawy ma przewoźnika i usługę. Checkout: wyszukiwanie punktów (limit zapytań),
  punkt sprawdzany u przewoźnika przed blokadami, kopia punktu w zamówieniu, telefon
  wymagany dla punktów.
- Przesyłka: zapis `pending`, wywołanie przewoźnika poza transakcją, potem wynik
  (`created` albo `failed` z powodem). Zdarzenia śledzenia zapisane raz (unikalny ID),
  najnowsze ustala status. Zamówienie idzie za przesyłkami: `processing` → `shipped` →
  `completed` (autor zmian: osoba, która utworzyła przesyłkę; zdjęcie stanu przy wysyłce).
- Panel: przewoźnik w metodach dostawy, karta „Przesyłki” w zamówieniu (gabaryt, etykieta,
  historia, odświeżanie, „doręczona” dla ręcznych). Sklep: wybór punktu, punkt i paczki ze
  statusem i numerem na stronie zamówienia. E-maile: numery w „wysłano”, „paczka czeka w
  punkcie”.
- Testy: 22 w backendzie (zabezpieczenia sprawdzone mutacjami: webhook tylko dla przesyłek
  swojego przewoźnika, izolacja organizacji, status zamówienia, ręczny status tylko bez
  śledzenia) i test e2e (przewoźnik w metodzie → wybór paczkomatu → płatność → przesyłka,
  etykieta, śledzenie do doręczenia → strona kupującego).
- **U3.5b (Pro, wynik powyżej):** moduł InPost (ShipX: punkty, przesyłki paczkomatowe i
  kurierskie, etykiety, statusy, webhooki), dane dostępowe per sklep.

**Wynik U3.3a (29.11.2026):**

- Faktura korygująca powstaje automatycznie po każdym udanym zwrocie zamówienia z fakturą
  (zdarzenie `payment.refunded`, worker). Zwrot sprzed wystawienia faktury dostaje
  korektę zaraz po fakturze, w tej samej transakcji. Jeden zwrot = jedna korekta.
- Osobna seria numerów per sklep i rok (`KOR/1/2026`), prefiks w ustawieniach faktur
  (musi być inny niż prefiks faktur). Licznik ma rodzaj (faktura, korekta) i tę samą
  blokadę co faktury.
- Zwrot to kwota bez pozycji, więc korekta dzieli ją na stawki VAT proporcjonalnie do
  wartości brutto, która została w każdej stawce (ta sama zasada co przy rabacie). Zwrot
  całej reszty zeruje każdą stawkę. VAT korekty = VAT po korekcie − VAT przed, więc
  faktura i korekty zawsze sumują się do VAT tego, co zostało.
- PDF: faktura korygowana (numer, data), przyczyna (z formularza zwrotu), strony i pozycje
  z faktury, tabela według stawek (brutto przed, korekta netto/VAT/brutto, brutto po).
- Dostęp: e-mail z PDF (zdarzenie `invoice.corrected`), przyciski na stronie zamówienia
  (token zamówienia), lista korekt na karcie „Faktura” w panelu. Formularz zwrotu
  informuje, że korekta powstanie automatycznie.
- Testy: 9 nowych w backendzie (zabezpieczenia sprawdzone mutacjami: korekta innego
  zamówienia, izolacja organizacji, nieudany zwrot) i rozszerzony test e2e (zwrot w
  panelu → korekta → PDF).
- **Do sprawdzenia przez księgowego:** korekta według stawek zamiast zwróconych pozycji,
  korekty zwrotów sprzed faktury, dokumenty potwierdzające uzgodnienie z nabywcą.
- Poza zakresem: korekty pojedynczych pozycji (zwroty musiałyby mieć pozycje), korekty z
  innych przyczyn (np. błędny adres).

**Wynik U3.3 (29.11.2026):**

- Decyzje właściciela: faktura automatycznie po opłaceniu, gdy kupujący poprosił, oraz
  przycisk w panelu; numeracja roczna per sklep `FV/1/2026`; korekty w osobnym kroku
  (U3.3a).
- Aplikacja `invoices`: ustawienia sprzedawcy per sklep (nazwa, adres, NIP, miejsce
  wystawienia, prefiks, stopka; bez kompletnych danych faktura się nie wystawia), licznik
  per sklep i rok pod blokadą w tej samej transakcji (bez luk i duplikatów), faktura jako
  niezmienna kopia danych (sprzedawca, nabywca, pozycje z rabatem według stawek i
  dostawą, VAT według stawek, sumy). Data sprzedaży = data płatności.
- PDF: ReportLab 5.1 (BSD), czcionka DejaVu (`fonts-dejavu-core` w obrazie, także w CI),
  polski dla sklepów `pl-*`, angielski dla pozostałych, te same bajty przy każdym pobraniu.
- Dostęp: e-mail z PDF do kupującego (zdarzenie `invoice.issued`), przycisk na stronie
  zamówienia (token zamówienia), karta „Faktura” w panelu (wystawienie: uprawnienie
  `record_payments`), ostrzeżenie w formularzu zwrotu.
- Testy: 15 w backendzie (zabezpieczenia sprawdzone mutacjami: opłacenie, kompletne dane,
  token gościa, izolacja organizacji) i test e2e (ustawienia → zakup z fakturą → płatność
  → pobranie PDF → panel).
- **Do sprawdzenia przez księgowego:** treść faktury, data sprzedaży, metoda liczenia VAT
  od brutto. W Polsce faktury B2B mogą wymagać KSeF (U3.4, Pro).
- **U3.3a:** faktury korygujące przy zwrotach — wynik powyżej.

**Wynik U3.2 (29.11.2026):**

- Produkt ma opcjonalną stawkę VAT (`vat_rate_percent`, 0–99,99; puste = stawka sklepu).
  Pole w formularzu produktu.
- Pozycja zamówienia zapisuje stawkę, a zamówienie rozbicie VAT według stawek
  (`tax_breakdown`: brutto, netto, VAT). `tax_total` to suma VAT ze stawek. Faktury (U3.3)
  skorzystają z tego rozbicia.
- Obliczenia w `checkout/tax.py`: VAT liczony od sumy brutto każdej stawki. Rabat dzielony
  proporcjonalnie do wartości brutto stawek (różnica zaokrąglenia trafia do największej).
  Dostawa ma stawkę sklepu.
- **Założenia do sprawdzenia przez księgowego:** stawka dostawy (w niektórych krajach
  idzie za stawką towaru lub jest dzielona) i podział rabatu. Zwolnienie z VAT („zw.”) to
  nie stawka 0 % i nie jest jeszcze obsługiwane. Opis w `guides/checkout-defaults.md`.
- Checkout pokazuje stawki w koszyku („Ceny zawierają VAT 23%, 5%”), strona zamówienia,
  panel i e-mail pokazują VAT według stawek, gdy jest ich kilka.
- Migracja danych: stare zamówienia dostają stawkę zamówienia na pozycjach i rozbicie
  z jedną stawką (sprawdzone na 384 zamówieniach demo: sumy zgodne).
- Demo: e-booki mają 5 % jako przykład drugiej stawki (to nie porada podatkowa).

**Wynik U3.1 (29.11.2026):**

- Aplikacja `discounts`: kod na sklep (wielkość liter bez znaczenia), rodzaje: procent od
  produktów, kwota od produktów (najwyżej wartość produktów), darmowa dostawa. Opcje:
  minimalna wartość produktów, daty od–do, limit wszystkich użyć, limit na klienta (po
  e-mailu), włączony/wyłączony. Jeden kod na zamówienie.
- Zamówienie zapisuje kopię kodu i kwotę (`discount_code`, `discount_total`, migracja
  `orders.0010`). Suma = produkty − rabat + dostawa; od tej sumy liczony jest VAT,
  płatność (także Stripe w Pro, bez zmian w Pro), e-mail i przychód w statystykach.
  Próg darmowej dostawy liczy wartość produktów po rabacie.
- Użycia = zamówienia z kodem bez anulowanych, sprawdzane pod blokadą wiersza kodu. Nieopłacone
  zamówienie, które wygaśnie, oddaje użycie. Użytego kodu nie można usunąć (RESTRICT),
  tylko wyłączyć; usunięcie całej organizacji działa.
- Sklep: pole kodu w podsumowaniu checkoutu, `POST …/checkout/discount/` (limit
  `sensitive`), jeden komunikat dla nieznanego, wyłączonego i nieważnego kodu (bez
  podpowiedzi przy zgadywaniu). Kod jest sprawdzany jeszcze raz przy zamówieniu, z e-mailem.
- Panel: zakładka „Kody rabatowe” w ustawieniach sklepu (uprawnienie `manageStores`),
  licznik użyć „1 / 100”. Rabat widoczny w zamówieniu w panelu i na stronie zamówienia.
- Demo: `WELCOME10` (10%) i `FREESHIP` (darmowa dostawa od 100 zł).
- Testy: 22 nowe w backendzie (zabezpieczenia sprawdzone 6 mutacjami: sklep, daty,
  aktywność, limit, limit na klienta, anulowane), test e2e (panel → sklep → zamówienie).
- Na później: rabaty na wybrane produkty lub kategorie, automatyczne promocje bez kodu,
  kilka kodów w jednym zamówieniu, kody jednorazowe generowane seriami.

### Klient i sklep

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.8 | **SEO sklepu:** Django wstawia tytuł, opis, Open Graph i JSON-LD `Product` do HTML strony produktu; `sitemap.xml`, `robots.txt` — **ukończony 28.11.2026** | Core | M |
| U3.9 | **Konta kupujących:** logowanie (osobny klient Keycloak), historia zamówień, zapisane adresy, koszyk na koncie (z Roadmap v2) — **ukończony 29.11.2026** (U3.9a: logowanie, historia, checkout; U3.9b: adresy, koszyk na koncie) | Core | L |
| U3.10 | **Atrybuty i filtry produktów** (rozmiar, kolor, marka) z filtrowaniem w sklepie — **ukończony 30.11.2026** | Core | M |
| U3.11 | **Opinie o produktach** z moderacją — **ukończony 02.12.2026** | Core | M |
| U3.12 | **Własne domeny sklepów** z automatycznym TLS (Caddy on-demand TLS) (z Roadmap v2) — **ukończony 03.12.2026** (U3.12a Core, U3.12b Pro) | Core + Pro | L |

**Wynik U3.12b — on-demand TLS we wdrożeniu Pro (03.12.2026):**

- Caddyfile (Kramio-pro PR #20): globalne `on_demand_tls` z pytaniem do
  `/api/internal/domains/ask/` backendu. Certyfikat Let's Encrypt dostaje tylko aktywna
  domena sklepu.
- Osobna strona `https://` dla domen sklepów: tylko sklep (strony, API sklepu, pliki
  aplikacji). Ścieżki wewnętrzne, `/api/metrics` i `/auth` odpowiadają 404. HSTS bez
  `includeSubDomains`, żeby nie wymuszać HTTPS na innych nazwach sprzedawcy.
- `CUSTOM_DOMAIN_TARGET` w `compose.prod.yaml`, sekcja „Store domains” w README
  wdrożenia.
- Sprawdzenie lokalne: Caddy z lokalnym CA i sztucznym backendem. Dozwolona nazwa
  dostaje certyfikat, odrzucona nie; ścieżki wewnętrzne odpowiadają 404; HTTP przekierowuje
  na HTTPS. Wydanie certyfikatu przez Let's Encrypt wymaga publicznej domeny i serwera,
  więc nie było sprawdzone.

**Wynik U3.12a — własne domeny sklepów w Core (03.12.2026):**

- Decyzje właściciela: rekord TXT (dowód kontroli nad domeną) i sprawdzanie DNS w tle;
  krótkie ścieżki na domenie i przekierowanie 301 ze starego adresu; logowanie kupujących
  przez host platformy z jednorazowym tokenem przekazania; jedna domena na sklep; podział
  na U3.12a (Core) i U3.12b (Caddy w Pro).
- Aplikacja `domains`: model `StoreDomain` (status: czeka na DNS, aktywna, sprawdzanie
  zatrzymane), sprawdzanie DNS (`dnspython`, ISC) co 10 minut przez 7 dni i przycisk
  „Sprawdź teraz”. Aktywna domena jest sprawdzana co 6 godzin; po 3 błędach z rzędu wraca
  do stanu „czeka na DNS”. Ta sama nazwa może być aktywna tylko w jednym sklepie
  (ograniczenie w bazie).
- `ALLOWED_HOSTS = "*"` i `HostMiddleware`: nazwy platformy jak dotąd, potem aktywne
  domeny sklepów (wynik w cache na minutę, także dla nieznanych nazw); inne hosty: 400.
  Domena sklepu dostaje własny URLconf: tylko strony i API sklepu, `robots.txt`,
  `sitemap.xml`.
- Linki sklepu (`store_base_url`): e-maile, powroty z płatności, strona zamówienia, SEO,
  mapa witryny. Mapa witryny platformy pomija sklepy z domeną.
- Logowanie kupującego na domenie: start na hoście platformy, po callbacku host platformy
  zapomina kupującego i przekazuje go na domenę jednorazowym tokenem (60 s, jedno użycie,
  ten sklep i ta domena). Usunięcie konta z domeny też idzie przez token.
- Panel: zakładka „Domena” w ustawieniach sklepu (rekordy DNS, status, problem,
  „Sprawdź teraz”, usuwanie). Powiadomienia: domena aktywna, sprawdzanie zatrzymane,
  domena utracona. Endpoint `GET /api/internal/domains/ask/` dla Caddy (proxy: 404).
- Dev: dowolna nazwa `*.localhost` trafia do Nginx; przy `DJANGO_DEBUG=1` nie wymaga DNS.
- Testy: 41 nowych w backendzie (14/14 mutacji zabezpieczeń wykrytych: host, token
  przekazania, ścieżki powrotu, nazwy platformy, TXT, adresy, zajęta nazwa, `ask`), test
  Vitest ścieżek sklepu, test e2e (domena w panelu → stary link → domena → logowanie).

Uwaga do U3.8: sklep to aplikacja SPA. Wyszukiwarki i podglądy linków (Facebook, Slack)
nie widzą danych produktu bez tej zmiany. Wstawienie metadanych przez Django jest tańsze
niż pełny SSR i wystarczy dla większości sklepów.

**Wynik U3.9b — adresy i koszyk na koncie (29.11.2026):**

- Zapisane adresy (`BuyerAddress`) osobno dla każdej organizacji, jak zamówienia: najwyżej
  20, jeden domyślny, bez duplikatów. Strona „Moje konto”: lista, domyślny, usuwanie,
  dodawanie. Checkout: wybór zapisanego adresu (domyślny wypełnia pola i telefon) oraz
  „Zapisz ten adres na moim koncie” (zapis po złożeniu zamówienia).
- Koszyk na koncie (`Cart.buyer_account`): koszyk zalogowanego kupującego należy do konta
  i wraca na innym urządzeniu. Koszyk gościa z przeglądarki łączy się z koszykiem konta
  przy logowaniu (ilości się sumują). Po wylogowaniu przeglądarka pokazuje pusty koszyk,
  a drugi kupujący w tej samej przeglądarce nie dostaje koszyka pierwszego.
- Testy: 12 nowych w backendzie (zabezpieczenia sprawdzone mutacjami: koszyk po
  wylogowaniu, koszyk innego kupującego, adresy innego kupującego, adresy innej
  organizacji) i test e2e (koszyk po wylogowaniu i ponownym logowaniu, zapis adresu,
  wypełniony checkout).
- Wdrożenie Pro: realm kupujących w `deploy/keycloak` (Kramio-pro PR #13).

**Wynik U3.9a — konta kupujących (29.11.2026):**

- Decyzje właściciela: osobny realm Keycloak `kramio-buyers` (rejestracja, weryfikacja
  e-maila, reset hasła), żeby kupujący nigdy nie weszli do panelu; jedno logowanie dla
  całej platformy, dane osobno dla każdego sklepu; zamówienia gościa widoczne po
  weryfikacji e-maila; podział na U3.9a i U3.9b.
- Aplikacja `buyers`: własny przepływ OIDC (kod + PKCE + `state`, wymiana kodu i userinfo
  serwer–serwer) na hoście sklepu. Kupujący to `BuyerAccount`, nie użytkownik Django.
  Nowy klucz sesji przy logowaniu, ścieżka powrotu tylko `/store/...`, CSRF przy
  wylogowaniu, limit przy starcie logowania. Wylogowanie kończy też sesję w Keycloak.
- Zamówienie złożone po zalogowaniu wiąże się z kontem (`Order.buyer_account`). Historia
  w sklepie: zamówienia z kontem i, przy zweryfikowanym e-mailu, zamówienia gościa z tym
  samym e-mailem. Każde otwiera stronę statusu zamówienia.
- Sklep: przycisk „Zaloguj się” i menu konta w nagłówku, strona „Moje konto”, checkout
  wypełniony danymi konta i link „Masz konto?”.
- W produkcji wyłączone, dopóki nie ma realmu (`BUYER_ACCOUNTS_ENABLED=1`). Wdrożenie Pro
  dostanie realm w osobnym kroku.
- Testy: 13 w backendzie (zabezpieczenia sprawdzone mutacjami: weryfikacja e-maila, sklep,
  `state`, ścieżka powrotu, nowy klucz sesji) i test e2e (zamówienie gościa → logowanie
  w Keycloak → historia → zamówienie z kontem → wylogowanie).
- **U3.9b:** zapisane adresy, koszyk na koncie — wynik powyżej.

**Wynik U3.13 — import i eksport CSV (30.11.2026):**

- Decyzje właściciela: import tworzy i aktualizuje (kluczem jest SKU); przetwarzanie
  synchroniczne z limitem (5000 wierszy, 5 MB), najpierw sprawdzenie bez zapisu; eksport
  zamówień z danymi kupujących tylko dla ról z `manage_orders` i z wpisem w historii;
  separator do wyboru przy eksporcie, wykrywany przy imporcie.
- Nowa aplikacja `backend/apps/exchange`: produkty (wiersz = wariant; ceny
  `price.<WALUTA>`, kategorie, atrybuty `attr.<kod>`), stany (nowa ilość, zapis jako ruch
  magazynowy z powodem i autorem), zamówienia (wiersz = zamówienie, pozycje w jednej
  komórce, adresy dostawy i faktury).
- Import w jednej transakcji: wszystkie wiersze albo żaden; błędy z numerem wiersza
  i kolumną. Limity planu działają jak w panelu. Brak kolumny = brak zmiany, pusta
  komórka = usunięcie wartości.
- Pliki: UTF-8 z BOM, przy imporcie także Windows-1250; średnik z przecinkiem dziesiętnym
  dla polskiego Excela; ochrona przed formułami (CSV injection) w obie strony.
- Model `Transfer`: historia zastosowanych importów i wszystkich eksportów (kto, kiedy,
  filtry, liczba wierszy); zakładka w ustawieniach organizacji dla właścicieli i adminów.
- Testy: 21 w backendzie (zabezpieczenia sprawdzone mutacjami: ochrona przed formułami,
  wycofanie po błędzie, uprawnienia eksportu zamówień i historii, SKU z innego sklepu,
  limit planu) i test e2e (błąd w pliku → poprawiony plik → import → eksport → historia).
- Do weryfikacji przez specjalistę: zasady przechowywania i udostępniania eksportu
  zamówień z danymi osobowymi (RODO) u konkretnego sprzedawcy.

**Wynik U3.10 — atrybuty i filtry (30.11.2026):**

- Decyzje właściciela: po U2.3/U2.6 funkcje katalogu (U3.10, potem U3.13); atrybuty
  definiowane w sklepie; przyciski wyboru wariantu w tym samym kroku.
- Model `Attribute` (kod, nazwa, poziom produkt/wariant, filtr, kolejność) i
  `AttributeValue` (dozwolone wartości w kolejności). Wartości zostają w `attributes`
  produktu i wariantu pod kodem, więc istniejące dane działają dalej; inne klucze to
  wolny tekst bez filtrów.
- API sprawdza wartości i ujednolica pisownię; poziomy są rozdzielone. Zmiana nazwy
  wartości zmienia ją wszędzie (dwie fazy, także zamiana S↔M); używanej wartości ani
  atrybutu nie można usunąć.
- Panel: zakładka „Atrybuty” w ustawieniach sklepu, listy wyboru w formularzu produktu
  i wariantu. Sklep: filtry z licznikami (`attr.<kod>=…`), przyciski wyboru wariantu
  (wybierają najlepiej pasujący dostępny wariant), atrybuty produktu przy cenie.
- Dane demo: rozmiar, stopień palenia, kolor.
- Testy: 11 w backendzie (zabezpieczenia sprawdzone mutacjami: zmiana nazw w dwóch fazach,
  rozdzielenie poziomów, pomijanie atrybutów niefiltrowalnych) i test e2e (definicja w
  panelu → filtr w sklepie → wybór rozmiaru → koszyk).

**Wynik U3.8 (28.11.2026):**

- Nowa aplikacja `backend/apps/seo`. Na hoście sklepu Django serwuje strony `/store/…`:
  pobiera zbudowany `storefront.html` (`STOREFRONT_HTML_URL`: w dev serwer Vite, na
  produkcji wewnętrzny port Caddy 8090; cache 5 minut poza trybem debug) i dodaje tytuł,
  opis, adres kanoniczny, `lang` sklepu, Open Graph z ceną, Twitter card i JSON-LD
  (`Product` z `Offer` albo `AggregateOffer`, `WebSite` dla strony sklepu).
- Dane pochodzą z tych samych zapytań co API sklepu: szkice, produkty archiwalne
  i nieaktywne sklepy dają 404 z `noindex`. Checkout i strona zamówienia mają `noindex`.
- Tekst sprzedawcy jest escapowany w atrybutach i w JSON-LD (`<`, `>`, `&` jako `<`…).
  Sprawdzone mutacjami.
- `robots.txt`: sklep (z `Sitemap:`) albo `Disallow: /` dla panelu; `sitemap.xml` z listą
  sklepów i `sitemap.xml` każdego sklepu z aktywnymi produktami.
- Aplikacja ustawia ten sam tytuł karty przy nawigacji (`useStoreTitle`).
- Testy: 9 w backendzie, e2e dla strony produktu (meta, JSON-LD, tytuł, `robots.txt`).
- Pro: Caddy kieruje strony sklepu, `robots.txt` i `sitemap.xml` do Django.

### Panel sprzedawcy

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.13 | **Import i eksport CSV** produktów, stanów i zamówień (z Roadmap v2) — **ukończony 30.11.2026** | Core | M |
| U3.14 | **Akcje masowe** (zmiana statusu, ceny, archiwizacja) i zapisane filtry list | Core | M |
| U3.15 | **Wyszukiwarka globalna** (Ctrl+K): zamówienia, produkty, klienci | Core | S |
| U3.16 | **Centrum powiadomień** w panelu (nowe zamówienie, niski stan, nieudana płatność) ze zdarzeń outboxa | Core | M |
| U3.17 | **Lista startowa** dla nowej organizacji (sklep, produkt, płatność, pierwsze zamówienie) — **ukończony 02.12.2026** | Core | S |
| U3.18 | **Raporty sprzedaży** z eksportem CSV (okres, produkt, kanał płatności) — **ukończony 02.12.2026** | Core | M |

### Jakość frontendu

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.19 | **Storybook** z przełącznikiem motywów: katalog komponentów dla kupujących szablon — **ukończony 28.11.2026** | Core | M |
| U3.20 | **Testy dostępności** (axe w Playwright) dla kluczowych stron — **ukończony 02.12.2026** | Core | S |
| U3.21 | **Testy wizualne** zrzutów w obu motywach (rozszerzenie testów z U1) — **ukończony 02.12.2026** | Core | S |

**Wynik U3.19 (28.11.2026):**

- Storybook 10 (`storybook`, `@storybook/react-vite`, bez dodatków). `just storybook` uruchamia
  go w Dockerze na porcie 6006 (profil `tools`, nie startuje z `just up`).
- Pasek narzędzi przełącza motyw White/Black i język EN/PL. Dekorator używa `AppProviders`
  aplikacji, więc historie wyglądają jak aplikacja.
- 16 historii: role kolorów, typografia, komponenty MUI w motywie, części układu,
  `StatusChip`, `StatCard`, `ProductCard`, logo. Sprawdzone w przeglądarce w obu motywach,
  bez błędów w konsoli.
- CI buduje Storybook (`npm run build-storybook`). Telemetria Storybooka wyłączona.
- `npm audit` po instalacji: 4 podatności umiarkowane w zależności przechodniej
  (`glob` i `minimatch` przez starą wtyczkę docgen). Usunięte przez `overrides` na
  wtyczkę 0.9.1; teraz 0 podatności.
- Testy wizualne (U3.21) mogą później użyć tych historii.

## U4 — sklep i panel jako osobne aplikacje, jeden backend

### Cel

Klienci i firma korzystają z osobnych aplikacji na osobnych domenach:

- **Sklep** (`storefront`), np. `shop.example.com`: katalog, koszyk, checkout, strona zamówienia.
- **Panel** (`panel`), np. `app.example.com`: produkty, zamówienia, magazyn, analiza, ustawienia.

Backend zostaje jeden: ten sam kod, ta sama baza, ten sam outbox i Celery. API jest już
podzielone: sklep używa tylko `/api/v1/storefront/…`, a panel pozostałych adresów.

### Dlaczego nie dwa backendy z osobnymi bazami

Zamówienie, rezerwacja stanu, płatność, zwrot i dostawa cyfrowa łączą sklep i panel
w jednej transakcji bazy danych. Osobne bazy wymagałyby synchronizacji między serwisami.
Wtedy wraca ryzyko sprzedaży towaru, którego nie ma, i podwójnych zwrotów. Modularny
monolit z jedną bazą zostaje.

### Korzyści

- **Bezpieczeństwo:** ciasteczko sesji panelu jest tylko na domenie panelu. Błąd XSS
  w sklepie nie sięga sesji pracownika. Każda aplikacja ma własną politykę CSP.
- **Szybkość sklepu:** sklep nie pobiera kodu panelu (Data Grid, wykresy, formularze).
- **Dalszy rozwój:** sklep może później renderować się po stronie serwera (SEO, U3.8)
  i obsługiwać własne domeny sklepów (U3.12), a panel zostaje prostą aplikacją SPA.

### U4.1 — dwie aplikacje frontendowe (Core, M) — ukończony 28.11.2026

**Wynik:**

- Dwa punkty wejścia: `index.html` (panel, `src/main.tsx`) i `storefront.html` (sklep,
  `src/storefront/main.tsx`), wspólny start `src/app/bootstrap.tsx`, osobne routery.
- Paczka sklepu bez kodu panelu: nadpisania motywu i tłumaczenia Data Grid oraz wykresów
  ładuje tylko `src/admin/panelSetup.ts`. Sklep: 53 chunki, 863 KB JS; panel: 79 chunków,
  1765 KB (przed kompresją). `npm run bundle:check` w CI i `just test`.
- Hosty dev (decyzja P6): panel zostaje na `localhost:8080`, sklep na
  `shop.localhost:8080`. Na Windows system i Node nie rozwiązują `*.localhost`, tylko
  przeglądarki. Dlatego panel, Keycloak i zapytania API w e2e zostają na `localhost`.
  Osobne porty nie wystarczą, bo ciasteczka nie rozróżniają portów.
- Nginx (dev): na hoście sklepu tylko `/api/v1/storefront/`, webhooki płatności i health
  check; API panelu i admin Django zwracają 404. Stare linki `/store/…` z hosta panelu
  przekierowują na host sklepu.
- Backend: `STOREFRONT_BASE_URL` (domyślnie `APP_BASE_URL`, więc jeden host nadal działa),
  hosty obu adresów dodawane do `ALLOWED_HOSTS` automatycznie, pole `storefront_url`
  w API sklepu, linki kupujących (e-maile, powrót z płatności) na hoście sklepu.
- Testy: backend (adres sklepu, link zamówienia, hosty), e2e `hosts.spec.ts` (przekierowanie,
  ciasteczko sesji tylko na hoście panelu, 404 dla API panelu na hoście sklepu); kupujący
  w e2e używają hosta sklepu. Zabezpieczenia sprawdzone mutacjami.

**Plan:**

1. Jeden pakiet `frontend/`, dwa punkty wejścia Vite: `panel.html` i `storefront.html`.
   Każdy ma własny router. Wspólne zostają: motyw (`src/theme/`), klient API,
   tłumaczenia, komponenty.
2. Nginx (dev) wybiera aplikację po nazwie hosta: `app.localhost:8080` i
   `shop.localhost:8080`. Przeglądarki kierują `*.localhost` na komputer lokalny, więc nie
   trzeba zmieniać pliku `hosts`.
3. Django: zaufane originy CSRF dla obu hostów. Ciasteczko sesji panelu i ciasteczko
   koszyka są przypisane do swojego hosta (`__Host-` w produkcji). Keycloak przekierowuje
   tylko do hosta panelu.
4. Link „Otwórz sklep” w panelu prowadzi do hosta sklepu (`STOREFRONT_BASE_URL`).
   E-maile do kupujących linkują do hosta sklepu.
5. Testy:
   - e2e osobno dla obu hostów;
   - test buildu: paczka sklepu nie zawiera kodu panelu (Data Grid, wykresy);
   - test: sesja panelu nie działa na hoście sklepu.
6. Dokumentacja: architektura, uruchomienie, przewodnik wdrożenia.

### U4.2 — wdrożenie z dwiema domenami (Pro, M)

- Caddy: dwa bloki stron (panel i sklep), automatyczny TLS dla obu, osobne CSP.
- Opcja: dostęp do panelu tylko z listy adresów IP albo przez VPN.
- Instrukcja DNS dla demo (dwie subdomeny, także przez Cloudflare Tunnel).

### U4.3 — osobne procesy backendu (Core + Pro, S–M, opcjonalnie, później)

Tylko wtedy, gdy będzie potrzebny: przy dużym ruchu w sklepie albo gdy panel ma działać
tylko w sieci firmy.

- Zmienna `KRAMIO_API_ROLE=all|panel|storefront` wybiera zestaw adresów URL. W dev
  zostaje `all` (jeden proces).
- `api-storefront`: sklep i webhooki operatorów płatności; skaluje się osobno.
- `api-panel`: panel, admin Django, dokumentacja API.
- Ten sam obraz Docker, ta sama baza. Według szacunku drugi proces to ok. 150–250 MB RAM
  (do zmierzenia).

### Kryterium ukończenia U4.1

- Panel i sklep działają na osobnych hostach w dev i w e2e.
- Paczka sklepu nie zawiera kodu panelu.
- `just check` i `just e2e` są zielone.

## Proponowana kolejność

1. **U1 (motywy)** — ukończony 28.11.2026.
2. **U4.1 (sklep i panel osobno).** Zmienia strukturę frontendu, więc powinien być przed
   dalszymi zmianami UI. Jest też podstawą dla U3.8 (SEO) i U3.12 (domeny sklepów).
3. **Szybkie korzyści:** U3.8 (SEO), U2.7 (miniatury), U3.19 (Storybook), U2.1–U2.2
   (obrazy i wydania).
4. **Funkcje, które pomagają sprzedawać szablon:** U3.1 (rabaty), U3.2–U3.3 (VAT
   i faktury), U3.5 (InPost, Pro), U3.9 (konta kupujących).
5. **Skala platformy:** U2.4–U2.6 (obserwowalność i kopie), U3.12 (domeny), U3.7
   (Stripe Connect), U4.3 (osobne procesy backendu, gdy będą potrzebne).

## Decyzje

| ID | Decyzja | Rekomendacja | Stan |
|---|---|---|---|
| P1 | Znaczenie „black and white” | Dwa monochromatyczne schematy: White (jasny) i Black (ciemny), z kolorowymi statusami. Zastępują niebieski motyw szablonu. | **Podjęta 28.11.2026** (U1) |
| P2 | Podział Core i Pro | Jak w tabelach: integracje dla polskiego rynku (InPost, KSeF), Stripe Connect, domeny i stos monitoringu w Pro. Reszta w Core, bo przyciąga użytkowników. | Otwarta |
| P3 | Kolejność wobec kroku 10 i wdrożenia demo | Krok 10 jest niezależny i krótki. U1 można zacząć od razu. | **Zamknięta 28.11.2026** (krok 10 i U1 ukończone) |
| P4 | Storybook | Tak, po U1. Pokazuje oba motywy i pomaga kupującym. | **Podjęta 28.11.2026** (Storybook) |
| P5 | Sklep i panel: osobne backendy czy osobne frontendy | Dwie aplikacje frontendowe, jeden backend i jedna baza (U4). Osobne procesy backendu tylko w razie potrzeby (U4.3). | **Podjęta 28.11.2026** |
| P6 | Nazwy hostów | Dev: panel `localhost:8080`, sklep `shop.localhost:8080` (Windows i Node nie rozwiązują `*.localhost`). Produkcja: subdomeny `app.` i `shop.` domeny demo (po D4). | **Podjęta 28.11.2026** |
