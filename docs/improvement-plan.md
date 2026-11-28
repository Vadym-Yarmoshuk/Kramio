# Plan ulepszeń po v1.0

Ten plan opisuje rozwój Kramio po wydaniu v1.0. Plan v1.0, krok 10 (publikacja rdzenia)
i wdrożenie demo zostają w [implementation-status.md](implementation-status.md). Funkcje
z sekcji „Roadmap v2” są tutaj z priorytetem i podziałem na Core i Pro.

Plan ma trzy części:

- **U1:** własne motywy „White” i „Black”. Kolory przychodzą z motywu, a nie z kodu stron.
- **U2:** rozbudowa serwera: obserwowalność, wydania, kopie, wydajność, integracje.
- **U3:** rozbudowa backendu i frontendu: nowe funkcje sprzedaży, klienta i panelu.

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
| U2.1 | **Obrazy kontenerów w CI** (GHCR), tagi wersji, skan Trivy, SBOM | Serwer pobiera gotowe obrazy i nie buduje ich sam. To mniej RAM na VPS i powtarzalne wdrożenia. | Core (CI), Pro (wdrożenie) | M |
| U2.2 | **Proces wydań:** tagi semver, GitHub Releases z CHANGELOG | Kupujący wie, którą wersję ma i co się zmieniło | Core | S |
| U2.3 | **Raportowanie błędów** zgodne z Sentry (włączane przez DSN, np. GlitchTip) | Błędy produkcji są widoczne bez czytania logów | Core (hak), Pro (konfiguracja) | S |
| U2.4 | **Metryki i pulpity:** Prometheus (Django, Celery, RabbitMQ, PostgreSQL), Grafana, alerty | Opóźnienie outboxa, kolejka dead letter i błędy płatności są widoczne od razu | Pro | M |
| U2.5 | **OpenTelemetry:** śledzenie żądania od API przez outbox do workera | Diagnoza wolnych żądań i zadań | Core | M |
| U2.6 | **Kopie poza serwerem:** `pg_dump` i pliki do S3, szyfrowanie, retencja, comiesięczny test odtworzenia | Kopia przetrwa utratę serwera | Pro | M |
| U2.7 | **Miniatury obrazów** (WebP/AVIF, kilka rozmiarów) generowane w workerze | Szybszy sklep, mniej transferu | Core | M |
| U2.8 | **Cache katalogu** w Valkey, unieważniany przez zdarzenia outboxa, ETag w API sklepu | Mniej zapytań do bazy przy ruchu w sklepie | Core | M |
| U2.9 | **Lepsze wyszukiwanie:** `pg_trgm` (literówki) i ranking wyników | Klient znajduje produkt mimo błędu w nazwie | Core | S |
| U2.10 | **API dla integracji:** klucze API organizacji z zakresami uprawnień | Sprzedawca łączy sklep z ERP lub hurtownią | Core | M |
| U2.11 | **Webhooki wychodzące:** podpisane, z ponawianiem i historią dostarczeń (z Roadmap v2) | Zewnętrzne systemy dostają zdarzenia zamówień | Core | M |
| U2.12 | **Dziennik aktywności organizacji** (kto, co, kiedy zmienił) | Audyt i wsparcie | Core | M |
| U2.13 | **RODO:** eksport i usunięcie danych klienta, okresy przechowywania | Obowiązki administratora danych | Core | M |
| U2.14 | **2FA i passkeys** wymagane przez organizację (polityka w Keycloak) | Ochrona kont sprzedawców | Core | S |
| U2.15 | **E-maile HTML** z brandingiem sklepu, w języku sklepu (PL/EN) | Profesjonalny wygląd powiadomień | Core | M |

## U3 — rozbudowa backendu i frontendu

### Sprzedaż i zamówienia

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.1 | **Kody rabatowe i promocje:** procent, kwota, darmowa dostawa, limity użyć, daty (z Roadmap v2) | Core | M |
| U3.2 | **Stawki VAT per produkt** (23/8/5/0 %) | Core | S |
| U3.3 | **Faktury PDF** z numeracją per sklep | Core | M |
| U3.4 | **KSeF** (wysyłka faktur do systemu MF) | Pro | L |
| U3.5 | **InPost (Paczkomaty) i kurierzy:** wybór punktu w checkoucie, etykiety, śledzenie przesyłki | Pro | L |
| U3.6 | **Realizacja z wielu magazynów** i wygasanie rezerwacji (z Roadmap v2) | Core | M |
| U3.7 | **Stripe Connect:** płatności na konto każdego sprzedawcy (z Roadmap v2) | Pro | L |

### Klient i sklep

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.8 | **SEO sklepu:** Django wstawia tytuł, opis, Open Graph i JSON-LD `Product` do HTML strony produktu; `sitemap.xml`, `robots.txt` | Core | M |
| U3.9 | **Konta kupujących:** logowanie (osobny klient Keycloak), historia zamówień, zapisane adresy, koszyk na koncie (z Roadmap v2) | Core | L |
| U3.10 | **Atrybuty i filtry produktów** (rozmiar, kolor, marka) z filtrowaniem w sklepie | Core | M |
| U3.11 | **Opinie o produktach** z moderacją | Core | M |
| U3.12 | **Własne domeny sklepów** z automatycznym TLS (Caddy on-demand TLS) (z Roadmap v2) | Pro | L |

Uwaga do U3.8: sklep to aplikacja SPA. Wyszukiwarki i podglądy linków (Facebook, Slack)
nie widzą danych produktu bez tej zmiany. Wstawienie metadanych przez Django jest tańsze
niż pełny SSR i wystarczy dla większości sklepów.

### Panel sprzedawcy

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.13 | **Import i eksport CSV** produktów, stanów i zamówień (z Roadmap v2) | Core | M |
| U3.14 | **Akcje masowe** (zmiana statusu, ceny, archiwizacja) i zapisane filtry list | Core | M |
| U3.15 | **Wyszukiwarka globalna** (Ctrl+K): zamówienia, produkty, klienci | Core | S |
| U3.16 | **Centrum powiadomień** w panelu (nowe zamówienie, niski stan, nieudana płatność) ze zdarzeń outboxa | Core | M |
| U3.17 | **Lista startowa** dla nowej organizacji (sklep, produkt, płatność, pierwsze zamówienie) | Core | S |
| U3.18 | **Raporty sprzedaży** z eksportem CSV (okres, produkt, kanał płatności) | Core | M |

### Jakość frontendu

| # | Funkcja | Core/Pro | Rozmiar |
|---|---|---|---|
| U3.19 | **Storybook** z przełącznikiem motywów: katalog komponentów dla kupujących szablon | Core | M |
| U3.20 | **Testy dostępności** (axe w Playwright) dla kluczowych stron | Core | S |
| U3.21 | **Testy wizualne** zrzutów w obu motywach (rozszerzenie testów z U1) | Core | S |

## Proponowana kolejność

1. **U1 (motywy).** Zmienia wiele plików frontendu, więc powinien być przed innymi
   zmianami UI, żeby nie było konfliktów. Daje też lepsze zrzuty ekranu do README.
2. **Szybkie korzyści:** U3.8 (SEO), U2.7 (miniatury), U3.19 (Storybook), U2.1–U2.2
   (obrazy i wydania).
3. **Funkcje, które pomagają sprzedawać szablon:** U3.1 (rabaty), U3.2–U3.3 (VAT
   i faktury), U3.5 (InPost, Pro), U3.9 (konta kupujących).
4. **Skala platformy:** U2.4–U2.6 (obserwowalność i kopie), U3.12 (domeny), U3.7
   (Stripe Connect).

## Decyzje do podjęcia

| ID | Decyzja | Rekomendacja |
|---|---|---|
| P1 | Znaczenie „black and white” | Dwa monochromatyczne schematy: White (jasny) i Black (ciemny), z kolorowymi statusami. Zastępują niebieski motyw szablonu. |
| P2 | Podział Core i Pro | Jak w tabelach: integracje dla polskiego rynku (InPost, KSeF), Stripe Connect, domeny i stos monitoringu w Pro. Reszta w Core, bo przyciąga użytkowników. |
| P3 | Kolejność wobec kroku 10 i wdrożenia demo | Krok 10 jest niezależny i krótki. U1 można zacząć od razu. |
| P4 | Storybook | Tak, po U1. Pokazuje oba motywy i pomaga kupującym. |
