# Stage 33A — pierwsza próba autentycznego modelu

30 listopada 2026, Warszawa. Codex CLI 0.172.0-alpha.2 zgłosił
`Logged in using ChatGPT`. Dwie próby `codex exec` w trybie read-only
zakończyły się przed pierwszą odpowiedzią modelem. Komunikat:

```text
Error: failed to initialize in-process app-server client: Read-only file system (os error 30)
```

W pilocie wykonano jedną rzeczywistą analizę przez interaktywny model OpenAI
Codex tej sesji. Dokładny identyfikator wdrożenia nie jest udostępniony.
Model otrzymał zapisane publiczne dane Binance USDⓈ-M Futures. Wykonał dwa
badania w Pythonie, wybrał prognozy i przygotował JSON ręcznym mostem.
To pojedynczy wariant A. Pochodzenie odpowiedzi jest poświadczone w zapisie
sesji. Łańcuch dziennika potwierdza treść i kolejność przyjętych zapisów.

## Dochodzenie

1. Czy ruch z pięciu minut potwierdzały oba kontrakty i agresywny wolumen?
   ETH +0,1174%, udział agresywnego kupna 58,73%. BTC +0,00034%, udział
   46,20%. Dane wspierały krótkie odbicie ETH, bez potwierdzenia przez BTC.
2. Czy okno 30 minut przeczy ekstrapolacji odbicia? BTC −0,1735%, ETH
   −0,0325%, korelacja minutowych zwrotów 0,903. Wspólny spadek w szerszym
   oknie przemawiał za ostrożnością. Próbki są małe i zależne.

Model ocenił scenariusze odbicia prowadzonego przez ETH, kontynuacji spadku
i konsolidacji. Cztery warunkowe wejścia miały ujemny szacowany PnL netto,
więc wybrał WAIT. Szacunki prawdopodobieństw są ocenami modelu.

| Kontrakt | Min | UP/DOWN/FLAT (%) | Zwrot oczekiwany (%) |
|---|---:|---|---:|
| BTC | 1 | 30/27/43 | +0,008 |
| BTC | 5 | 30/42/28 | −0,035 |
| BTC | 15 | 30/48/22 | −0,085 |
| BTC | 60 | 34/54/12 | −0,150 |
| ETH | 1 | 39/26/35 | +0,027 |
| ETH | 5 | 38/35/27 | +0,012 |
| ETH | 15 | 30/49/21 | −0,075 |
| ETH | 60 | 33/54/13 | −0,140 |

## Kolejność i wykonanie

- Obserwacja dostępna 20:31:10.795.
- Dochodzenie od 20:31:17.973 do 20:31:44.536, czyli 26,563 s.
- Przyjęcie 20:31:44.593, 33,798 s od dostępności obserwacji.
- Pierwsze dopuszczalne wykonanie 20:31:44.594. Pierwsza odebrana ramka
  zawierała kwotowania powstałe przed przyjęciem, więc nie mogła wykonać planu.
- Hipotetyczny BTC LONG wszedł 20:31:46.472, 1,879 s od przyjęcia.
  Wyjście po unieważnieniu planu nastąpiło 20:32:17.977.
- Portfel PAPER pozostał w gotówce, saldo 1000 USDT, PnL netto 0 USDT.
  BTC LONG jako osobna alternatywa dał −0,271492 USDT netto, w tym
  0,099914 USDT prowizji. Spread i poślizg były zawarte w cenach wypełnienia.
  Pozostałe trzy plany wygasły bez wypełnienia.
- BTC po minucie −0,05634% (DOWN wobec prognozowanego FLAT).
  ETH −0,01105% (FLAT wobec prognozowanego UP).
- Po pięciu minutach BTC −0,10444% (DOWN zgodnie z prognozą), a ETH
  −0,08533% (DOWN wobec prognozowanego UP). Razem trafność klasy 1/4.
  Horyzonty 15 i 60 minut pozostają otwarte w opublikowanym zapisie.
- Prognozowany PnL BTC LONG wynosił −0,16 USDT. Wynik wyniósł
  −0,271492 USDT, czyli błąd bezwzględny wyniósł 0,111492 USDT. Trzy
  niewypełnione plany nie mają porównywalnego zrealizowanego PnL.

Zbieranie kwotowań rozpoczęto po przyjęciu odpowiedzi. Pakiet nie zawiera
ciągłej ścieżki kwotowań z okresu rozumowania. Nie ma podstaw do oceny
wykonania w skali sekund ani wpływu pamięci.

## Weryfikacja

`context.json` zawiera zamrożone wejście, `response.json` odpowiedź modelu,
a `accepted.json` czasy i SHA-256. `journal.json.gz` zachowuje kolejność i
rzeczywiste kwotowania przez moment eksportu. Uruchom
`python evidence/33a/verify.py` z katalogu `stage33`.

Do autonomicznej pracy potrzebne jest środowisko, w którym zalogowane
`codex exec` zdoła zainicjalizować app-server, oraz integracja CLI i odbioru
kwotowań niezależna od czasu rozumowania modelu. Ręczny most działa
bez uruchamiania płatnego API.

Sześć testów technicznych przeszło, w tym odrzucanie przeterminowanej
odpowiedzi, podmienionych badań i ponownego złożenia tego samego JSON-a.
