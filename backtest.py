"""Read-only research. No account access. Python 3.12; uses existing collect.py."""
import argparse, json, math, statistics, time
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict

STEP=14_400_000
DAY=6*STEP
MARKETS=[s+'-EUR' for s in 'BTC ETH SOL XRP LINK HYPE LTC ALGO ENA KAIA DOT STRK ICNT'.split()]
STRATEGIES=('momentum','pullback','breakout','mean_reversion','relative_strength')
FEE=.0025
STAKE=20.0

def clean(raw,start,end):
    seen={}
    for r in raw:
        t=int(r[0]); a=[float(x) for x in r[1:6]]
        if not start<=t<end: continue
        o,h,l,c,v=a
        if t%STEP or not all(math.isfinite(x) for x in a) or min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c):
            raise ValueError('invalid OHLCV')
        row=(t,*a)
        if t in seen and seen[t]!=row: raise ValueError('conflicting duplicate')
        seen[t]=row
    return sorted(seen.values())

def download(m,start,end,get):
    raw=[]
    for a in range(start,end,1000*STEP):
        b=min(end,a+1000*STEP)
        raw.extend(get('/'+m+'/candles',interval='4h',start=a,end=b,limit=1001))
    return clean(raw,start,end)

def features(rows):
    out={}; segment=[]; e20=e50=None
    for r in rows:
        if segment and r[0]-segment[-1][0]!=STEP: segment=[]; e20=e50=None
        segment.append(r); c=r[4]
        e20=c if e20 is None else e20+2/21*(c-e20)
        e50=c if e50 is None else e50+2/51*(c-e50)
        if len(segment)<100: continue
        w=segment[-15:]; tr=[max(b[2]-b[3],abs(b[2]-a[4]),abs(b[3]-a[4])) for a,b in zip(w,w[1:])]
        atr=statistics.mean(tr); ds=[b[4]-a[4] for a,b in zip(w,w[1:])]; up=sum(max(0,d) for d in ds); dn=sum(max(0,-d) for d in ds)
        rsi=50 if up+dn==0 else 100*up/(up+dn)
        prev=segment[-21:-1]; avg=statistics.mean(x[5] for x in prev)
        out[r[0]]={'c':c,'ema20':e20,'ema50':e50,'atr':atr,'rsi':rsi,'high':max(x[2] for x in prev),'ret':c/segment[-43][4]-1,'vol':r[5]/avg if avg else 0,'turnover':sum(x[4]*x[5] for x in segment[-6:]),'prev':segment[-2][4]}
    return out

def signal(s,f,btc):
    c=f['c']; a=f['ema20']; b=f['ema50']; trend=c>a>b
    if f['turnover']<250000 or not 0<f['atr']/c<.10: return False
    if s=='momentum': return trend and 55<=f['rsi']<=70 and f['ret']>0
    if s=='pullback': return a>b and f['prev']<=a and c>a and f['rsi']<65
    if s=='breakout': return trend and c>f['high'] and f['vol']>=1.5
    if s=='mean_reversion': return a>b and f['rsi']<35 and c<f['prev'] and c<a
    return trend and btc is not None and f['ret']>max(0,btc['ret']) and f['rsi']<=70

def net_exit(q,p,friction): return q*p*(1-friction)*(1-FEE)-STAKE

def simulate(data,feat,start,end,strategy,friction):
    balance=100.; peak=100.; dd=0.; trades=[]; pos=None; halted=False; missing_exit=False
    def finish(p,reason,t):
        nonlocal balance,peak,dd,pos,halted
        pnl=net_exit(pos['q'],p,friction); balance+=pnl; peak=max(peak,balance); dd=max(dd,peak-balance)
        trades.append({'market':pos['m'],'entry_utc_ms':pos['t'],'exit_utc_ms':t,'pnl':round(pnl,6),'reason':reason})
        pos=None
        if balance<=90 or peak-balance>=10: halted=True
    for t in range(start,end,STEP):
        if pos:
            r=data[pos['m']].get(t)
            if r is None:
                # Cannot infer an execution during a data gap. Do not report a valid result.
                missing_exit=True; break
            _,o,h,l,c,v=r
            if o<=pos['stop']: finish(o,'gap_stop',t)
            elif l<=pos['stop']: finish(pos['stop'],'stop',t)
            elif h>=pos['target']: finish(pos['target'],'target',t)
            elif t-pos['t']>=41*STEP or t+STEP==end: finish(c,'time_or_end',t+STEP)
            else:
                equity=balance+net_exit(pos['q'],c,friction); dd=max(dd,peak-equity)
            continue
        if halted or balance<STAKE or t+STEP>=end: continue
        prev=t-STEP; btc=feat.get('BTC-EUR',{}).get(prev)
        candidates=[]
        for m,fs in feat.items():
            f=fs.get(prev); r=data[m].get(t)
            if f and r and signal(strategy,f,btc): candidates.append((f['ret'],m,f,r))
        for _,m,f,r in sorted(candidates,key=lambda x:(-x[0],x[1])):
            # Signal on closed candle; market entry next open plus adverse execution.
            o=r[1]; entry=o*(1+friction); q=STAKE*(1-FEE)/entry
            stop=f['c']-1.5*f['atr']
            if not 0<stop<o: continue
            risk=-net_exit(q,stop,friction)
            if not 0<risk<=1: continue
            # Mathematical target, not a forecast or identified resistance.
            target=(STAKE+max(2,2*risk))/(q*(1-friction)*(1-FEE))
            pos={'m':m,'t':t,'q':q,'stop':stop,'target':target}
            # Conservatively resolve same-candle ambiguity in favor of stop.
            if r[3]<=stop: finish(stop,'stop',t)
            elif r[2]>=target: finish(target,'target',t)
            else: dd=max(dd,peak-(balance+net_exit(q,r[4],friction)))
            break
    wins=sum(x['pnl']>0 for x in trades); losses=sum(x['pnl']<0 for x in trades)
    pnl=sum(x['pnl'] for x in trades)
    return {'status':'invalid_gap' if missing_exit else 'experimental','trades':len(trades),'wins':wins,'losses':losses,'net_eur':None if missing_exit else round(pnl,4),'max_drawdown_eur':round(dd,4),'halted':halted,'worst_trade_eur':min((x['pnl'] for x in trades),default=None),'ledger':trades}

def run(rows,start,end):
    data={m:{r[0]:r for r in rr} for m,rr in rows.items()}; feat={m:features(rr) for m,rr in rows.items()}
    n=(end-start)//STEP; a=start+int(n*.6)*STEP; b=start+int(n*.8)*STEP
    return {s:{label:{str(f):simulate(data,feat,x,y,s,f) for f in (.001,.003)} for label,x,y in [('development',start,a),('validation',a,b),('holdout',b,end)]} for s in STRATEGIES}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--days',type=int,default=730); parser.add_argument('--out',default='research_out'); args=parser.parse_args()
    import collect
    end=int(time.time()*1000)//DAY*DAY; start=end-args.days*DAY; rows={}; errors={}; coverage={}
    try:
        for m in MARKETS:
            try:
                rr=download(m,start,end,collect.get); coverage[m]={'candles':len(rr),'expected':(end-start)//STEP,'first':rr[0][0] if rr else None,'last':rr[-1][0] if rr else None}
                if len(rr)<200: raise ValueError('insufficient history')
                rows[m]=rr
            except Exception as e: errors[m]=str(e)
    finally: collect.close_ws()
    if 'BTC-EUR' not in rows or len(rows)<3: raise SystemExit('Insufficient coverage; no report')
    results=run(rows,start,end); p=Path(args.out); p.mkdir(parents=True,exist_ok=True)
    report={'status':'experimental_only','generated_utc':datetime.now(timezone.utc).isoformat(),'start_ms':start,'end_ms':end,'coverage':coverage,'errors':errors,'fee_each_side':FEE,'friction_each_side':[.001,.003],'results':results,'limitations':['Current watchlist: survivorship and selection bias. No historical spread/order book or delisted assets. Fixed exploratory rules, no tuning. Chronological segments reset capital; not a continuous equity curve. OHLC fills are approximations; stop first on ambiguous candles, gaps can exceed risk. No taxes. Not an entry signal. Holdout is no longer unseen after first inspection. No empirical edge established.']}
    (p/'backtest.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    lines=['# Experimental backtest (not a trading signal)','',report['generated_utc'],'','| Strategy | Holdout trades | Net EUR (0.1% friction/side) | Net EUR (0.3% friction/side) | Drawdown EUR |','|---|---:|---:|---:|---:|']
    for s,r in results.items():
        x=r['holdout']['0.001']; y=r['holdout']['0.003']; lines.append(f"| {s} | {x['trades']} | {x['net_eur']} | {y['net_eur']} | {x['max_drawdown_eur']} |")
    lines+=['','Coverage: '+str(coverage),'','Errors: '+str(errors),'']+report['limitations']
    (p/'backtest.md').write_text('\n'.join(lines))

if __name__=='__main__': main()
