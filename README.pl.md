# Kramio

**Szablon wielotenantowej platformy SaaS e-commerce: Django + DRF, React + Material UI,
Keycloak, Celery/RabbitMQ, PostgreSQL.** Na jego podstawie zbudujesz platformę, na której
wielu sprzedawców prowadzi własne sklepy internetowe. Szablon zawiera panel sprzedawcy,
sklep, checkout, płatności, dostawę cyfrową i konfigurację demo online, z testami i CI.
Model open core: to repozytorium jest na licencji MIT. Opcjonalne
[moduły Pro](#community-i-pro) dodają Stripe, subskrypcje SaaS i stos produkcyjny.

[English version](README.md) · [Uruchomienie](docs/getting-started.md) ·
[Architektura](docs/architecture.md) · [Rozszerzanie](docs/extensions.md) ·
[Przewodniki](docs/README.md)

![Panel sprzedawcy: przegląd sprzedaży](docs/images/panel-overview.png)

Więcej zrzutów ekranu jest w [README po angielsku](README.md).

## Funkcje

- **Wielotenantowość:** organizacje z rolami (Owner, Admin, Manager, Sales, Warehouse,
  Accountant, Viewer), zaproszenia, wiele sklepów w organizacji. Tenanta wybiera serwer,
  a automatyczny test izolacji obejmuje każdy endpoint panelu.
- **Katalog i magazyn:** produkty fizyczne i cyfrowe, warianty, ceny, kategorie, zdjęcia
  w prywatnym magazynie S3 z miniaturami WebP tworzonymi w tle, magazyny, audytowane ruchy
  stanów, rezerwacje, import i eksport CSV produktów, stanów i zamówień.
- **Integracje:** klucze API organizacji z rolą, widoczne raz i zapisane jako skrót (hash);
  podpisane webhooki wychodzące z ponawianiem i historią dostarczeń; dziennik aktywności
  ze wszystkimi zmianami z panelu; eksport i usuwanie danych klienta (RODO) z okresami
  przechowywania.
- **Sklep i checkout:** koszyk gościa, wyszukiwanie i filtr kategorii, checkout w 3
  krokach z VAT, filtry atrybutów produktów i wybór wariantu, konta kupujących z historią zamówień (osobny realm Keycloak), metody dostawy, punkty odbioru i śledzenie przesyłek (punkt rozszerzeń dla przewoźników), kody rabatowe, faktury PDF, przelew, idempotentne składanie zamówień, strona statusu
  zamówienia, e-maile. Osobna aplikacja i host; strony produktów mają Open Graph i JSON-LD
  dla wyszukiwarek i podglądów linków, do tego `robots.txt` i mapy strony.
- **Płatności:** interfejs dostawców z podpisanymi webhookami bez duplikatów, pełne
  i częściowe zwroty, ponowienie i wygasanie nieopłaconych zamówień. W rdzeniu: przelew
  i symulator testowy. W Pro: Stripe.
- **Dostawa cyfrowa:** pliki z wersjami, dostawa po opłaceniu, krótkotrwałe podpisane
  linki, limity i historia pobrań, odebranie dostępu po zwrocie.
- **Panel sprzedawcy:** pulpit z wykresami, zamówienia, klienci, produkty, magazyn,
  ustawienia i branding sklepu; po angielsku i po polsku.
- **Motywy White i Black:** wszystkie kolory są w jednym folderze motywu. Strony używają
  ról i gotowych części, a CI pilnuje tej zasady. Testy sprawdzają kontrast WCAG.
- **Demo online:** sklep demo z danymi, reset co noc, poczta i zaproszenia tylko na
  adresy przykładowe.
- **Jakość:** pytest na PostgreSQL, mypy, Ruff, Vitest, Oxlint, testy end-to-end
  w Playwright, schemat OpenAPI sprawdzany w CI, generowany klient TypeScript, Dependabot.

## Kluczowe decyzje inżynierskie

| Decyzja | Dlaczego |
|---|---|
| **Transakcyjny outbox** dla zdarzeń domenowych | Zdarzenie istnieje tylko wtedy, gdy zmiana biznesowa się zatwierdzi; awaria RabbitMQ nic nie gubi; każdy handler działa raz na zdarzenie. |
| **Idempotencja wszędzie, gdzie płyną pieniądze** | Klucz `Idempotency-Key` w checkoucie, jeden wiersz na zdarzenie webhooka, jedna dostawa na pozycję zamówienia, dwufazowe zwroty. |
| **Blokady wierszy przy współbieżności** | Rezerwacje stanów, zwroty i liczniki pobrań są sprawdzane pod `SELECT … FOR UPDATE`, więc równoległe żądania nie sprzedadzą za dużo ani nie zwrócą za dużo. |
| **Uwierzytelnianie BFF** | Tokeny Keycloak nie trafiają do przeglądarki: Django wykonuje przepływ OIDC z PKCE i trzyma sesję HttpOnly; CSRF przy każdym zapisie. |
| **Wybór tenanta po stronie serwera** | Klient nigdy nie wysyła ID tenanta; każde zapytanie idzie przez `for_tenant()`; test wywołuje każdy endpoint z ID innego tenanta. |
| **Open core przez punkty rozszerzeń** | Pro dodaje dostawców płatności, limity planów, uprawnienia, trasy API i strony UI bez zmian w plikach rdzenia. |
| **Testy mutacyjne zabezpieczeń** | Każde zabezpieczenie (zakres tenanta, CSRF, kontrola kwoty, limity) zostało raz usunięte, żeby potwierdzić, że test się wywraca. |

## Szybki start

Wymagania: Docker Desktop, [`just`](https://just.systems) i Node 26 (do testów end-to-end).

```bash
cp .env.example .env
just up          # panel: http://localhost:8080, sklep: http://shop.localhost:8080
just seed-demo   # sklep demo; logowanie: demo@example.com / kramio-demo
just check       # lint, typy i testy
```

Pełna instrukcja (konta Keycloak, właściciel platformy, wszystkie zadania):
[docs/getting-started.md](docs/getting-started.md) (po angielsku).

## Community i Pro

| | Community (to repozytorium) | Pro |
|---|---|---|
| Licencja | MIT, bezpłatna | Komercyjna: jeden projekt albo bez limitu projektów |
| Panel wielotenantowy, sklep, checkout, dostawa cyfrowa | ✓ | ✓ |
| Interfejs dostawców płatności, przelew, symulator | ✓ | ✓ |
| Stripe (karty, BLIK, Przelewy24), webhooki, zwroty | | ✓ |
| Plany SaaS i limity, subskrypcje Stripe Billing | | ✓ |
| Panel operatora platformy (zawieszanie, indywidualne limity, dziennik audytu) | | ✓ |
| Stos produkcyjny: TLS w Caddy, Keycloak w trybie produkcyjnym, kopie zapasowe | | ✓ |
| Aktualizacje i wsparcie | Społeczność | 12 miesięcy aktualizacji |

Pro nie jest jeszcze w sprzedaży. **Enterprise** (prace na zamówienie, umowy wsparcia):
kontakt przez [profil autora na GitHubie](https://github.com/Vadym-Yarmoshuk).

## Licencja

MIT, zobacz [LICENSE](LICENSE). Kod i licencje zależności zewnętrznych:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). „Django” jest zastrzeżonym znakiem
towarowym Django Software Foundation; Kramio nie jest z nią powiązane.
