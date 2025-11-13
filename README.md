```markdown
# Test Server for helper.py

Ez egy nagyon egyszerű Flask alapú teszt-szerver, amivel a helper/HTTP-sender működését tudod tesztelni.

Fájlok:
- server.py - a szerver forrása
- requirements.txt - pip csomagok
- run_server.bat - Windows indító (példa)

Telepítés és futtatás:
1. Telepítsd a függőségeket:
   pip install -r requirements.txt

2. Indítás példa (Windows bat vagy direct):
   python server.py --host 0.0.0.0 --port 8080 --fail-rate 0.1 --delay-ms 200 --partial-mode

Paraméterek:
- --fail-rate FLOAT  : per-item hibaarány 0..1 (pl. 0.1 = 10% hibás)
- --delay-ms INT     : késleltetés ms-ben minden kérésnél (teszt hálózati késleltetésre)
- --partial-mode     : ha megadod, a /bulk endpoint per-item eredményeket ad vissza ({"results":[...]})
- --seed INT         : opcionális seed a véletlenszerűség reprodukálásához

Végpontok:
- GET  /health
- POST /api/gyif/speed/bulk   (JSON array vagy egyetlen object)
  Válasz: {"results":[ {"status":"ok"|"error","message":"..."} , ... ] }
- POST /api/gyif/speed        (single object)
  Válasz: {"status":"ok"/"error","message":"..."}

Használat a helperrel:
- Állítsd be a helper.config.json bulk_url-ját pl. `http://<server-ip>:8080/api/gyif/speed/bulk`
- Indítsd el a szervert a kívánt fail-rate/delay paraméterekkel
- Indítsd a helper-t, és figyeld a logs mappát, hogy hogyan kezeli a partial-success-t és a retry-ket.

```