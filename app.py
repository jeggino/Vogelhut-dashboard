"""Vogelkijkhut live eBird dashboard. Keep EBIRD_API_KEY in environment, never HTML."""
import csv, io, math, os, time
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode
import requests
from flask import Flask, jsonify, render_template, request

BASE=Path(__file__).resolve().parent
app=Flask(__name__)
API='https://api.ebird.org/v2'
HUT_SOURCE='https://vogelkijkhut.nl/file/'
CACHE_SECONDS=900
session=requests.Session()
cache={}
lock=Lock()

def cached(key, fn, ttl=CACHE_SECONDS):
    with lock:
        item=cache.get(key)
        if item and time.time()-item[0]<ttl: return item[1]
    result=fn()
    with lock: cache[key]=(time.time(),result)
    return result

def ebird(endpoint, params):
    token=os.getenv('EBIRD_API_KEY')
    if not token: raise RuntimeError('EBIRD_API_KEY is not configured on the server.')
    r=session.get(API+endpoint,params=params,headers={'X-eBirdApiToken':token},timeout=35)
    r.raise_for_status()
    return r.json()

def load_huts():
    path=BASE/'vogelkijkhutten.csv'
    if path.exists(): text=path.read_text(encoding='utf-8-sig')
    else:
        r=session.get(HUT_SOURCE,timeout=35);r.raise_for_status();text=r.content.decode('utf-8-sig')
    result=[]
    for row in csv.DictReader(io.StringIO(text)):
        try:
            lat=float(row['lat']);lng=float(row['lng'])
            if not (50<=lat<=54.5 and 2<=lng<=8): continue
            result.append({'id':len(result),'name':row['name'].strip(),'lat':lat,'lng':lng})
        except (KeyError,ValueError,TypeError):continue
    if not result: raise ValueError('No valid birdwatching locations in CSV')
    return result

def haversine(lat1,lon1,lat2,lon2):
    r=6371008.8
    a=math.sin(math.radians(lat2-lat1)/2)**2+math.cos(math.radians(lat1))*math.cos(math.radians(lat2))*math.sin(math.radians(lon2-lon1)/2)**2
    return r*2*math.atan2(math.sqrt(a),math.sqrt(max(0,1-a)))

def taxonomy(locale):
    return cached('taxonomy_'+locale,lambda:ebird('/ref/taxonomy/ebird',{'fmt':'json','locale':locale}),86400)

def nl_rarity():
    """Optional authoritative user-supplied classification; never infer rarity from local API counts."""
    path=BASE/'rarity_nl.csv'
    if not path.exists(): return {}
    with path.open(encoding='utf-8-sig',newline='') as f:
        return {r['speciesCode'].strip():r['rarityNL'].strip() for r in csv.DictReader(f) if r.get('speciesCode') and r.get('rarityNL')}

@app.get('/api/huts')
def huts():
    try:return jsonify(cached('huts',load_huts,86400))
    except Exception as e:return jsonify(error=str(e)),503

@app.get('/api/hut/<int:hut_id>')
def hut_observations(hut_id):
    try:
        huts=cached('huts',load_huts,86400)
        if not 0<=hut_id<len(huts):return jsonify(error='Unknown hut'),404
        hut=huts[hut_id]
        # Query nearby observations from the last 30 days. eBird returns latest record per species/location,
        # not a complete raw observation history. Recheck the actual 100m distance ourselves.
        if request.args.get('refresh'):
            with lock: cache.pop(('obs',hut_id),None)
        obs=cached(('obs',hut_id),lambda:ebird('/data/obs/geo/recent',{
            'lat':hut['lat'],'lng':hut['lng'],'dist':0.1,'back':30,'maxResults':10000,'locale':'en'}))
        en=cached('taxonomy_en',lambda:taxonomy('en'),86400)
        nl=cached('taxonomy_nl',lambda:taxonomy('nl'),86400)
        by_en={x['speciesCode']:x for x in en if x.get('speciesCode')}
        by_nl={x['speciesCode']:x for x in nl if x.get('speciesCode')}
        rarity=nl_rarity()
        species={}
        for o in obs:
            try:d=haversine(hut['lat'],hut['lng'],float(o['lat']),float(o['lng']))
            except (KeyError,ValueError,TypeError):continue
            if d>100:continue
            code=o.get('speciesCode')
            if not code:continue
            tax=by_en.get(code,{})
            dutch=by_nl.get(code,{})
            date=o.get('obsDt','')
            entry={'code':code,'english':tax.get('comName') or o.get('comName') or code,
                   'dutch':dutch.get('comName') or 'Nederlandse naam niet beschikbaar',
                   'scientific':tax.get('sciName') or o.get('sciName') or '',
                   'order':tax.get('order') or 'Unclassified',
                   'family':tax.get('familyComName') or tax.get('familySciName') or 'Other',
                   'taxonOrder':tax.get('taxonOrder') or 999999,
                   'rarity':rarity.get(code,'Niet beoordeeld'),
                   'date':date,'distance_m':round(d), 'count':o.get('howMany')}
            if code not in species or date>species[code]['date']:species[code]=entry
        return jsonify(hut=hut,updated=datetime.now().astimezone().isoformat(timespec='seconds'),
                       radius_m=100,days=30,species=sorted(species.values(),key=lambda x:(x['taxonOrder'],x['english'])),
                       rarity_source='rarity_nl.csv' if rarity else None,
                       note='Recent eBird summaries, not all individual observations. Checklist locations may not be the precise bird sighting position.')
    except requests.HTTPError as e:
        return jsonify(error=f'eBird API returned HTTP {e.response.status_code}'),502
    except Exception as e:return jsonify(error=str(e)),503

@app.get('/')
def index():return render_template('index.html')

if __name__=='__main__':app.run(host='127.0.0.1',port=int(os.getenv('PORT',5000)),debug=False)
