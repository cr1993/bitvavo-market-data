"""V3 research and prospective paper simulation. Public Bitvavo data ONLY.
No order endpoints, credentials, real funds, or live trading advice.
"""
import argparse
import json
import hashlib
import math
import statistics
import time
import unittest
from pathlib import Path
from datetime import datetime, timezone
from collections import deque
import backtest as base
import research_v2 as v2

H=3_600_000
FOUR=4*H
DAY=24*H
FEE=.0025
STAKE=20.
FRICTIONS=(.001,.003)
RULES=('momentum_4h','momentum_hourly','relative_breakout')
PAPER_RULE='momentum_hourly'
PAPER_FRICTION=.003 # additional adverse execution beyond observed book
VERSION='v3.0-frozen'
MAX_HOLD=7*DAY
MAX_ENTRY_DELAY=30*60_000
WARM_HOURS=1440
MARKETS=tuple(base.MARKETS)

def now(): return int(time.time()*1000)
def iso(t): return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()

def clean(raw,start,end):
    seen={}
    for r in raw:
        t=int(r[0]); a=tuple(float(x) for x in r[1:6])
        if not start<=t<end: continue
        if t%H or len(a)!=6-1 or not all(math.isfinite(x) for x in a): raise ValueError('invalid hourly candle')
        o,h,l,c,v=a
        if min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c): raise ValueError('invalid OHLCV')
        row=(t,*a)
        if t in seen and seen[t]!=row: raise ValueError('conflicting duplicate')
        seen[t]=row
    return sorted(seen.values())

def download(m,start,end,get):
    raw=[]
    for a in range(start,end,1200*H):
        b=min(end,a+1200*H)
        raw.extend(get('/'+m+'/candles',interval='1h',start=a,end=b,limit=1201))
    return clean(raw,start,end)

def aggregate4(rows):
    groups={}
    for r in rows: groups.setdefault(r[0]//FOUR*FOUR,[]).append(r)
    out=[]
    for t,rr in sorted(groups.items()):
        if [r[0] for r in rr]!=[t+i*H for i in range(4)]: continue
        out.append((t,rr[0][1],max(r[2] for r in rr),min(r[3] for r in rr),rr[-1][4],sum(r[5] for r in rr)))
    return out

def features(rows):
    four=v2.features(aggregate4(rows)); window=deque(maxlen=25); ema=None; prev=None; out={}
    for r in rows:
        t,o,h,l,c,v=r
        if prev is None or t-prev[0]!=H: window.clear(); ema=None
        old_ema=ema
        ema=c if ema is None else ema+2/21*(c-ema)
        if len(window)>=24:
            prior=list(window)
            last4=(t+H)//FOUR*FOUR-FOUR
            f=four.get(last4)
            if f:
                vol=statistics.mean(x[5] for x in prior[-20:])
                out[t]={'f4':f,'closed_at':t+H,'four_closed_at':last4+FOUR,
                    'c':c,'ema':ema,'pullback':old_ema is not None and prev[4]<=old_ema and c>ema,
                    'breakout':c>max(x[2] for x in prior[-20:]),
                    'vol_ratio':v/vol if vol>0 else 0,
                    'turnover':sum(x[4]*x[5] for x in prior[-23:])+c*v}
        window.append(r); prev=r
    return out

def signal(rule,f,btc):
    if not f or f['turnover']<250000: return False
    x=f['f4']
    if not v2.bullish(x) or not x['c']>x['ema20']>x['ema50'] or not 0<x['atr']/x['c']<.10: return False
    momentum=55<=x['rsi']<=70 and x['ret']>0
    if rule=='momentum_4h': return momentum and f['closed_at']==f['four_closed_at']
    if rule=='momentum_hourly': return momentum and (f['pullback'] or (f['breakout'] and f['vol_ratio']>=1.5))
    if rule=='relative_breakout':
        return bool(btc and v2.bullish(btc['f4']) and x['ret']>max(0,btc['f4']['ret'])
            and f['breakout'] and f['vol_ratio']>=1.5 and x['rsi']<=70)
    raise ValueError('unknown rule')

def rank(feat,t,rule):
    btc=feat.get('BTC-EUR',{}).get(t)
    return sorted(((f['f4']['ret'],m,f) for m,fs in feat.items()
                   if (f:=fs.get(t)) and signal(rule,f,btc)),key=lambda z:(-z[0],z[1]))

def new_state():
    return {'version':VERSION,'rule':PAPER_RULE,'balance':100.,'peak':100.,'dd':0.,
            'position':None,'halted':False,'invalid':False,'ledger':[]}

def equity(s,price,friction):
    return s['balance'] if not s['position'] else s['balance']+pnl(s['position'],price,friction)
def pnl(p,price,friction): return p['q']*price*(1-friction)*(1-FEE)-STAKE
def mark(s,eq):
    s['peak']=max(s['peak'],eq); s['dd']=max(s['dd'],s['peak']-eq)
def breach(s,eq): return eq<=90 or s['peak']-eq>=10

def plan(m,f,ask,friction,t,bid=None):
    if not math.isfinite(ask) or ask<=0: return None
    stop=f['f4']['c']-1.5*f['f4']['atr']
    if not 0<stop<(bid if bid is not None else ask): return None
    q=STAKE*(1-FEE)/(ask*(1+friction))
    p={'market':m,'entry_ms':t,'ask':ask,'q':q,'stop':stop}
    risk=-pnl(p,stop,friction)
    if not 0<risk<=1: return None
    p['risk_eur']=risk
    p['target']=(STAKE+max(2,2*risk))/(q*(1-friction)*(1-FEE))
    return p

def close(s,price,friction,t,reason):
    p=s['position']; profit=pnl(p,price,friction)
    s['balance']+=profit; s['position']=None; mark(s,s['balance'])
    s['ledger'].append({**p,'exit_ms':t,'exit_price':price,'pnl':round(profit,8),'reason':reason})
    if breach(s,s['balance']): s['halted']=True

def historical(rows,feat,start,end,rule,friction):
    data={m:{r[0]:r for r in rr} for m,rr in rows.items()}
    s=new_state(); s['rule']=rule; missed=0
    for t in range(start,end,H):
        if not s['position'] and not s['halted'] and s['balance']>=STAKE and t+H<end:
            for _,m,f in rank(feat,t-H,rule):
                r=data[m].get(t)
                if r is None: missed+=1; break
                p=plan(m,f,r[1],friction,t)
                if p and not breach(s,s['balance']-p['risk_eur']): s['position']=p; break
        p=s['position']
        if not p: continue
        r=data[p['market']].get(t)
        if r is None: s['invalid']=True; break
        _,o,h,l,c,v=r
        if o<=p['stop']: close(s,o,friction,t,'gap_stop')
        elif l<=p['stop']: close(s,p['stop'],friction,t,'stop')
        elif h>=p['target']: close(s,p['target'],friction,t,'target')
        else:
            eq=equity(s,c,friction); mark(s,eq)
            if breach(s,eq): close(s,c,friction,t+H,'risk_halt'); s['halted']=True
            elif t+H-p['entry_ms']>=MAX_HOLD or t+H==end: close(s,c,friction,t+H,'time_or_end')
    return {**metrics(s),'missing_entry_bars':missed,'ledger':s['ledger']}

def metrics(s):
    l=s['ledger']; w=[x['pnl'] for x in l if x['pnl']>0]; losses=[x['pnl'] for x in l if x['pnl']<0]
    return {'net_eur':None if s['invalid'] else round(s['balance']-100,6),'trades':len(l),'wins':len(w),
            'losses':len(losses),'profit_factor':sum(w)/-sum(losses) if losses else None,
            'drawdown_eur':round(s['dd'],6),'halted':s['halted'],'invalid':s['invalid']}

def book_vwap(book,side,amount):
    # amount = quote EUR for asks, base units for bids. Only consume observed levels.
    levels=sorted(((float(p),float(q)) for p,q in book[side]),reverse=side=='bids')
    remaining=amount; qty=cost=0.
    for p,q in levels:
        if not all(math.isfinite(x) and x>0 for x in (p,q)): raise ValueError('invalid book')
        take=min(q,remaining/p if side=='asks' else remaining)
        qty+=take; cost+=take*p
        remaining-=take*p if side=='asks' else take
        if remaining<=1e-10: return cost/qty
    raise ValueError('insufficient observed depth')

def quote(get,m):
    b=get('/'+m+'/book',depth=100)
    bids=[float(p) for p,q in b['bids']]; asks=[float(p) for p,q in b['asks']]
    if not bids or not asks or not 0<max(bids)<=min(asks): raise ValueError('invalid or crossed book')
    return b,now()

def paper_step(s,get,clock=now):
    stamp=clock(); cutoff=stamp//H*H; previous=s.get('last_check_ms')
    report={'checked_utc':iso(stamp),'rule':PAPER_RULE,'action':'cash','errors':{},'candidate_count':0,
            'gap_hours':None if previous is None else round((stamp-previous)/H,3)}
    s['last_check_ms']=stamp
    if previous is not None and stamp-previous>2*H: s['monitoring_gaps']=s.get('monitoring_gaps',0)+1
    if s['position']:
        p=s['position']
        try:
            b,qt=quote(get,p['market']); bid=book_vwap(b,'bids',p['q']); eq=equity(s,bid,PAPER_FRICTION); mark(s,eq)
            report.update({'market':p['market'],'bid_vwap':bid,'quote_utc':iso(qt),'marked_equity':eq,'action':'hold'})
            reason=None
            if bid<=p['stop']: reason='sampled_stop'
            elif bid>=p['target']: reason='sampled_target'
            elif breach(s,eq): reason='sampled_risk_halt'
            elif qt-p['entry_ms']>=MAX_HOLD: reason='sampled_time_exit'
            if reason:
                close(s,bid,PAPER_FRICTION,qt,reason)
                if reason=='sampled_risk_halt': s['halted']=True
                report['action']=reason
        except Exception as e:
            report['errors'][p['market']]=str(e); report['action']='holding_unpriced'
        return report
    if s['halted'] or s['invalid'] or s['balance']<STAKE:
        report['action']='halted'; return report
    if stamp-cutoff>MAX_ENTRY_DELAY or s.get('last_signal_ms',-1)>=cutoff-H:
        report['action']='no_new_fresh_signal'; return report
    s['last_signal_ms']=cutoff-H
    feat={}
    for m in MARKETS:
        try:
            raw=get('/'+m+'/candles',interval='1h',start=cutoff-WARM_HOURS*H,end=cutoff,limit=1440)
            rows=clean(raw,cutoff-WARM_HOURS*H,cutoff)
            f=features(rows)
            if cutoff-H not in f or f[cutoff-H]['f4'].get('daily') is None: raise ValueError('missing current signal or daily warmup')
            feat[m]=f
        except Exception as e: report['errors'][m]=str(e)
    report['markets_ready']=len(feat)
    if 'BTC-EUR' not in feat or len(feat)<8:
        report['action']='insufficient_coverage'; return report
    candidates=rank(feat,cutoff-H,PAPER_RULE); report['candidate_count']=len(candidates)
    for _,m,f in candidates:
        try:
            b,qt=quote(get,m)
            if qt-cutoff>MAX_ENTRY_DELAY: report['action']='signal_expired'; break
            ask=book_vwap(b,'asks',STAKE); bestbid=max(float(p) for p,q in b['bids'])
            p=plan(m,f,ask,PAPER_FRICTION,qt,bestbid)
            if not p or breach(s,s['balance']-p['risk_eur']): continue
            bid=book_vwap(b,'bids',p['q'])
            if bid<=p['stop'] or (ask-bid)/ask>.003: continue
            s['position']=p; mark(s,equity(s,bid,PAPER_FRICTION))
            report.update({'action':'paper_entry','market':m,'quote_utc':iso(qt),'ask_vwap':ask,'bid_vwap':bid,'marked_equity':equity(s,bid,PAPER_FRICTION)})
            break
        except Exception as e: report['errors'][m]=str(e); break
    return report

def save(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False),encoding='utf-8'); tmp.replace(path)

def paper(path,report_path,get):
    # State is initialized explicitly at deployment. Missing/corrupt state never resets.
    s=json.loads(path.read_text(encoding='utf-8'))
    if s['version']!=VERSION or s['rule']!=PAPER_RULE: raise ValueError('state version mismatch')
    digest=hashlib.sha256()
    for module in ('research_v3.py','research_v2.py','backtest.py','collect.py'):
        digest.update(module.encode()); digest.update(Path(module).read_bytes())
    fingerprint=digest.hexdigest()
    if s.get('started_utc') is None:
        if s['ledger'] or s['position'] or s['balance']!=100.: raise ValueError('invalid initial state')
        s['started_utc']=iso(now()); s['fingerprint']=fingerprint
    elif s.get('fingerprint')!=fingerprint:
        raise ValueError('frozen strategy/dependency changed; preserve state and start a separately versioned experiment')
    result=paper_step(s,get)
    s['last_report']=result
    save(path,s)
    report={'status':'paper_only','version':VERSION,'started_utc':s['started_utc'],'fingerprint':s['fingerprint'],'last_check':result,
            'metrics_realized':metrics(s),'position':s['position'],'monitoring_gaps':s['monitoring_gaps'],
            'limitations':['Virtual money only. Hourly sampled quotes, not continuous stops; missed checks can exceed 1 EUR risk. No retroactive fills. Observed book is not guaranteed executable; additional 0.3% friction each side plus 0.25% fee. No taxes. No empirical edge established.']}
    save(report_path,report)

def research(out,days,get):
    end=now()//DAY*DAY; start=end-days*DAY; rows={}; errors={}; coverage={}
    for m in MARKETS:
        try:
            rr=download(m,start-WARM_HOURS*H,end,get)
            coverage[m]={'observed':len(rr),'expected':(end-start)//H+WARM_HOURS,'first':iso(rr[0][0]) if rr else None}
            if len(rr)<WARM_HOURS: raise ValueError('short history')
            rows[m]=rr
        except Exception as e: errors[m]=str(e)
    if 'BTC-EUR' not in rows or len(rows)<8: raise ValueError('insufficient research coverage')
    feat={m:features(rr) for m,rr in rows.items()}
    split=start+int(days*.6)*DAY
    results={r:{label:{str(f):historical(rows,feat,a,b,r,f) for f in FRICTIONS}
                for label,a,b in [('early',start,split),('late',split,end)]} for r in RULES}
    save(out,{'status':'exploratory_not_validated','generated_utc':iso(now()),'start':iso(start),'end_exclusive':iso(end),
        'coverage':coverage,'errors':errors,'rules':RULES,'fee_each_side':FEE,'frictions':FRICTIONS,'results':results,
        'limitations':['Same historical interval previously inspected. Not independent validation. No parameter tuning, fixed current universe, survivorship bias. OHLC next-open simulation differs from sampled prospective book fills. Missing held-position data invalidate result. Drawdown sampled at candle closes and executions. No taxes.']})

class Tests(unittest.TestCase):
    def f(self):
        return {'f4':{'c':100.,'atr':2.,'ema20':99.,'ema50':98.,'rsi':60.,'ret':.1,
                      'daily':{'close':100.,'ema20':99.,'ema50':98.}},
                'c':100.,'turnover':1e6,'pullback':True,'breakout':False,'vol_ratio':1.,'closed_at':FOUR,'four_closed_at':FOUR}
    def test_partial_aggregate(self):
        rr=[(i*H,100,101,99,100,10) for i in range(4)]
        self.assertEqual(len(aggregate4(rr)),1); self.assertEqual(aggregate4(rr[:-1]),[])
    def test_clean_duplicates(self):
        r=(0,100,101,99,100,1); self.assertEqual(len(clean([r,r],0,H)),1)
        with self.assertRaises(ValueError): clean([r,(0,100,102,99,100,1)],0,H)
    def test_feature_causality(self):
        rr=[(i*H,100+i*.01,101+i*.01,99+i*.01,100+i*.01,10000) for i in range(1500)]
        a=features(rr[:1401]); b=features(rr); self.assertEqual(a[1400*H],b[1400*H])
        self.assertLessEqual(a[1400*H]['four_closed_at'],1401*H)
    def test_rule(self):
        f=self.f(); self.assertTrue(signal(PAPER_RULE,f,None)); self.assertFalse(signal('relative_breakout',f,None))
    def test_plan(self):
        p=plan('X',self.f(),100.,.003,0); self.assertIsNotNone(p)
        self.assertLessEqual(-pnl(p,p['stop'],.003),1); self.assertGreaterEqual(pnl(p,p['target'],.003)+1e-9,2)
    def test_book(self):
        b={'asks':[[10,1],[11,2]],'bids':[[9,1],[8,2]]}
        self.assertAlmostEqual(book_vwap(b,'asks',21),10.5); self.assertAlmostEqual(book_vwap(b,'bids',2),8.5)
        with self.assertRaises(ValueError): book_vwap(b,'bids',9)
    def test_history_stop_first(self):
        f=self.f(); t=H; rows={'X':[(t,100,120,95,100,1000)]}; feat={'X':{0:f}}
        r=historical(rows,feat,t,t+2*H,PAPER_RULE,.003); self.assertEqual(r['ledger'][0]['reason'],'stop')
    def test_history_gap(self):
        f=self.f(); t=H; rows={'X':[(t,100,101,99,100,1000)]}; feat={'X':{0:f}}
        r=historical(rows,feat,t,t+3*H,PAPER_RULE,.003); self.assertTrue(r['invalid'])
    def test_paper_failure_keeps_position(self):
        s=new_state(); s['position']=plan('X',self.f(),100.,.003,0)
        def fail(*a,**k): raise OSError('offline')
        r=paper_step(s,fail,clock=lambda:2*H); self.assertEqual(r['action'],'holding_unpriced'); self.assertIsNotNone(s['position'])
    def test_paper_halted(self):
        s=new_state(); s['halted']=True
        def fail(*a,**k): raise AssertionError('no request expected')
        self.assertEqual(paper_step(s,fail,clock=lambda:H)['action'],'halted')

def main():
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['test','paper','research']); p.add_argument('--days',type=int,default=730); a=p.parse_args()
    if a.mode=='test':
        r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); raise SystemExit(0 if r.wasSuccessful() else 1)
    import collect
    try:
        if a.mode=='paper': paper(Path('paper_v3_state.json'),Path('paper_v3_latest.json'),collect.get)
        else: research(Path('research_v3.json'),a.days,collect.get)
    finally: collect.close_ws()
if __name__=='__main__': main()
