"""Fast public Bitvavo quotes; independent of the historical collector."""
import json, os, sys, unittest
from pathlib import Path
import collect as c

LIMIT=60_000
WATCH=set(c.WATCH+['BNB'])
def normalize(raw, observed):
    if isinstance(raw,dict): raw=[raw]
    if not isinstance(raw,list): raise ValueError('Invalid ticker response')
    rows=[]; errors=[]; seen=set()
    for t in raw:
        m=t.get('market','')
        if not m.endswith('-EUR'): continue
        try:
            if m in seen: raise ValueError('Duplicate market')
            seen.add(m)
            stamp=int(t['timestamp'])
            if not -2000<=observed-stamp<=LIMIT: raise ValueError('Ticker stale or future')
            last,op,vol,bid,ask,bq,aq=map(c.num,[t['last'],t['open'],t['volumeQuote'],t['bid'],t['ask'],t['bidSize'],t['askSize']])
            if min(last,op,bid,ask,bq,aq)<=0 or vol<0 or ask<bid: raise ValueError('Invalid price/book')
            trade=int(t['closeTimestamp']) if t.get('closeTimestamp') else None
            if trade is not None and trade>observed+2000: raise ValueError('Future trade')
            rows.append({'market':m,'last':last,'ticker_utc':c.iso(stamp),'last_trade_utc':c.iso(trade) if trade else None,'bid':bid,'ask':ask,'bid_size':bq,'ask_size':aq,'spread_pct':100*(ask-bid)/((ask+bid)/2),'change_24h_pct':100*(last/op-1),'volume_24h_eur':vol})
        except (ValueError,TypeError,KeyError) as e: errors.append({'market':m,'error':str(e)})
    rows.sort(key=lambda r:r['volume_24h_eur'],reverse=True)
    missing=sorted(WATCH-{r['market'][:-4] for r in rows})
    return rows,errors,missing

def run():
    request=json.loads(Path(sys.argv[1]).read_text())
    started=c.now_ms()
    result={'schema_version':1,'source':c.BASE,'request_id':request['request_id'],'requested_utc':request['requested_utc'],'trigger_sha':os.getenv('GITHUB_SHA'),'run_id':os.getenv('GITHUB_RUN_ID'),'started_utc':c.iso(started),'status':'unavailable','rows':[]}
    try:
        raw=c.get('/ticker/24h'); observed=c.now_ms()
        rows,errors,missing=normalize(raw,observed)
        result.update(captured_utc=c.iso(observed),rows=rows,errors=errors,watchlist_missing=missing,valid_count=len(rows),status='unavailable' if not rows else 'partial' if errors or missing or len(rows)<20 else 'complete')
    except Exception as e: result['error']=str(e)
    finally: c.close_ws()
    result['finished_utc']=c.iso(c.now_ms())
    result['limitations']='Public ticker snapshot only; last trade can predate capture. Not full depth or execution price. Validate per-row ticker timestamp, request identity and capture age at consumption; expired after 60 seconds. Historical indicators separate.'
    Path('live_quotes.json').write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')
    print(result['status'],result.get('valid_count',0),flush=True)

class Tests(unittest.TestCase):
    def test_validate(self):
        now=1797386400000
        t={'market':'BTC-EUR','timestamp':now,'closeTimestamp':now-1000,'last':'100','open':'99','volumeQuote':'50000','bid':'99.9','ask':'100.1','bidSize':'2','askSize':'2'}
        rows,errors,_=normalize([t],now)
        self.assertEqual(len(rows),1); self.assertFalse(errors)
        self.assertAlmostEqual(rows[0]['spread_pct'],.2)
        self.assertFalse(normalize([dict(t,timestamp=now-60001)],now)[0])
        self.assertFalse(normalize([dict(t,ask='98')],now)[0])
        self.assertFalse(normalize([dict(t,last=None)],now)[0])
        self.assertTrue(normalize([t,t],now)[1])
if __name__=='__main__':
    if '--test' in sys.argv: unittest.main(argv=[sys.argv[0]])
    else: run()
