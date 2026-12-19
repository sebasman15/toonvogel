# Toonvogel

Een Flappy Bird-achtig spel dat je met je stem bestuurt. Een hoge toon houdt de vogel hoog, een lage toon houdt hem laag, en alles ertussen werkt traploos.

## Starten

Dubbelklik op `start.bat` (Python 3.10 of nieuwer), of:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

De eerste keer zing je je laagste en hoogste prettige toon. Die twee worden de onderkant en bovenkant van het scherm. Starten, hervatten en opnieuw spelen doe je door een toon aan te houden.

## Webversie

De map `docs/` bevat dezelfde game in JavaScript, zonder bouwstap of afhankelijkheden. Browsers geven de microfoon alleen vrij via https, dus zet de map op een https-host zoals GitHub Pages (branch `main`, map `/docs`). Lokaal proberen:

```powershell
.venv\Scripts\python -m http.server 8731 --bind 127.0.0.1 --directory docs
```

Geluid wordt alleen in de browser verwerkt. Instellingen en records blijven op het apparaat van de speler.

## Instellingen

| Instelling | Wat het doet |
| --- | --- |
| Afstand tussen balken | Horizontale ruimte tussen de balken |
| Opening in de balk | Verticale hoogte van het gat |
| Hoogteverschil openingen | Hoeveel de gaten in hoogte wisselen; 0% is altijd midden |
| Snelheid | Hoe snel de balken naar je toe komen |
| Reactie van de vogel | Hoog is direct, laag is rustiger |
| Microfoongevoeligheid | Verhoog bij een zachte stem, verlaag bij achtergrondgeluid |
| Bij stilte | De vogel zakt langzaam, of blijft zweven |

Het record wordt per combinatie van de eerste vier instellingen bijgehouden.

Toetsen: Esc is pauze of terug, F11 is volledig scherm.

## Als je stem niet goed wordt herkend

- Zing een aangehouden klank ("aaa" of "ooo"). Fluisteren en blazen hebben geen toonhoogte.
- Valt een lange toon weg? Zet ruisonderdrukking of audioverbeteringen voor de microfoon uit in Windows.
- Muziek uit je speakers stuurt de vogel ook.

## Tests

```powershell
.venv\Scripts\python -m unittest
node --test test_web.mjs
```
