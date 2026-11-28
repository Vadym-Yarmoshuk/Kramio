# Projekt koszyka i checkoutu

**Status:** wdrożone API katalogu i koszyka, storefront oraz checkout gościa z wartościami tymczasowymi. Koszyk powiązany z kontem pozostaje do zrobienia.

## Zakres i decyzje

- Koszyk należy do aktywnego sklepu i organizacji. Obecne API przyjmuje UUID sklepu w ścieżce; organizację ustala backend na podstawie sklepu. Nigdy nie przyjmujemy `organization_id` od klienta. UUID zapobiega niejednoznaczności, ponieważ slug sklepu jest unikalny tylko w obrębie organizacji.
- Koszyk gościa identyfikuje losowy, nieprzewidywalny token (co najmniej 256 bitów) w ciasteczku `HttpOnly`, `SameSite=Lax`, `Secure` poza trybem lokalnym. Nazwa ciasteczka powinna uwzględniać UUID sklepu, aby koszyki różnych sklepów nie kolidowały.
- W bazie przechowujemy wyłącznie SHA-256 tokenu. Surowego tokenu nie zapisujemy w bazie, logach ani odpowiedzi API.
- Zmiany koszyka wymagają ochrony CSRF oraz walidacji `Origin`/hosta. Przed publicznym uruchomieniem dodajemy limity żądań i ochronę przed nadużyciami.
- Koszyk zawiera wariant i ilość, nie wiążąc się z ceną zakupu. Subtotal jest orientacyjny i liczony z aktualnej aktywnej ceny w walucie sklepu. Ostateczna cena jest ponownie liczona przy checkout.
- Koszyk nie rezerwuje zapasów. Rezerwacja następuje dopiero w atomowej transakcji checkoutu.

## Modele

`Cart`: organizacja, sklep, hash tokenu gościa, status `active`/`converted`/`expired`, `expires_at`, daty utworzenia i aktualizacji. Pierwsza wersja obsługuje wyłącznie gości; łączenie koszyka po zalogowaniu i własność konta wymagają osobnego projektu.

`CartItem`: koszyk, wariant, ilość dodatnia; unikalność pary koszyk-wariant. Zmiana wariantu lub ilości weryfikuje, że wariant jest aktywny i należy do tego samego sklepu/organizacji.

Nieaktywny koszyk wygasa po 30 dniach. Termin odświeżamy wyłącznie po udanej mutacji. Czyszczenie wygasłych koszyków może być zadaniem okresowym Celery.

## Wstępne API

Prefiks prototypu: `/api/v1/storefront/stores/{store_uuid}/`

- `GET products/` — lista produktów aktywnych i ich aktywnych wariantów z ceną sklepu; paginacja przez `page` i `page_size` (maksymalnie 100).
- `GET products/{product_slug}/` — szczegóły aktywnego produktu w tym sklepie.
- `GET cart/` — pobierz lub utwórz aktywny koszyk; ustawia ciasteczko tokenu oraz CSRF.
- `POST cart/items/` — dodaj wariant i ilość.
- `PATCH cart/items/{item_id}/` — zmień ilość.
- `DELETE cart/items/{item_id}/` — usuń pozycję.
- `DELETE cart/` — opróżnij koszyk.
- `GET images/{image_id}/` — publiczne zdjęcie aktywnego produktu w tym sklepie.

API nie przyjmuje ceny, waluty, organizacji ani sumy od klienta. Każdy endpoint sprawdza sklep, stan wariantu, dodatnią ilość i własność koszyka. Nie ujawniamy, czy zasób z innego tenanta istnieje.

Pierwsza implementacja znajduje się w `backend/apps/carts/`. Publiczne mutacje są chronione standardowym Django CSRF middleware; frontend musi najpierw pobrać token CSRF i wysyłać go w nagłówku `X-CSRFToken`. Ciasteczko tokenu jest odnawiane przy udanych zmianach koszyka. Maksymalna ilość na pozycję wynosi obecnie 9999. Katalog zwraca publiczne adresy zdjęć (`images`) i flagę `available` dla produktu i wariantu, bez liczby sztuk. Zdjęcie jest przesyłane przez `GET images/{image_id}/` tylko dla aktywnego produktu tego sklepu. `POST cart/items/` zwraca 409, gdy fizyczny wariant nie ma wolnego stanu. Pozycja koszyka ma pola `available` i `image_url`. Pole `available` ma wartość `false`, gdy produkt zarchiwizowano lub wyprzedano po dodaniu do koszyka.

Sklep to osobna aplikacja frontendowa (`frontend/src/storefront/`, opis w [frontend.md](frontend.md)) na własnym hoście, w środowisku deweloperskim `http://shop.localhost:8080/store/{store_uuid}/`. Panel linkuje do sklepu przez pole `storefront_url` z API. Sklep obsługuje wyszukiwanie, kategorie, wybór wariantu, koszyk (dodawanie, zmiana ilości, usuwanie) i checkout w trzech krokach (`CheckoutPage.tsx`). Przejście do checkoutu jest wyłączone, gdy w koszyku jest pozycja niedostępna.

## Checkout (wdrożony z wartościami tymczasowymi)

Każdy sklep ma własne ustawienia (`CheckoutSettings`) i metody dostawy (`ShippingMethod`), edytowane w panelu: Sklepy → sklep → „Zamówienia i płatności” oraz „Metody dostawy”. Przy pierwszym odczycie ustawień sklep dostaje wartości startowe z `backend/apps/checkout/config.py`: VAT 23% (ceny brutto), dostawa do PL, kurier 16,99 i paczkomat 12,99 (darmowa od 200), przykładowe dane do przelewu z terminem 7 dni, regulamin w wersji `1`, odstąpienie 14 dni. Ceny dostawy są w walucie sklepu, więc checkout działa w każdej walucie. Zamówienie zapisuje kopię nazwy metody dostawy (`shipping_method_name`) i stawki VAT (`tax_rate_percent`), więc późniejsze zmiany ustawień nie zmieniają starych zamówień. Checkout jest niedostępny, gdy sklep nie ma żadnej metody płatności, a koszyk z produktem fizycznym nie ma aktywnej metody dostawy.

API (prefiks `/api/v1/storefront/stores/{store_uuid}/`):

- `GET checkout/options/` — metody dostawy z kosztem dla bieżącego koszyka, metody płatności, VAT, wymagania adresu.
- `POST checkout/` — nagłówek `Idempotency-Key` (UUID) i CSRF. Tworzy zamówienie `confirmed` z płatnością `pending`, rezerwuje stan, oznacza koszyk jako `converted`, usuwa ciasteczko koszyka i zwraca `access_token`. Powtórzenie z tym samym kluczem i z tego samego koszyka zwraca to samo zamówienie (200); z innego koszyka zwraca 409.
- `GET orders/{order_id}/` — nagłówek `X-Order-Token`. Token to HMAC z identyfikatora zamówienia; nie jest zapisany w bazie. Strona zamówienia trzyma go we fragmencie URL (`#token=`), którego przeglądarka nie wysyła do serwera.
- `POST orders/{order_id}/simulate-payment/` — tylko gdy `CHECKOUT_FAKE_PAYMENTS=1` (domyślnie w trybie debug). Zastępuje powrót i webhook operatora płatności.
- Panel: `POST /api/v1/orders/{order_id}/mark-paid/` — pracownik potwierdza przelew (Owner, Admin, Manager, Accountant).

Walidacja: e-mail, imię, nazwisko, akceptacja regulaminu; dla produktów fizycznych metoda dostawy i adres w PL z kodem `00-000`; NIP z sumą kontrolną, gdy klient chce fakturę. Produkty cyfrowe nie wymagają dostawy ani adresu.

Zdarzenia: `order.placed` (e-mail z potwierdzeniem i danymi do przelewu), `order.paid` (e-mail „Payment received”), `payment.failed`, `order.status_changed`. Zamówienie z checkoutu nie może przejść do `processing` ani `shipped` bez płatności. Anulowanie zwalnia rezerwację i anuluje oczekującą płatność.

Znane ograniczenia: brak ponowienia nieudanej płatności (klient kontaktuje się ze sklepem), brak automatycznego anulowania nieopłaconych zamówień, brak stawek VAT per produkt, faktury nie są generowane (zapisujemy tylko żądanie i NIP).

## Granice checkoutu (przed produkcją)

Checkout nie może obsługiwać prawdziwej sprzedaży, dopóki nie zastąpimy wartości tymczasowych decyzjami o podatkach i wysyłce, nie podłączymy operatora płatności oraz nie zaplanujemy obsługi płatności oczekującej i nieudanej. Kwota pokazywana klientowi musi odpowiadać tym regułom.

Docelowo checkout powinien być idempotentny: w transakcji blokuje aktywny koszyk, ponownie pobiera ceny, waliduje klienta i adresy, zapisuje migawki w zamówieniu, atomowo rezerwuje fizyczny stan i oznacza koszyk jako `converted`. Powtórzenie tego samego żądania nie może utworzyć drugiego zamówienia. Cyfrowe pozycje nie rezerwują stanów magazynowych.

## Kolejność wdrożenia

1. Uruchomić regresyjne testy zamówień na PostgreSQL w Dockerze.
2. Dodać modele koszyka, migrację i testy ograniczeń.
3. Dodać publiczny katalog oraz API koszyka z walidacją CSRF, ciasteczka i tenanta.
4. Pokryć testami token, izolację sklepów/tenantów, ceny, wygasanie i ilości.
5. Zbudować storefront po ustaleniu zakresu UX.
6. Uzgodnić podatki, wysyłkę i płatności, a następnie zaimplementować transakcyjny checkout.
