"""Public contextual data for research only. No account data, no trading calls.
All output explicitly records observed timestamps or the lack of them.
"""
import argparse
import concurrent.futures
import json
import math
import time
import unittest
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

UTC=timezone.utc
DAY=86400
ASSETS={
    'BTC':('btc-bitcoin','Bitcoin'), 'ETH':('eth-ethereum','Ethereum'),
    'SOL':('sol-solana','Solana'), 'XRP':('xrp-xrp','XRP'),
    'LINK':('link-chainlink','Chainlink'), 'HYPE':('hype-hyperliquid','Hyperliquid'),
    'LTC':('ltc-litecoin','Litecoin'), 'ALGO':('algo-algorand','Algorand'),
    'ENA':('ena-ethena','Ethena'), 'KAIA':('kaia-kaia','Kaia'),
    'DOT':('dot-polkadot','Polkadot'), 'STRK':('strk-starknet','Starknet'),
    'ICNT':('icnt-impossible-cloud-network','Impossible Cloud Network')
}
CHAINS=('Ethereum','Solana','Hyperliquid L1','Bitcoin','Arbitrum','Starknet')
HL='https://api.hyperliquid.xyz/info'
LLAMA='https://api.llama.fi'
PAPRIKA='https://api.coinpaprika.com/v1'
FEEDS={
    'fed_monetary':'https://www.federalreserve.gov/feeds/press_monetary.xml',
    'ecb_press':'https://www.ecb.europa.eu/rss/press.html',
}
MAX_BYTES=8*1024*1024
LIMITATIONS=[
    'Context only, never a buy/sell signal. No account access or orders.',
    'DefiLlama USD TVL can change with prices; it is not net inflow. USD-pegged stablecoin market cap changes are not exchange deposits.',
    'Hyperliquid funding and open interest represent one derivatives venue; no market-wide liquidation data. Derivatives are observation only.',
    'Hyperliquid asset context lacks a server observation timestamp; retrieval time is not exchange time.',
    'CoinPaprika free plan may omit circulating supply; null is unknown, not zero. Total or maximum supply cannot establish vesting dates.',
    'RSS headlines are notices, not a forward economic calendar or complete crypto news coverage. Project event leads are unverified aggregator records. Verify primary articles and official calendars.',
    'No automatic unlock calendar, exchange netflows, wallet concentration, liquidation totals or independently confirmed project event feed. Check separately before an entry.',
    'No historical point-in-time validation of these features. Do not change the frozen V3 paper strategy or treat missing data as favorable.'
]
def utcnow(): return datetime.now(UTC)
def iso(t): return t.astimezone(UTC).isoformat()
def num(x,minimum=None):
    if isinstance(x,bool): raise ValueError('boolean is not a number')
    z=float(x)
    if not math.isfinite(z) or (minimum is not None and z<minimum): raise ValueError('invalid numeric field')
    return z
def optional(x,minimum=None):
    if x is None or x=='': return None
    return num(x,minimum)
def date_value(s):
    if not s: raise ValueError('missing timestamp')
    try: d=datetime.fromisoformat(s.replace('Z','+00:00'))
    except ValueError: d=parsedate_to_datetime(s)
    if d.tzinfo is None: raise ValueError('timestamp lacks timezone')
    return d.astimezone(UTC)
def fresh(d,now,max_age):
    delta=(now-d).total_seconds()
    if not -120<=delta<=max_age: raise ValueError('stale or future observation')
def fetch(url,body=None,xml=False):
    headers={'User-Agent':'Public-market-research/1.0','Accept':'application/rss+xml, application/xml, text/xml' if xml else 'application/json'}
    payload=None
    if body is not None:
        # Only the public, read-only info request is allowed.
        if url!=HL or body!={'type':'metaAndAssetCtxs'}: raise ValueError('unexpected POST')
        headers['Content-Type']='application/json'; payload=json.dumps(body).encode()
    req=urllib.request.Request(url,data=payload,headers=headers)
    with urllib.request.urlopen(req,timeout=18) as r:
        if urllib.parse.urlparse(r.geturl()).scheme!='https': raise ValueError('non-HTTPS redirect')
        b=r.read(MAX_BYTES+1)
        if len(b)>MAX_BYTES: raise ValueError('response exceeds byte cap')
    return b if xml else json.loads(b)
def history_summary(raw,now,extract):
    # Only complete UTC days; exact dates for comparisons, no fill-forward.
    today=int(now.timestamp())//DAY*DAY
    points={}
    for row in raw:
        t=int(row['date'])
        if t>=today: continue
        if t%DAY: raise ValueError('non-daily observation')
        z=num(extract(row),0)
        if t in points and points[t]!=z: raise ValueError('conflicting daily values')
        points[t]=z
    if not points: raise ValueError('no completed daily observations')
    t=max(points); fresh(datetime.fromtimestamp(t,UTC),now,4*DAY)
    last=points[t]
    changes={}
    for n in (1,7,30):
        old=points.get(t-n*DAY)
        changes[str(n)]=100*(last/old-1) if old and old>0 else None
    return {'date_utc':iso(datetime.fromtimestamp(t,UTC)),'value_usd':last,'change_pct':changes}
def chain_context(get,now):
    url=LLAMA+'/v2/historicalChainTvl'
    return {'source':url,'global_tvl':history_summary(get(url),now,lambda r:r['tvl'])}
def stable_context(get,now):
    url='https://stablecoins.llama.fi/stablecoincharts/all'
    return {'source':url,'usd_pegged_stablecoin_cap':history_summary(get(url),now,lambda r:r['totalCirculatingUSD']['peggedUSD'])}
def selected_chain_context(get,now):
    results={}; errors={}
    for chain in CHAINS:
        url=LLAMA+'/v2/historicalChainTvl/'+urllib.parse.quote(chain,safe='')
        try: results[chain]={'source':url,**history_summary(get(url),now,lambda r:r['tvl'])}
        except Exception as e: errors[chain]=str(e)[:250]
    if not results: raise ValueError('all chain observations failed: '+str(errors)[:400])
    return {'chains':results,'errors':errors}
def derivative_context(get,now):
    r=get(HL,body={'type':'metaAndAssetCtxs'})
    if not isinstance(r,list) or len(r)!=2 or len(r[0]['universe'])!=len(r[1]): raise ValueError('metadata/context mismatch')
    values={}
    for m,c in zip(r[0]['universe'],r[1]):
        name=m['name']
        if name not in ASSETS or m.get('isDelisted'): continue
        if name in values: raise ValueError('duplicate contract')
        mark=num(c['markPx'],0)
        oi=num(c['openInterest'],0)
        if mark<=0: raise ValueError('invalid mark price')
        values[name]={'funding_rate_pct_per_hour':100*num(c['funding']),
                      'open_interest_base_units':oi,'mark_price_usd':mark,
                      'approx_open_interest_usd':oi*mark,
                      'day_notional_volume_usd':optional(c.get('dayNtlVlm'),0),
                      'premium_pct':None if c.get('premium') in (None,'') else 100*num(c['premium'])}
    if not values: raise ValueError('no matched perpetual contracts')
    return {'source':HL,'venue':'Hyperliquid default perpetual market','exchange_timestamp_utc':None,
            'assets':values,'missing_assets':sorted(set(ASSETS)-set(values))}
def token_context(get,now):
    values={}; errors={}
    for symbol,(cid,name) in ASSETS.items():
        url=PAPRIKA+'/tickers/'+cid+'?quotes=USD'
        try:
            r=get(url)
            if r.get('id')!=cid or r.get('symbol')!=symbol or r.get('name','').casefold()!=name.casefold():
                raise ValueError('asset identity mismatch')
            ts=date_value(r['last_updated']); fresh(ts,now,3600)
            q=r['quotes']['USD']
            total=optional(r.get('total_supply'),0); maximum=optional(r.get('max_supply'),0)
            circulating=optional(r.get('circulating_supply'),0)
            # Zero/unknown fields are not evidence of a zero circulating supply or a cap.
            total=total or None; maximum=maximum or None; circulating=circulating or None
            if circulating is not None and total is not None and circulating>total:
                circulating=None
            values[symbol]={'source':url,'id':cid,'observed_utc':iso(ts),'market_cap_usd':optional(q.get('market_cap'),0),
                'circulating_supply':circulating,'total_supply':total,'max_supply':maximum,
                'circulating_fraction_of_total':circulating/total if circulating and total else None,
                'unlock_calendar_status':'not_available'}
        except Exception as e: errors[symbol]=str(e)[:250]
    if not values: raise ValueError('all token requests failed: '+str(errors)[:400])
    return {'assets':values,'errors':errors,'note':'No unlock dates inferred from supply.'}
def project_events(get,now):
    # Aggregator leads only; no claim that an event is confirmed or list exhaustive.
    values={}; errors={}
    for symbol,(cid,_) in ASSETS.items():
        url=PAPRIKA+'/coins/'+cid+'/events'
        try:
            raw=get(url)
            if not isinstance(raw,list): raise ValueError('invalid event list')
            leads=[]; rejected=0
            for event in raw:
                try:
                    ts=date_value(event['date'])
                    if not now-timedelta(days=3)<=ts<=now+timedelta(days=30): continue
                    title=event['name']
                    link=event.get('link','')
                    u=urllib.parse.urlparse(link)
                    if not title or u.scheme not in ('http','https') or not u.hostname: raise ValueError('missing source link')
                    leads.append({'event_date_utc':iso(ts),'title':title[:250],'source_link':link,
                                  'verification':'unverified_aggregator_lead'})
                except Exception: rejected+=1
            leads.sort(key=lambda i:i['event_date_utc'])
            values[symbol]={'source':url,'coin_id':cid,'events':leads[:15],'rejected_items':rejected,
                           'coverage':'unknown; empty list does not prove absence'}
        except Exception as e: errors[symbol]=str(e)[:250]
    if not values: raise ValueError('all project event requests failed: '+str(errors)[:400])
    return {'assets':values,'errors':errors,'note':'Verify each source link against the original project; event date may be approximate.'}
def tag_name(t): return t.rsplit('}',1)[-1]
def rss_context(get,now,name,url):
    root=ET.fromstring(get(url,xml=True))
    out=[]; seen=set(); invalid=0
    for item in root.iter():
        if tag_name(item.tag) not in ('item','entry'): continue
        fields={tag_name(c.tag):c for c in item}
        def val(key):
            el=fields.get(key)
            return ''.join(el.itertext()).strip() if el is not None else ''
        try:
            ts=date_value(val('pubDate') or val('date') or val('published') or val('updated'))
            if ts>now+timedelta(minutes=2): raise ValueError('future news')
            title=val('title')
            link=val('link')
            if not link and 'link' in fields: link=fields['link'].get('href','')
            link=urllib.parse.urljoin(url,link)
            p=urllib.parse.urlparse(link); host=p.hostname or ''
            domain='federalreserve.gov' if name=='fed_monetary' else 'ecb.europa.eu'
            if p.scheme!='https' or not (host==domain or host.endswith('.'+domain)) or not title: raise ValueError('invalid item')
            if link in seen: continue
            seen.add(link)
            out.append({'title':title[:350],'url':link,'published_utc':iso(ts)})
        except Exception: invalid+=1
    if not out: raise ValueError('no validated feed items')
    out.sort(key=lambda i:i['published_utc'],reverse=True)
    return {'source':url,'items':out[:12],'latest_publication_utc':out[0]['published_utc'],
            'rejected_items':invalid,'note':'Publication date, not event date; open source article to verify relevance.'}
def collect(get=fetch,clock=utcnow):
    started=clock()
    jobs={'defi_global':lambda n:chain_context(get,n),
          'defi_chains':lambda n:selected_chain_context(get,n),
          'stablecoins':lambda n:stable_context(get,n),
          'derivatives':lambda n:derivative_context(get,n),
          'tokenomics':lambda n:token_context(get,n),
          'project_event_leads':lambda n:project_events(get,n),
          **{k:(lambda n,k=k,v=v:rss_context(get,n,k,v)) for k,v in FEEDS.items()}}
    def run(name,fn):
        t=clock()
        try:
            data=fn(t)
            partial=bool(data.get('errors') or data.get('missing_assets'))
            return name,{'status':'partial' if partial else 'ok','retrieved_utc':iso(clock()),'data':data}
        except Exception as e:
            return name,{'status':'unavailable','retrieved_utc':iso(clock()),'error':str(e)[:500]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        futures=[pool.submit(run,k,v) for k,v in jobs.items()]
        groups=dict(f.result() for f in futures)
    good=sum(v['status']!='unavailable' for v in groups.values())
    status='unavailable' if good==0 else 'complete' if all(v['status']=='ok' for v in groups.values()) else 'partial'
    return {'schema_version':1,'status':status,'started_utc':iso(started),'finished_utc':iso(clock()),
            'groups':groups,'limitations':LIMITATIONS,
            'manual_verification':{'unlock_calendar':'Check official project vesting documentation and dated announcements; unknown is not no unlock.',
            'macro_calendar':['https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm','https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html','https://www.bls.gov/schedule/news_release/']}}
def write_json(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    tmp.replace(path)
def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--test',action='store_true'); a=parser.parse_args()
    if a.test:
        r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        raise SystemExit(0 if r.wasSuccessful() else 1)
    report=collect()
    folder=Path('context_history'); folder.mkdir(exist_ok=True)
    stamp=utcnow().strftime('%Y-%m-%dT%H%M%SZ')
    path=folder/(stamp+'.json')
    if path.exists(): raise ValueError('archive collision; refusing overwrite')
    write_json(path,report); write_json(Path('context_latest.json'),report)
    print('Status:',report['status'],'| Groups:',{k:v['status'] for k,v in report['groups'].items()})
class Tests(unittest.TestCase):
    def setUp(self): self.t=datetime(2026,1,10,12,tzinfo=UTC)
    def test_completed_days(self):
        d=int(self.t.timestamp())//DAY*DAY
        r=history_summary([{'date':d,'tvl':1000},{'date':d-DAY,'tvl':110},{'date':d-2*DAY,'tvl':100}],self.t,lambda x:x['tvl'])
        self.assertEqual(r['value_usd'],110); self.assertAlmostEqual(r['change_pct']['1'],10); self.assertIsNone(r['change_pct']['7'])
    def test_stale(self):
        d=int(self.t.timestamp())//DAY*DAY
        with self.assertRaises(ValueError): history_summary([{'date':d-10*DAY,'tvl':100}],self.t,lambda x:x['tvl'])
    def test_nonfinite(self):
        with self.assertRaises(ValueError): num('nan')
    def test_derivatives_identity(self):
        fake=lambda *a,**k:[{'universe':[{'name':'BTC'}]},[{'markPx':'100','openInterest':'2','funding':'0.0001'}]]
        r=derivative_context(fake,self.t)
        self.assertEqual(r['assets']['BTC']['approx_open_interest_usd'],200)
        self.assertAlmostEqual(r['assets']['BTC']['funding_rate_pct_per_hour'],.01)
        self.assertIsNone(r['exchange_timestamp_utc'])
    def test_derivatives_alignment(self):
        with self.assertRaises(ValueError): derivative_context(lambda *a,**k:[{'universe':[{'name':'BTC'}]},[]],self.t)
    def test_missing_supply(self):
        def fake(url):
            if 'btc-bitcoin' not in url: raise ValueError('missing')
            return {'id':'btc-bitcoin','symbol':'BTC','name':'Bitcoin','last_updated':iso(self.t),'total_supply':100,'max_supply':200,'quotes':{'USD':{'market_cap':1000}}}
        x=token_context(fake,self.t)['assets']['BTC']
        self.assertIsNone(x['circulating_supply']); self.assertIsNone(x['circulating_fraction_of_total'])
    def test_rss(self):
        xml=b'<rss><channel><item><title>Release</title><link>https://www.federalreserve.gov/news.htm</link><pubDate>Sat, 10 Jan 2026 10:00:00 GMT</pubDate></item><item><title>Bad</title><link>https://other.example/x</link><pubDate>Sat, 10 Jan 2026 10:00:00 GMT</pubDate></item></channel></rss>'
        x=rss_context(lambda *a,**k:xml,self.t,'fed_monetary',FEEDS['fed_monetary'])
        self.assertEqual(len(x['items']),1); self.assertEqual(x['rejected_items'],1)
    def test_empty_event_list_is_unknown(self):
        def fake(url):
            if 'btc-bitcoin' not in url: raise ValueError('missing')
            return []
        r=project_events(fake,self.t)['assets']['BTC']
        self.assertEqual(r['events'],[]); self.assertIn('unknown',r['coverage'])
    def test_total_outage(self):
        def fail(*a,**k): raise OSError('offline')
        x=collect(fail,lambda:self.t)
        self.assertEqual(x['status'],'unavailable')
        self.assertTrue(all(v['status']=='unavailable' for v in x['groups'].values()))
if __name__=='__main__': main()
