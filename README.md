# Vogelkijkhutten + eBird 30-day map

## Setup
1. Install Python 3.10+ and run `pip install -r requirements.txt`.
2. Download the Vogelkijkhut.nl `name,lat,lng` CSV from https://vogelkijkhut.nl/file/ and save it beside `app.py` as `vogelkijkhutten.csv`. If missing, the server attempts to download it automatically.
3. Set your eBird API key as a private environment variable (never put it in HTML):
   - macOS/Linux: `export EBIRD_API_KEY='YOUR_KEY'`
   - Windows PowerShell: `$env:EBIRD_API_KEY='YOUR_KEY'`
4. Run `python app.py`, then visit http://127.0.0.1:5000 in your browser.

## What it does
- Loads the birdwatching hut locations and displays them in Leaflet clusters.
- Fetches eBird's **recent observations** for the last 30 days within a 0.1 km radius, then independently checks the actual haversine distance <=100 m.
- Loads eBird taxonomy in English and Dutch, groups species by taxonomic order/family, and links names to Wikipedia search pages.
- Opens Google Maps directions to the selected hut.
- Caches API responses for 15 minutes, taxonomy for 24 hours. Refresh button forces a new nearby-observations request.

## Rarity in the Netherlands
The eBird nearby API does **not** provide a reliable Netherlands-wide rarity category. To show verified rarity labels, supply your own reviewed `rarity_nl.csv` with columns `speciesCode,rarityNL`. Without that file, the UI honestly displays `Niet beoordeeld`. Do not treat the number of observations in the 100 m circle as national rarity.

## Limitations
- eBird recent endpoint is a recent **summary** (latest sightings per species/location), not every checklist record in the last month.
- Observations are associated with checklist location coordinates, which may differ from the exact sighting location.
- Dutch taxonomy translations depend on eBird availability; unknown names are labelled accordingly.
- Wikipedia links use language-specific search results rather than guessing exact article slugs.
- Requires internet for API, Leaflet and map tiles. Run as a local Python server, not by opening HTML with file://.
- Avoid exposing this development server to the public internet. For deployment use a production WSGI server, auth/rate limiting and a secure secret store.
