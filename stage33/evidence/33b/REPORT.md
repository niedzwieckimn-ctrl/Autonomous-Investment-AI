# Etap 33B — raport z pierwszego rozliczenia

Tryb `ASSISTED_MODEL_EXECUTION`. Interaktywny model OpenAI Codex wykonał
10 rzeczywistych analiz, po dwa badania w Pythonie na zamrożonym kontekście
BTCUSDT i ETHUSDT. Pochodzenie odpowiedzi jest poświadczone w sesji. Hash
potwierdza treść decyzji przyjętej przez silnik. Ponowna próba Codex CLI
skończyła się błędem inicjalizacji app-servera `Read-only file system (os error 30)`.

Dziewięć analiz dało przyjęte decyzje i 72 zamrożone prognozy. Za każdym razem
model wybrał WAIT. Próbę 09 odrzucono po 337,930 s od dostępności danych, ponad
240 s limitu. Brak oceny odrzuconych prognoz. Odstęp T0 pierwszych dwóch
prób wyniósł 59,780 s, o 220 ms mniej niż zamrożony protokół. Kolejne odstępy
były co najmniej minutowe. Przerwa po próbie 09 wynikała z przeterminowania.
Wariant B wykorzystywał dostępne dojrzałe doświadczenia, których w chwili
tych decyzji było zero. Nie uruchomiono ramienia kontrolnego.

## Niezależny kolektor

PASS. Przez 60,004 s sztucznego wstrzymania odpowiedzi kolektor zapisał
62 697 kwotowań i 2 084 zagregowane zdarzenia transakcji Futures. W tym
oknie największa przerwa między obserwacjami wyniosła 136 ms dla BTC i
290 ms dla ETH. W trakcie dziewięciu przyjętych dochodzeń zapisał 170 376
kwotowań, wszystkie z opóźnieniem zdarzenie–odbiór do 5 s. Maksymalne
luki w tych oknach wyniosły 350 ms BTC i 384 ms ETH. Rozłączenia i czasy
względem T0/T1/T2 zapisano w dowodach. Czas przyjęcia po T0 wynosił
18,525–29,934 s. Pierwsze zapisane ramki po przyjęciu docierały po
1–57 ms, co jest pomiarem odbioru. Nie było rzeczywistego wykonania
PAPER i czasy odbioru nie opisują prędkości realizacji na giełdzie.

## Prognozy 33B

| Podział | Trafione / ocenione | MAE w pp | Brier | Pokrycie |
|---|---:|---:|---:|---:|
| Wszystkie | 18/38 | 0,0901 | 0,6100 | 38/38 |
| 1 min | 8/18 | 0,0433 | 0,6200 | 18/18 |
| 5 min | 6/16 | 0,1459 | 0,6510 | 16/16 |
| 15 min | 4/4 | 0,0781 | 0,4014 | 4/4 |
| 60 min | 0 ocenionych | — | — | — |
| BTC | 10/19 | 0,0721 | 0,6026 | 19/19 |
| ETH | 8/19 | 0,1082 | 0,6174 | 19/19 |

Zawsze FLAT uzyskało 14/38, a kontynuacja ostatniej zamkniętej minuty
10/38. Na 1 min sam FLAT zdobył 13/18. Wartości są opisowe, a horyzonty
i sąsiednie okna zachodzą na siebie. Plik scores.json pokazuje prognozy
i wyniki według decyzji. Horyzonty, które nie dojrzały w opublikowanej
kopii, mają status PENDING.

## PAPER i alternatywy

Dziewięć WAIT, zero wejść, wyjść i pozycji. PnL brutto i netto, prowizje,
spread, poślizg, funding, obsunięcie zrealizowane, wynik przy 2× kosztach
i wynik bez najlepszej pozycji wyniosły 0 USDT. Portfel zrównał się z
gotówką. Win rate i profit factor nie są zdefiniowane bez transakcji.

Z 36 zamrożonych alternatyw 13 zamknięto, wszystkie ze stratą. 22
wygasły bez wejścia i jedną odrzucono ze względu na przesunięcie ceny.
Na tych 13 realizacjach MAE prognozowanego PnL wyniosło 0,09814 USDT,
a binarny Brier zysku wyniósł 0,11543. Wyniki alternatyw są
kontrfaktyczne i rozliczone osobno od portfela. Zbiór nie zawiera
zyskownej zamkniętej alternatywy potrzebnej do oceny rozróżniania zysków
i strat. Saldo 1000 USDT nie wykazuje przewagi ekonomicznej.

## Rozliczenie 33A

Oryginalny łańcuch i decyzja
`08da415fb12818d4f1ba9ff3120fd8c74a450797082314fc8356ea8990009b07`
zostały zweryfikowane. W pierwotnych kwotowaniach po 15 min BTC spadł
o 0,2431%, a ETH o 0,4138%. Obie prognozy DOWN były trafione. Łącznie
3/6, MAE 0,1277 pp, Brier 0,5663 i pokrycie 6/6. W oknie 60 min
opublikowany audit nie ma jeszcze oryginalnego zapisu dla żadnego
instrumentu. Oba wyniki oznaczono MISSING w tej kopii. Użyto tylko
oryginalnego dziennika.

## Odtworzenie

Kod, ograniczony zestaw dowodów, horyzonty, modelowe JSON-y i czasy są
w tym commicie. Pełny backup jest lokalnie w
`/workspace/work/33b/backup-report`. Oba pliki SQLite przeszły
`PRAGMA quick_check` i `sha256sum -c SHA256SUMS`. Zobacz SHA256SUMS
i checkpoint.json. Aby odtworzyć podsumowanie, użyj
`python diagnostics.py backup-report/pilot.sqlite` albo
`python pilot_evidence.py backup-report/pilot.sqlite backup-report/feed.sqlite cloned-evidence`.
Dziewięć testów jednostkowych przeszło.

Pozostałe okna w tej publikacji czekają na upływ czasu rynkowego.
Uruchomione lokalne przejęcie kolektora ma zebrać brakujące okna i
utworzyć osobny backup końcowy, jeśli proces pozostał aktywny.
