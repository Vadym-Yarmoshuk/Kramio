# Codex Task: Implementacja modułu Identity & SSO dla Commerce Platform

## 1. Rola i sposób pracy

Działaj jako Senior Software Architect oraz Senior Django / React / DevOps Engineer.

Twoim zadaniem jest zaprojektowanie i zaimplementowanie kompletnego modułu Identity dla wielodostępnej platformy SaaS Commerce Platform.

Nie ograniczaj się do przedstawienia planu ani przykładowego kodu. Pracuj bezpośrednio w istniejącym repozytorium: analizuj strukturę, twórz i modyfikuj pliki, implementuj funkcjonalność, uruchamiaj testy i naprawiaj błędy.

Pracuj autonomicznie. Nie pytaj o potwierdzenie każdej decyzji technicznej. Jeśli brakuje szczegółów, przyjmuj bezpieczne i rozsądne rozwiązania zgodne z wymaganiami poniżej. Nie zmieniaj istniejących decyzji architektonicznych bez uzasadnienia.

Przed implementacją:
1. Przeanalizuj całe repozytorium.
2. Sprawdź istniejące modele, aplikacje, konfigurację, Docker Compose, zależności i testy.
3. Zidentyfikuj istniejące rozwiązania, które można wykorzystać.
4. Przygotuj krótki plan implementacji.
5. Następnie rozpocznij pracę.

Nie usuwaj istniejącej funkcjonalności bez uzasadnienia.

## 2. Kontekst projektu

Budujemy wielodostępną platformę SaaS Commerce Platform obsługującą produkty fizyczne i cyfrowe.

Architektura:
- Modular Monolith.
- Monorepo.
- Django + Django REST Framework.
- PostgreSQL.
- React + TypeScript + Vite.
- Redis.
- RabbitMQ.
- Celery.
- Keycloak.
- Docker Compose.
- Nginx.
- RustFS (S3-compatible) w środowisku developerskim.
- OpenTelemetry.

Wielodostępność:
- Jeden współdzielony PostgreSQL.
- Jeden współdzielony schemat.
- Wiele niezależnych organizacji (tenants).
- Dane tenantowe izolowane przez backend i PostgreSQL Row Level Security.
- Użytkownik może należeć do wielu organizacji.
- Uprawnienia są definiowane w Commerce Platform, a nie przez zewnętrznego dostawcę tożsamości.

## 3. Zatwierdzona decyzja dotycząca SSO

Implementujemy SSO opcja 1:

**Commerce Platform jest klientem OIDC. Keycloak pełni funkcję centralnego Identity Provider.**

Dostawcy logowania:
1. Keycloak — lokalne konta i logowanie.
2. Google — federacja przez Keycloak.
3. Microsoft Entra ID — federacja przez Keycloak.

Przepływ:

User → React → Django BFF → Keycloak → Google/Microsoft → Keycloak → Django BFF → Commerce Platform.

Google i Microsoft NIE są bezpośrednimi klientami OIDC aplikacji Django. Wszystkie logowania zewnętrzne przechodzą przez Keycloak.

Django odpowiada za:
- lokalny profil i principal aplikacyjny powiązany z tożsamością Keycloak;
- sesje aplikacji;
- organizacje i członkostwa;
- platformowe uprawnienia Django oraz role tenantowe zapisane w Membership;
- wybór aktywnej organizacji;
- kontrolę dostępu do danych tenantowych.

Keycloak odpowiada za:
- kanoniczne konta tożsamości użytkowników;
- uwierzytelnianie;
- hasła;
- MFA;
- federację Google;
- federację Microsoft;
- zarządzanie sesją SSO;
- wydawanie tokenów OIDC.

## 4. Wymagania dotyczące architektury Identity

Utwórz aplikację:

`backend/apps/identity/`

Proponowana struktura:

```text
identity/
  models/
    __init__.py
    user.py
    external_identity.py
    session.py
    login_attempt.py
  services/
    oidc.py
    identity_mapping.py
    account_provisioning.py
    session_service.py
  api/
    serializers.py
    views.py
    urls.py
    permissions.py
  middleware/
    authentication.py
  security/
    cookies.py
    csrf.py
    tokens.py
  tasks.py
  admin.py
  tests/
    test_oidc.py
    test_identity_mapping.py
    test_sessions.py
    test_security.py
```

Dostosuj strukturę do istniejącego repozytorium, jeśli posiada ono już ustalone konwencje.

Identity musi być oddzielone od modułów:
- organizations;
- tenancy;
- stores.

Nie umieszczaj logiki organizacji i członkostw w aplikacji Identity.

## 5. Modele Django

### 5.1. User

Zaimplementuj własny model użytkownika oparty na `AbstractUser`.

Wymagania:
- UUID jako primary key.
- Email jako zweryfikowany atrybut kontaktowy, nie klucz tożsamości ani lokalny login Django.
- Display name.
- Avatar URL.
- Email verified.
- Is active.
- Is platform staff.
- Created at.
- Updated at.

Ustaw poprawnie `AUTH_USER_MODEL`.

Nie używaj ID z Keycloak jako primary key lokalnego użytkownika.
Użytkownicy aplikacji logują się przez Keycloak; lokalne hasło Django ma być nieużywalne. Lokalny rekord User jest projekcją/principalem aplikacji potrzebnym do relacji domenowych, audytu i sesji Django.

Nie zakładaj, że email jest globalnie wiarygodnym identyfikatorem zewnętrznej tożsamości.

### 5.2. ExternalIdentity

Pola:
- UUID primary key.
- FK do User.
- Provider: keycloak, google, microsoft.
- Issuer.
- Subject.
- Email at login.
- Email verified at login.
- Provider username.
- Created at.
- Last login at.

Krytyczny constraint:

`UNIQUE(issuer, subject)`

Tożsamość zewnętrzna musi być identyfikowana przez parę `(iss, sub)`.

Nigdy nie łącz automatycznie kont wyłącznie na podstawie adresu e-mail.

Uwaga: jeśli wszystkie logowania są federowane przez Keycloak, issuerem w tokenie Django będzie issuer Keycloak, również dla logowania przez Google i Microsoft. Provider może być zapisywany jako informacja pomocnicza, jeśli można go wiarygodnie ustalić.

### 5.3. IdentitySession

Pola:
- UUID.
- User FK.
- Keycloak session ID.
- Created at.
- Last seen at.
- Expires at.
- Revoked at.
- IP address.
- User agent.

Sesje aplikacji przechowuj po stronie serwera.

Nie zapisuj tokenów OIDC w modelu sesji jako zwykłego tekstu.

Jeżeli przechowywanie refresh tokenów okaże się konieczne, zastosuj szyfrowanie i ogranicz dostęp. Preferuj architekturę, która nie wymaga przechowywania tokenów po stronie przeglądarki.

### 5.4. LoginAttempt

Pola:
- UUID.
- Provider hint.
- Success.
- Failure code.
- IP address.
- User agent.
- Created at.

Nie zapisuj haseł, kodów autoryzacyjnych, access tokenów ani refresh tokenów.

### 5.5. Modele organizacyjne

Jeśli jeszcze nie istnieją, utwórz w aplikacji `organizations`:
- Organization.
- Membership.
- Invitation.

Membership:
- UUID.
- Organization FK.
- User FK.
- `role` jako pole z kontrolowanymi wartościami, np. OWNER, ADMIN, MANAGER, SALES, WAREHOUSE, ACCOUNTANT, VIEWER.
- Status: invited, active, suspended.
- Joined at.
- Created at.

Nie twórz osobnej tabeli `Role` na start. Dodaj ją dopiero, jeśli wymaganiem produktu będą konfigurowalne role tworzone przez klientów.

Constraint:

`UNIQUE(organization, user)`

Nie twórz globalnego pola `user.role`. Rola zależy od organizacji.

Invitation:
- UUID.
- Organization FK.
- Email.
- `role` z tych samych kontrolowanych wartości co Membership.
- Token hash.
- Expires at.
- Accepted at.
- Created by.
- Created at.

Token zaproszenia przechowuj w postaci hasha, nie plaintext.

## 6. Keycloak — konfiguracja i Docker Compose

Dodaj Keycloak do istniejącego Docker Compose.

Wymagania:
- Oficjalny obraz Keycloak.
- Tryb developerski dla lokalnego developmentu.
- PostgreSQL jako baza danych Keycloak w konfiguracji produkcyjnej.
- Health checks.
- Persistent storage, gdzie jest potrzebny.
- Konfiguracja przez environment variables.
- Bez sekretów w repozytorium.

Nie używaj w produkcji developerskiego trybu Keycloak.

Utwórz importowalną konfigurację realm:

`infrastructure/keycloak/realm-commerce-platform.json`

Realm:

`commerce-platform`

Client:

`commerce-platform-bff`

Konfiguracja klienta:
- OpenID Connect.
- Confidential client.
- Client authentication ON.
- Standard Flow ON.
- Direct Access Grants OFF.
- Implicit Flow OFF.
- PKCE S256.
- Strict redirect URIs.
- Brak wildcard redirect URI.
- Brak wildcard Web Origins.
- Client secret tylko po stronie backendu.

Przykładowy callback:

`https://app.example.com/api/v1/identity/auth/oidc/callback/`

Dodaj placeholdery i dokumentację konfiguracji:
- Google Identity Provider.
- Microsoft Entra ID Identity Provider.

Nie umieszczaj prawdziwych client secrets w realm JSON.

Skonfiguruj:
- login with email;
- brute force detection;
- wymaganie HTTPS w produkcji;
- rozsądne czasy życia tokenów i sesji;
- reset hasła;
- weryfikację email.

Google:
- OIDC.
- Scopes: openid profile email.

Microsoft:
- OIDC.
- Domyślnie konta organizacyjne Microsoft Entra ID.
- Udokumentuj, jak rozszerzyć konfigurację o konta prywatne Microsoft.

Dodaj instrukcję konfiguracji redirect URI u obu dostawców.

## 7. OIDC — implementacja backendu

Użyj dojrzałej biblioteki OIDC/OAuth kompatybilnej z Django.

Nie implementuj samodzielnie kryptografii, walidacji podpisów ani całego protokołu.

Flow:

1. GET login.
2. Generowanie kryptograficznie bezpiecznych state i nonce.
3. Generowanie code_verifier.
4. Wyliczenie code_challenge metodą S256.
5. Przekierowanie do Keycloak Authorization Endpoint.
6. Obsługa callback.
7. Walidacja state.
8. Wymiana authorization code na tokeny.
9. Walidacja ID token.
10. Sprawdzenie issuer.
11. Sprawdzenie audience.
12. Sprawdzenie azp, jeżeli wymagane.
13. Sprawdzenie exp.
14. Sprawdzenie iat.
15. Sprawdzenie nonce.
16. Weryfikacja podpisu przez JWKS.
17. Odczyt `(iss, sub)`.
18. Identity mapping.
19. Kontrolowany provisioning.
20. Utworzenie sesji Django.
21. Rotacja identyfikatora sesji.
22. Ustawienie bezpiecznego cookie.
23. Przekierowanie do frontendowej aplikacji.

Wymagania:
- Authorization Code Flow.
- PKCE S256.
- Brak Implicit Flow.
- Brak Resource Owner Password Credentials.
- Brak tokenów w localStorage.
- Brak tokenów w sessionStorage.
- Ścisła allowlista redirect URI.
- Ochrona przed replay.
- Ochrona przed open redirect.
- Obsługa rotacji kluczy JWKS.
- Poprawna obsługa błędów OIDC.

Nie ufaj claims przed zweryfikowaniem tokenu.

Nie używaj email jako identyfikatora ExternalIdentity.

Provisioning i utworzenie ExternalIdentity muszą być atomowe. Obsłuż równoczesne pierwsze logowania i naruszenie unique constraint.

## 8. Provisioning i reguły kont

Przy pierwszym logowaniu:

1. Szukaj ExternalIdentity po `(issuer, subject)`.
2. Jeśli istnieje — pobierz powiązanego User.
3. Jeśli nie istnieje — sprawdź, czy istnieje konto z tym samym email.
4. Jeśli konto istnieje — NIE łącz automatycznie.
5. Wymagaj jawnego, bezpiecznego procesu linkowania kont.
6. Jeśli konta nie ma — utwórz lokalnego User.
7. Utwórz ExternalIdentity.
8. Nie twórz automatycznie organizacji.
9. Nie przyznawaj dostępu do istniejących organizacji bez członkostwa.

Obsłuż przypadki:
- konto nowe;
- konto już istnieje;
- konto zawieszone;
- email niezweryfikowany;
- istniejące zaproszenie;
- brak organizacji;
- kilka równoczesnych callbacków.

Domyślnie użytkownik może mieć konto bez żadnej organizacji, ale nie może wtedy odczytywać danych tenantowych.

## 9. Django API

Prefix:

`/api/v1/identity/`

Zaimplementuj:

| Method | Endpoint | Opis |
|---|---|---|
| GET | /auth/login/ | Rozpoczęcie logowania |
| GET | /auth/login/google/ | Logowanie przez Google |
| GET | /auth/login/microsoft/ | Logowanie przez Microsoft |
| GET | /auth/oidc/callback/ | OIDC callback |
| POST | /auth/logout/ | Logout |
| GET | /auth/me/ | Aktualny użytkownik |
| GET | /auth/sessions/ | Aktywne sesje |
| DELETE | /auth/sessions/{id}/ | Unieważnienie sesji |
| POST | /auth/sessions/revoke-all/ | Unieważnienie wszystkich sesji |
| GET | /auth/organizations/ | Organizacje użytkownika |
| POST | /auth/organizations/select/ | Wybór organizacji |
| GET | /auth/providers/ | Dostępni providerzy |
| POST | /auth/account-links/ | Rozpoczęcie linkowania kont |
| DELETE | /auth/account-links/{id}/ | Odłączenie konta |

Dodaj:
- serializers;
- permissions;
- walidację;
- obsługę błędów;
- OpenAPI schema;
- testy API.

Endpointy wymagające uwierzytelnienia muszą sprawdzać sesję oraz aktualne członkostwo.

Nie zwracaj tokenów OIDC do frontendu.

## 10. Multi-tenancy

Identity musi być zintegrowane z modułami organizations i tenancy.

Reguły:

- Jeden User może należeć do wielu Organization.
- Aktywna organizacja jest przechowywana po stronie serwera.
- Każde żądanie tenantowe sprawdza aktywne Membership.
- Nie ufaj organization_id z body requestu.
- Nie ufaj samemu nagłówkowi X-Tenant-ID.
- Nie pozwól na dostęp do zasobów innej organizacji przez podmianę UUID.
- Role i permissions pochodzą z Commerce Platform.
- Google/Microsoft/Keycloak nie nadają ról tenantowych.

Dodaj mechanizm:
- resolve_active_organization;
- tenant context;
- membership validation;
- tenant-scoped querysets;
- permission checks.

PostgreSQL RLS:

Włącz RLS dla tabel tenantowych.

Przykładowa polityka:

```sql
ALTER TABLE catalog_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE catalog_products FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_products
ON catalog_products
USING (
    organization_id =
    NULLIF(
        current_setting('app.current_organization_id', true),
        ''
    )::uuid
)
WITH CHECK (
    organization_id =
    NULLIF(
        current_setting('app.current_organization_id', true),
        ''
    )::uuid
);
```

Kontekst ustawiaj transakcyjnie przez `set_config(..., true)`.

Zadbaj, aby:
- połączenia PostgreSQL nie przenosiły kontekstu pomiędzy żądaniami;
- rola DB aplikacji nie miała BYPASSRLS;
- role migracyjne były oddzielone od runtime;
- zadania Celery jawnie otrzymywały organization_id;
- cache keys zawierały tenant ID;
- testy weryfikowały brak dostępu cross-tenant.

Nie zakładaj, że middleware i RLS same wystarczą. Weryfikuj także uprawnienia na poziomie domeny.

## 11. Sesje i bezpieczeństwo przeglądarki

Zaimplementuj serwerową sesję Django, np. backend Redis.

Cookie:

`__Host-commerce_session`

Właściwości:
- Secure.
- HttpOnly.
- SameSite=Lax.
- Path=/.
- Bez Domain.
- Rotacja po logowaniu.

Wymagania:
- CSRF protection dla operacji zmieniających stan.
- CORS ograniczony do znanych originów.
- Brak wildcard origin z credentials.
- Logout unieważnia sesję.
- Możliwość unieważnienia sesji przez użytkownika.
- Absolute i idle timeout.
- Brak sekretów w logach.
- Rate limiting.
- Audit logging.
- Ochrona przed session fixation.
- Ochrona przed session replay.
- Bezpieczna obsługa logout z Keycloak.

Nie przechowuj tokenów OIDC w cookies dostępnych dla JavaScript.

## 12. React + TypeScript

Dodaj interfejs logowania, dopasowany do istniejącego design systemu.

Przyciski:
- Continue with Keycloak / Email.
- Continue with Google.
- Continue with Microsoft.

Frontend nie implementuje OIDC.

Logowanie realizuje przekierowanie do backendu.

Po powrocie:
- pobierz `/auth/me/`;
- pobierz dostępne organizacje;
- umożliw użytkownikowi wybranie organizacji;
- obsłuż brak organizacji;
- obsłuż sesję wygasłą;
- obsłuż brak uprawnień;
- dodaj logout.

Użyj istniejących bibliotek projektu. Jeśli ich brak, rekomendowane:
- TanStack Query;
- React Router;
- Zustand tylko dla lekkiego stanu UI;
- React Hook Form;
- Zod.

Nie implementuj autoryzacji wyłącznie w React. Backend zawsze musi ją weryfikować.

## 13. Konfiguracja i sekrety

Dodaj zmienne środowiskowe:

```env
OIDC_ISSUER=
OIDC_CLIENT_ID=commerce-platform-bff
OIDC_CLIENT_SECRET=
OIDC_REDIRECT_URI=

SESSION_COOKIE_NAME=__Host-commerce_session
SESSION_COOKIE_SECURE=True
SESSION_COOKIE_HTTPONLY=True
SESSION_COOKIE_SAMESITE=Lax

REDIS_URL=
```

Nie commituj sekretów.

Utwórz `.env.example` z pustymi placeholderami.

Dodaj dokumentację:
- uruchomienia Keycloak;
- importowania realm;
- tworzenia klienta;
- konfiguracji Google;
- konfiguracji Microsoft;
- lokalnego developmentu;
- konfiguracji produkcyjnej;
- rotacji sekretów;
- procedury odzyskiwania dostępu.

## 14. Testy

Napisz testy jednostkowe, integracyjne i API.

Obowiązkowe scenariusze:

### OIDC
- poprawne logowanie;
- niepoprawny state;
- niepoprawny nonce;
- wygasły token;
- nieprawidłowy issuer;
- nieprawidłowa audience;
- niepoprawny podpis;
- brak PKCE;
- ponowne użycie authorization code;
- niepoprawny callback URL.

### Identity
- istniejąca ExternalIdentity;
- pierwsze logowanie;
- konflikt email;
- konto zawieszone;
- równoczesne pierwsze logowanie;
- bezpieczne linkowanie kont;
- odłączenie providerów.

### Sesje
- utworzenie sesji;
- rotacja ID;
- logout;
- revoke all;
- wygasanie sesji;
- unieważnienie sesji.

### Multi-tenancy
- użytkownik A nie widzi danych organizacji B;
- brak aktywnej organizacji blokuje dostęp;
- zawieszone Membership blokuje dostęp;
- podmiana organization_id nie daje dostępu;
- RLS blokuje cross-tenant read;
- RLS blokuje cross-tenant write;
- zadanie Celery wymaga poprawnego tenant context.

Nie pomijaj testów bezpieczeństwa tylko dlatego, że testy jednostkowe przechodzą.

## 15. Jakość implementacji

Wymagania:
- Type hints.
- Czytelne nazewnictwo.
- Małe, odpowiedzialne za jedną rzecz serwisy.
- Brak nadmiernego sprzężenia między modułami.
- Transakcje bazodanowe w krytycznych operacjach.
- Bezpieczna obsługa wyjątków.
- Logi strukturalne.
- Brak sekretów w logach.
- OpenAPI.
- Migracje Django.
- Testy.
- README.
- Zgodność z istniejącymi konwencjami repozytorium.

Nie generuj wielkich plików z całą logiką w jednym miejscu.

Nie implementuj własnego Authorization Server.

Nie dodawaj mikroserwisów.

Nie zmieniaj modular monolith na microservices.

## 16. Sposób realizacji zadania

Podziel pracę na fazy:

**Faza A — analiza repozytorium**
- Sprawdź strukturę.
- Zidentyfikuj istniejące moduły.
- Przygotuj plan.
- Wskaż konflikty architektoniczne.

**Faza B — backend**
- Modele.
- Migracje.
- OIDC.
- Identity mapping.
- Provisioning.
- Sesje.
- API.
- Security.

**Faza C — Keycloak i Docker**
- Docker Compose.
- Realm.
- Client.
- Dokumentacja Google i Microsoft.
- Health checks.

**Faza D — multi-tenancy**
- Membership.
- Active organization.
- Tenant context.
- RLS.
- Permissions.

**Faza E — frontend**
- Login.
- Logout.
- User session.
- Organization selector.
- Error handling.

**Faza F — testy i dokumentacja**
- Testy jednostkowe.
- Testy integracyjne.
- Testy izolacji tenantów.
- Dokumentacja uruchomienia.

Po każdej fazie:
1. Uruchom odpowiednie testy.
2. Napraw błędy.
3. Sprawdź migracje.
4. Zaktualizuj dokumentację.
5. Przedstaw krótkie podsumowanie.

Jeśli nie możesz uruchomić testu z powodu braku sekretów lub zewnętrznej konfiguracji, jasno to zaznacz. Nie deklaruj sukcesu testu, którego faktycznie nie wykonałeś.

## 17. Definition of Done

Moduł Identity uznaj za gotowy dopiero, gdy:

- [ ] Django ma własny model User.
- [ ] Istnieje ExternalIdentity z unikalnością `(issuer, subject)`.
- [ ] Keycloak działa w Docker Compose.
- [ ] Realm można zaimportować z repozytorium.
- [ ] Działa lokalne logowanie Keycloak.
- [ ] Działa federacja Google.
- [ ] Działa federacja Microsoft.
- [ ] OIDC Authorization Code + PKCE działa.
- [ ] Callback weryfikuje wszystkie wymagane claims.
- [ ] Django tworzy i unieważnia sesje.
- [ ] Frontend nie przechowuje tokenów OIDC.
- [ ] Istnieje endpoint `/auth/me/`.
- [ ] Użytkownik może należeć do wielu organizacji.
- [ ] Można wybrać aktywną organizację.
- [ ] Backend sprawdza Membership.
- [ ] PostgreSQL RLS chroni dane tenantowe.
- [ ] Testy cross-tenant przechodzą.
- [ ] Dokumentacja pozwala uruchomić moduł od zera.
- [ ] Testy automatyczne przechodzą.

## 18. Końcowy raport

Po zakończeniu pracy przedstaw:

1. Podsumowanie wykonanej implementacji.
2. Architekturę utworzonych komponentów.
3. Listę nowych plików.
4. Listę zmodyfikowanych plików.
5. Migracje i sposób ich uruchomienia.
6. Instrukcję uruchomienia Keycloak.
7. Instrukcję konfiguracji Google.
8. Instrukcję konfiguracji Microsoft.
9. Zmienne środowiskowe do uzupełnienia.
10. Wyniki testów — z rozróżnieniem testów uruchomionych i nieuruchomionych.
11. Znane ograniczenia.
12. Kolejne zalecane zadania.

**Najważniejsza zasada: bezpieczeństwo izolacji tenantów i poprawność OIDC mają wyższy priorytet niż szybkość implementacji. Nie zostawiaj pozornie działających, ale niezabezpieczonych ścieżek logowania lub autoryzacji.**
## 19. Uwagi architektoniczne przed implementacją

1. **To jest logowanie do Commerce Platform, a nie własny serwer SSO.** W tym wariancie Keycloak jest zewnętrznym dostawcą OIDC, a Django jest klientem OIDC i aplikacyjnym BFF. Nie implementujemy endpointów OIDC dla aplikacji klientów.
2. **Doprecyzuj przepływ przeglądarki.** Przeglądarka rozpoczyna logowanie przez nawigację do endpointu Django (`/auth/login/`); Django generuje i zapisuje `state`, `nonce` oraz `code_verifier` po stronie serwera, po czym przekierowuje przeglądarkę do Keycloak. React nie pośredniczy w wymianie kodu ani tokenów.
3. **PKCE wraz z klientem confidential jest poprawne.** Zachowaj `code_verifier` po stronie serwera, zwiąż transakcję logowania z sesją przeglądarki i sprawdź jednorazowość oraz termin ważności `state`/`nonce`. Callback musi odrzucać brakujące lub powtórzone parametry.
4. **Przyciski Google/Microsoft to tylko wybór federacji w Keycloak.** Endpointy te powinny przekierować przez ten sam OIDC client i używać skonfigurowanego `kc_idp_hint`; nie powinny uruchamiać osobnych konfiguracji OIDC w Django. Nie ufaj nazwie providera zwróconej przez klienta.
5. **Rozdziel sesję aplikacji i sesję Keycloak.** Logout musi unieważnić lokalną sesję, a zachowanie SSO po stronie Keycloak powinno być jawnie określone (lokalny logout czy także RP-initiated logout z poprawnym `post_logout_redirect_uri` i wymaganym `id_token_hint`). Nie obiecuj wylogowania z Google/Microsoft, jeśli Keycloak nie obsługuje tego jako osobnego przepływu.
6. **Nie przechowuj aktywnej organizacji jako trwałego atrybutu użytkownika.** Użytkownik może mieć różne konteksty w wielu kartach/przeglądarkach. Przechowuj wybór w sesji lub wymagaj kontekstu dla żądania; każdorazowo ponownie sprawdzaj aktywne członkostwo. Przy zmianie organizacji odśwież kontekst i unieważnij dane cache po stronie klienta.
7. **RLS wymaga precyzyjnego zakresu.** Określ, które tabele są tenantowe, jak działają zadania bez tenant-a i operacje platformowe, oraz zapewnij, że `set_config(..., true)` i zapytania wykonują się w tej samej transakcji. RLS nie zastępuje kontroli dostępu w Django. Nie włączaj go hurtowo bez migracji i testów na roli DB używanej przez aplikację.
8. **Nie twórz ponownie istniejących modułów.** Specyfikacja główna opisuje już `organizations`, członkostwa i endpointy organizacji. Najpierw zintegruj Identity z tymi modułami; nie generuj drugiego modelu Organization/Membership ani konkurencyjnego endpointu wyboru organizacji.
9. **Dopasuj frontend do zatwierdzonego stosu.** Główna specyfikacja wskazuje Material UI. Użyj MUI dla ekranu logowania i selektora organizacji; nie wprowadzaj Tailwind/shadcn.
10. **Uściślij model użytkownika.** Django `AbstractUser` domyślnie wiąże unikalność loginu z `username`. Jeśli email ma być loginem, określ `USERNAME_FIELD`, managera, unikalność i normalizację emaila oraz politykę dla niezweryfikowanych adresów. Email nie może być automatycznym kluczem do łączenia tożsamości.
11. **Ogranicz zakres pierwszej implementacji.** Wymóg kompletnego modułu obejmuje OIDC, sesje, zaproszenia/linkowanie kont, RLS, Keycloak, federację dwóch providerów i frontend. Zrealizuj to etapami; Google/Microsoft i self-service account linking mogą być późniejszym etapem po bezpiecznym lokalnym logowaniu OIDC. Nie oznaczaj całości jako gotowej, jeśli brakuje konfiguracji providerów lub testów integracyjnych.

Decyzja po przeglądzie architektury: Keycloak jest kanonicznym dostawcą tożsamości i przechowuje konta logowania, hasła, MFA oraz federację Google/Microsoft. Django nadal ma lokalny User jako profil/principal aplikacyjny i wiąże go z Keycloak przez zweryfikowane `(issuer, subject)`; Django nie kopiuje ani nie weryfikuje haseł Keycloak. Django Groups/permissions pozostają źródłem uprawnień platformowych, a role i członkostwa tenantowe należą do Django Membership. Keycloak group/role claims nie nadają automatycznie uprawnień ani dostępu do tenantów. Konto Root musi być jawnie powiązane z konkretną tożsamością Keycloak i promowane lokalnie przez bootstrap; nie wolno nadawać go z claimu.

W lokalnym realmie znajduje się jawnie oznaczony, publiczny sekret klienta wyłącznie do developmentu, aby import działał bez dodatkowych kroków. Sekret ten nie może być użyty poza lokalnym środowiskiem. Konfiguracja produkcyjna musi dostarczyć osobny sekret przez bezpieczny secret store i włączyć HTTPS oraz weryfikację email.

### Grupy i początkowy root

W ramach fundamentów utwórz idempotentnie grupy Django `Root`, `Admin` i `User` z jawnie przypisanymi uprawnieniami. `Root` oznacza właściciela platformy i ma pełny dostęp do wszystkich organizacji i tenantów przez `is_superuser=True`; konto chronić MFA, gdy będzie dostępne, i audytować jego wrażliwe operacje. Nowo provisionowane konto zewnętrzne dostaje wyłącznie `User`. Konto root utwórz osobną, jednorazową komendą bootstrap z danymi podanymi przez operatora; ustaw `is_superuser=True`, `is_staff=True` i przypisz `Root`. Nie dodawaj domyślnego hasła, konta root do fixture ani automatycznego nadawania uprzywilejowanych grup na podstawie claims IdP. `Admin` oznacza wyłącznie administrację platformą; administratorzy i pracownicy organizacji są określani rolą Membership. Używaj wbudowanych tabel Django Group/Permission dla grup globalnych; rola organizacyjna należy do Membership i jest odrębna od platformowego Root. Przetestuj idempotencję bootstrapu oraz granice uprawnień.
