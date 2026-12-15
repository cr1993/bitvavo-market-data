
"""Public market data only. No account access or orders."""
import json, math, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE = 'wss://ws.bitvavo.com/v2'
WATCH = 'BTC ETH SOL XRP LINK HYPE LTC ALGO ENA KAIA DOT STRK ICNT'.split()
INTERVALS = {'1h':3600000, '4h':14400000, '1d':86400000}

def now_ms(): return int(time.time()*1000)
def iso(ms): return datetime.fromtimestamp(ms/1000, timezone.utc).isoformat()
def num(x):
    v = float(x)
    if not math.isfinite(v): raise ValueError('Número no finito')
    return v


import websocket
BASE = 'wss://ws.bitvavo.com/v2'
_ws = None
_request_id = 0

def close_ws():
    global _ws
    if _ws is not None:
        try: _ws.close()
        except Exception: pass
    _ws = None

def get(path, **params):
    global _ws, _request_id
    if path == '/ticker/24h':
        action = 'getTicker24h'
    else:
        _, market, endpoint = path.split('/')
        action = {'candles':'getCandles', 'book':'getBook'}[endpoint]
        params = {'market':market, **params}
    for attempt in range(2):
        time.sleep(.5)
        try:
            if _ws is None: _ws = websocket.create_connection(BASE, timeout=15)
            _request_id += 1
            rid = _request_id
            _ws.send(json.dumps({'action':action,'requestId':rid,**params}))
            deadline = time.monotonic()+20
            while time.monotonic()<deadline:
                _ws.settimeout(max(.1,deadline-time.monotonic()))
                msg=json.loads(_ws.recv())
                if not isinstance(msg,dict): continue
                if 'errorCode' in msg and msg.get('requestId') in (None,rid):
                    raise ValueError(f"Bitvavo {msg.get('errorCode')}: {msg.get('error')}")
                if msg.get('requestId') != rid: continue
                if 'response' not in msg: raise ValueError('Respuesta sin datos: '+str(msg)[:400])
                if msg.get('action') != action: raise ValueError('Acción de respuesta inesperada')
                return msg['response']
            raise TimeoutError('Sin respuesta WebSocket')
        except (websocket.WebSocketException, OSError, TimeoutError) as e:
            close_ws()
            if attempt: raise
            time.sleep(2)
        except Exception:
            close_ws()
            raise

def ema(values, n):
    if len(values)<n: return None
    a=sum(values[:n])/n; k=2/(n+1)
    for x in values[n:]: a += k*(x-a)
    return a

def wilder(values,n):
    if len(values)<n: return None
    a=sum(values[:n])/n
    for x in values[n:]: a=(a*(n-1)+x)/n
    return a

def candle_summary(raw, interval, observed):
    dur=INTERVALS[interval]
    rows=[]
    for r in raw:
        t=int(r[0]); o,h,l,c,v=map(num,r[1:6])
        if min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c): raise ValueError('OHLCV inválido')
        if t+dur<=observed: rows.append([t,o,h,l,c,v])
    unique={}
    for r in rows:
        if r[0] in unique and unique[r[0]]!=r: raise ValueError('Velas duplicadas contradictorias')
        unique[r[0]]=r
    duplicates=len(rows)-len(unique)
    rows=sorted(unique.values())
    if not rows: raise ValueError('Sin velas cerradas')
    breaks=[i for i in range(1,len(rows)) if rows[i][0]-rows[i-1][0]!=dur]
    discarded=breaks[-1] if breaks else 0
    rows=rows[discarded:]
    if len(rows)<100: raise ValueError('Menos de 100 velas cerradas consecutivas; no se imputan huecos')
    if observed-(rows[-1][0]+dur)>120000+(observed%dur): raise ValueError('Última vela cerrada desactualizada')
    c=[r[4] for r in rows]; delta=[b-a for a,b in zip(c,c[1:])]
    up=wilder([max(0,d) for d in delta],14); dn=wilder([max(0,-d) for d in delta],14)
    rsi=50 if up==dn==0 else (100 if dn==0 else 100-100/(1+up/dn))
    tr=[max(b[2]-b[3],abs(b[2]-a[4]),abs(b[3]-a[4])) for a,b in zip(rows,rows[1:])]
    atr=wilder(tr,14)
    return {'discarded_before_gap':discarded,'identical_duplicates_removed':duplicates,'last_closed_utc':iso(rows[-1][0]+dur),'n_closed':len(rows),'close':c[-1], 'ema20':ema(c,20),'ema50':ema(c,50),'rsi14':rsi,'atr14':atr,'atr_pct':100*atr/c[-1], 'high20':max(r[2] for r in rows[-20:]),'low20':min(r[3] for r in rows[-20:]),'volume_ratio_vs_previous20':rows[-1][5]/(sum(r[5] for r in rows[-21:-1])/20) if sum(r[5] for r in rows[-21:-1])>0 else None,'candles':rows}

def book_summary(raw):
    bids=[[num(p),num(q)] for p,q in raw['bids']]; asks=[[num(p),num(q)] for p,q in raw['asks']]
    if not bids or not asks or any(p<=0 or q<=0 for p,q in bids+asks): raise ValueError('Libro inválido')
    bid=max(p for p,q in bids); ask=min(p for p,q in asks)
    if ask<bid: raise ValueError('Libro cruzado')
    mid=(bid+ask)/2
    return {'bid':bid,'ask':ask,'spread_pct':100*(ask-bid)/mid,'bid_depth_eur_within_1pct':sum(p*q for p,q in bids if p>=mid*.99),'ask_depth_eur_within_1pct':sum(p*q for p,q in asks if p<=mid*1.01),'depth_levels_requested':100,'bids':bids,'asks':asks}

def collect():
    start=now_ms(); report={'schema_version':3,'source':BASE,'started_utc':iso(start),'status':'incomplete','selection':'20 largest EUR quote volumes + 8 largest 24h returns among EUR pairs with >=250000 EUR quote volume + watchlist; exploratory filter, not recommendation','market_overview':[],'detail':{},'errors':[]}
    try:
        tickers=get('/ticker/24h'); observed=now_ms()
        if isinstance(tickers,dict) and 'market' in tickers: tickers=[tickers]
        if not isinstance(tickers,list): raise ValueError('Respuesta ticker inesperada')
        for t in tickers:
            if not str(t.get('market','')).endswith('-EUR'): continue
            try:
                last,op,vol,hi,lo=map(num,[t['last'],t['open'],t['volumeQuote'],t['high'],t['low']]); stamp=int(t['timestamp'])
                if min(last,op,hi,lo)<=0 or vol<0 or lo>hi or abs(observed-stamp)>300000: raise ValueError('Ticker inválido o desactualizado')
                report['market_overview'].append({'market':t['market'],'last':last,'change_24h_pct':100*(last/op-1),'volume_24h_eur':vol,'high_24h':hi,'low_24h':lo,'ticker_utc':iso(stamp),'last_trade_utc':iso(int(t['closeTimestamp'])) if t.get('closeTimestamp') else None})
            except (ValueError,TypeError,KeyError) as e: report['errors'].append({'market':t.get('market'),'stage':'ticker','error':str(e)})
        allm=report['market_overview']; allm.sort(key=lambda x:x['volume_24h_eur'],reverse=True)
        if not allm: raise ValueError('No hay pares EUR válidos')
        if len(allm)<20: report['errors'].append({'stage':'ticker','error':'Cobertura global limitada: menos de 20 pares EUR válidos'})
        available={r['market'] for r in allm}
        leaders=sorted((r for r in allm if r['volume_24h_eur']>=250000),key=lambda x:x['change_24h_pct'],reverse=True)[:8]
        chosen=list(dict.fromkeys([r['market'] for r in allm[:20]+leaders]+[s+'-EUR' for s in WATCH if s+'-EUR' in available]))
        report['selected']=chosen
        report['watchlist_missing']=[s+'-EUR' for s in WATCH if s+'-EUR' not in available]
        for i,m in enumerate(chosen,1):
            print(f'[{i}/{len(chosen)}] {m}',flush=True)
            item={}; report['detail'][m]=item
            for tf in INTERVALS:
                try:
                    raw=get('/'+m+'/candles',interval=tf,limit=201)
                    obs=now_ms(); item[tf]=candle_summary(raw,tf,obs); item[tf]['retrieved_utc']=iso(obs)
                except Exception as e: report['errors'].append({'market':m,'stage':tf,'error':str(e)})
            try:
                raw=get('/'+m+'/book',depth=100); obs=now_ms(); item['book']=book_summary(raw); item['book']['retrieved_utc']=iso(obs)
            except Exception as e: report['errors'].append({'market':m,'stage':'book','error':str(e)})
        report['status']='complete' if not report['errors'] and not report['watchlist_missing'] else 'partial'
    except Exception as e: report['errors'].append({'stage':'collection','error':str(e)})
    end=now_ms(); report['finished_utc']=iso(end); report['finished_berlin']=datetime.fromtimestamp(end/1000,ZoneInfo('Europe/Berlin')).isoformat()
    report['limitations']='Snapshots are sequential, not synchronized. Open candles excluded. Order book depth capped at 100 levels per side; not guaranteed fill. Indicators are descriptive. No orders, fees, news, predictions or trade signals generated.'
    return report

def save(report, folder='.'):
    p=Path(folder); p.mkdir(parents=True,exist_ok=True)
    full=p/'bitvavo_market.json'; full.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    # Compact version omits raw candle and book arrays, preserves every summary and error.
    small={**report,'detail':{m:{k:{a:b for a,b in v.items() if a not in ('candles','bids','asks')} for k,v in d.items()} for m,d in report['detail'].items()}}
    (p/'bitvavo_summary.json').write_text(json.dumps(small,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    return full



def brief(report, folder):
    p=Path(folder)
    lines=['# Bitvavo — resumen público de mercado', '',
      f"UTC: {report['finished_utc']} | Estado: {report['status']}",
      f"Pares: {len(report['market_overview'])} | Seleccionados: {len(report['detail'])} | Incidencias: {len(report['errors'])}",
      'Solo datos públicos. Velas cerradas. No señales de compra. Las consultas son secuenciales.', '',
      '## Indicadores por activo', '',
      '| Par | Último EUR | 24h % | Vol. EUR 24h | Cierre 4h UTC | EMA20 4h | EMA50 4h | RSI 4h | ATR % 4h | Máx20 4h | Mín20 4h | Máx20 1d | EMA20 1d | EMA50 1d | Spread % | Bid | Ask | Completo |',
      '|'+ '|'.join(['---']*17)+'|']
    def fmt(x): return format(x,'.9g') if isinstance(x,(float,int)) else str(x) if x is not None else 'ND'
    for t in report['market_overview']:
        m=t['market']
        if m not in report['detail']: continue
        d=report['detail'][m]; h=d.get('4h',{}); day=d.get('1d',{}); b=d.get('book',{})
        vals=[m,t['last'],t['change_24h_pct'],t['volume_24h_eur'],h.get('last_closed_utc'),h.get('ema20'),h.get('ema50'),h.get('rsi14'),h.get('atr_pct'),h.get('high20'),h.get('low20'),day.get('high20'),day.get('ema20'),day.get('ema50'),b.get('spread_pct'),b.get('bid'),b.get('ask'),'sí' if all(k in d for k in ('1h','4h','1d','book')) else 'no']
        lines.append('| '+' | '.join(map(fmt,vals))+' |')
    lines.extend(['','## Incidencias',''])
    lines.extend('- '+str(e) for e in report['errors'])
    lines.extend(['','No usar como precio de ejecución; comprobar antigüedad, cobertura y datos actuales.',''])
    (p/'latest.md').write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__':
    import sys
    folder=sys.argv[1] if len(sys.argv)>1 else 'out'
    try:
        report=collect()
    finally:
        close_ws()
    save(report,folder)
    brief(report,folder)
    print('Estado:',report['status'],'| Pares:',len(report['market_overview']),'| Errores:',len(report['errors']))
    if not report['market_overview'] or not any(all(k in d for k in ('1h','4h','1d','book')) for d in report['detail'].values()):
        sys.exit('Sin cobertura técnica utilizable; no publicar como informe válido')
