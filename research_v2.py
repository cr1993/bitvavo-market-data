"""Read-only exploratory walk-forward research; requires existing backtest.py and collect.py.
No account access, orders or live signals. All times UTC, 4h candle open timestamps.
"""
import argparse, json, math, statistics, time, unittest
from pathlib import Path
from datetime import datetime, timezone
import backtest as base

STEP, DAY = base.STEP, base.DAY
FEE, STAKE = .0025, 20.0
COSTS = (.001, .003)
RULES = ('breakout','breakout_daily','breakout_btc_daily','pullback_daily','momentum_daily')
TRAIN, TEST = 180, 60
MIN_TRADES = 15

def iso(t): return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()

def features(rows):
    """Only data through the candle close; reset on gaps. Wilder smoothing."""
    out={}; seg=[]; daily=[]; daybuf=[]; day_state=None; e20=e50=atr=up=dn=None
    for r in rows:
        t,o,h,l,c,v=r
        if seg and t-seg[-1][0]!=STEP:
            seg=[]; daily=[]; daybuf=[]; day_state=None; e20=e50=atr=up=dn=None
        prev=seg[-1] if seg else None
        if prev:
            tr=max(h-l,abs(h-prev[4]),abs(l-prev[4])); delta=c-prev[4]
            atr=tr if atr is None else (13*atr+tr)/14
            up=max(0,delta) if up is None else (13*up+max(0,delta))/14
            dn=max(0,-delta) if dn is None else (13*dn+max(0,-delta))/14
        e20=c if e20 is None else e20+2/21*(c-e20)
        e50=c if e50 is None else e50+2/51*(c-e50)
        seg.append(r)
        if t%DAY==0: daybuf=[]
        daybuf.append(r)
        if (t+STEP)%DAY==0:
            if len(daybuf)==6 and daybuf[0][0]%DAY==0:
                daily.append(c)
                if len(daily)>=50:
                    day_state={'close':c,'ema20':base_ema(daily,20),'ema50':base_ema(daily,50)}
            else: daily=[]; day_state=None
            daybuf=[]
        if len(seg)<100: continue
        prev20=seg[-21:-1]; avg=statistics.mean(x[5] for x in prev20)
        out[t]={'c':c,'ema20':e20,'ema50':e50,'atr':atr,'rsi':50 if up+dn==0 else 100*up/(up+dn),
                'high':max(x[2] for x in prev20),'prev':prev[4],'ret':c/seg[-43][4]-1,
                'vol':v/avg if avg else 0,'turnover':sum(x[4]*x[5] for x in seg[-6:]),
                'daily':day_state}
    return out

def base_ema(xs,n):
    a=xs[0]
    for x in xs[1:]: a+=2/(n+1)*(x-a)
    return a

def bullish(f):
    d=f.get('daily') if f else None
    return bool(d and d['close']>d['ema20']>d['ema50'])

def signal(rule,f,btc):
    c=f['c']; a=f['ema20']; b=f['ema50']; trend=c>a>b
    if f['turnover']<250000 or not 0<f['atr']/c<.10: return False
    if rule!='breakout' and not bullish(f): return False
    if rule=='breakout_btc_daily' and not bullish(btc): return False
    if rule.startswith('breakout'): return trend and c>f['high'] and f['vol']>=1.5
    if rule=='pullback_daily': return a>b and f['prev']<=a<c and f['rsi']<65
    return trend and 55<=f['rsi']<=70 and f['ret']>0

def simulate(data,feat,start,end,rule,friction,state=None):
    """One spot position, costs on both sides. Gap in held asset invalidates run.
    Drawdown at observed candle closes plus executions, not intrabar extremes.
    """
    s=dict(state or {'balance':100.,'peak':100.,'dd':0.,'halted':False,'invalid':False})
    initial=s['balance']; trades=[]; pos=None; skips=0
    def value(p): return pos['q']*p*(1-friction)*(1-FEE)-STAKE
    def mark(equity):
        s['peak']=max(s['peak'],equity); s['dd']=max(s['dd'],s['peak']-equity)
    def breach(equity): return equity<=90 or s['peak']-equity>=10
    def finish(p,reason,t):
        nonlocal pos
        pnl=value(p); s['balance']+=pnl; mark(s['balance'])
        trades.append({'market':pos['m'],'entry_ms':pos['t'],'exit_bar_ms':t,'pnl':round(pnl,6),'reason':reason})
        pos=None
        if breach(s['balance']): s['halted']=True
    def process(r,t):
        _,o,h,l,c,v=r
        if o<=pos['stop']: finish(o,'gap_stop',t)
        elif l<=pos['stop']: finish(pos['stop'],'stop',t)
        elif h>=pos['target']: finish(pos['target'],'target',t)
        else:
            eq=s['balance']+value(c); mark(eq)
            if breach(eq): finish(c,'risk_halt_close',t); s['halted']=True
            elif t-pos['t']>=41*STEP or t+STEP==end: finish(c,'time_or_boundary',t)
    if not s['invalid'] and rule is not None:
        for t in range(start,end,STEP):
            if pos:
                r=data[pos['m']].get(t)
                if r is None: s['invalid']=True; break
                process(r,t); continue
            if s['halted'] or s['balance']<STAKE or t+STEP>=end: continue
            prev=t-STEP; btc=feat.get('BTC-EUR',{}).get(prev)
            candidates=[(f['ret'],m,f) for m,fs in feat.items() if (f:=fs.get(prev)) and signal(rule,f,btc)]
            for _,m,f in sorted(candidates,key=lambda x:(-x[0],x[1])):
                # Missing execution bar: no fill assumed; do not choose a fallback based on future availability.
                r=data[m].get(t)
                if r is None: skips+=1; break
                o=r[1]; q=STAKE*(1-FEE)/(o*(1+friction)); stop=f['c']-1.5*f['atr']
                if not 0<stop<o: continue
                risk=STAKE-q*stop*(1-friction)*(1-FEE)
                if not 0<risk<=1: continue
                target=(STAKE+max(2,2*risk))/(q*(1-friction)*(1-FEE))
                pos={'m':m,'t':t,'q':q,'stop':stop,'target':target}
                process(r,t); break
    wins=sum(x['pnl']>0 for x in trades); losses=sum(x['pnl']<0 for x in trades)
    return {'status':'invalid_gap' if s['invalid'] else 'experimental','net_eur':None if s['invalid'] else round(s['balance']-initial,6),
            'trades':len(trades),'wins':wins,'losses':losses,'max_drawdown_eur':round(s['dd'],6),
            'worst_trade_eur':min((x['pnl'] for x in trades),default=None),'missing_entry_bars':skips,
            'state':s,'ledger':trades}

def select(training):
    eligible=[]
    for rule,cases in training.items():
        if all(x['status']=='experimental' and x['trades']>=MIN_TRADES and x['net_eur']>0 and not x['state']['halted'] for x in cases.values()):
            eligible.append((min(x['net_eur'] for x in cases.values()),rule))
    return sorted(eligible,key=lambda x:(-x[0],x[1]))[0][1] if eligible else None

def walk(rows,start,end):
    data={m:{r[0]:r for r in rr} for m,rr in rows.items()}; feat={m:features(rr) for m,rr in rows.items()}
    states={str(f):None for f in COSTS}; folds=[]
    for a in range(start+TRAIN*DAY,end-TEST*DAY+1,TEST*DAY):
        b=a+TEST*DAY
        training={r:{str(f):simulate(data,feat,a-TRAIN*DAY,a,r,f) for f in COSTS} for r in RULES}
        chosen=select(training)
        test={}
        for f in COSTS:
            k=str(f); test[k]=simulate(data,feat,a,b,chosen,f,states[k]); states[k]=test[k]['state']
        folds.append({'train_start':iso(a-TRAIN*DAY),'test_start':iso(a),'test_end_exclusive':iso(b),'selected':chosen,'train':training,'test':test})
    totals={}
    for k,s in states.items():
        if s is None: continue
        trades=sum(x['test'][k]['trades'] for x in folds); wins=sum(x['test'][k]['wins'] for x in folds)
        totals[k]={'net_eur':None if s['invalid'] else round(s['balance']-100,6),'drawdown_eur':round(s['dd'],6),'trades':trades,'wins':wins,'halted':s['halted'],'invalid':s['invalid']}
    return {'folds':folds,'totals':totals}

class Tests(unittest.TestCase):
    def setup_case(self):
        t=STEP; f={'c':100,'ema20':99,'ema50':98,'atr':2,'rsi':60,'ret':.1,'vol':2,'turnover':1e6,'prev':99,'high':99,'daily':{'close':100,'ema20':99,'ema50':98}}
        return t,{'X-EUR':{0:f}}
    def test_stop_first(self):
        t,f=self.setup_case(); d={'X-EUR':{t:(t,100,120,95,100,10000)}}
        x=simulate(d,f,t,t+2*STEP,'breakout',.001); self.assertEqual(x['ledger'][0]['reason'],'stop'); self.assertLess(x['net_eur'],0)
    def test_gap(self):
        t,f=self.setup_case(); d={'X-EUR':{t:(t,100,101,99,100,10000)}}
        x=simulate(d,f,t,t+3*STEP,'breakout',.001); self.assertIsNone(x['net_eur']); self.assertTrue(x['state']['invalid'])
    def test_no_future(self):
        rows=[(i*STEP,100+i*.01,101+i*.01,99+i*.01,100+i*.01,10000) for i in range(400)]
        self.assertEqual(features(rows[:350])[349*STEP],features(rows)[349*STEP]); self.assertIsNone(features(rows)[100*STEP]['daily'])
    def test_drawdown_from_unrealized_peak(self):
        t,f=self.setup_case(); d={'X-EUR':{t:(t,100,108,99,108,10000),t+STEP:(t+STEP,108,109,96,98,10000)}}
        x=simulate(d,f,t,t+3*STEP,'breakout',.001); self.assertGreater(x['max_drawdown_eur'],2)
    def test_carry_halt(self):
        t,f=self.setup_case(); d={'X-EUR':{t:(t,100,120,95,100,10000)}}
        x=simulate(d,f,t,t+2*STEP,'breakout',.001,{'balance':90.,'peak':100.,'dd':10.,'halted':True,'invalid':False}); self.assertEqual(x['trades'],0)
    def test_no_selection(self):
        x={'status':'experimental','trades':20,'net_eur':1,'state':{'halted':False}}
        self.assertIsNone(select({'breakout':{'.001':x,'.003':{**x,'net_eur':-1}}}))
    def test_selection(self):
        x={'status':'experimental','trades':20,'net_eur':1,'state':{'halted':False}}
        self.assertEqual(select({'breakout':{'.001':x,'.003':x}}),'breakout')
    def test_no_missing_entry_fallback(self):
        t,f=self.setup_case(); f['Y-EUR']={0:{**f['X-EUR'][0],'ret':.05}}; d={'X-EUR':{},'Y-EUR':{t:(t,100,120,95,100,10000)}}
        x=simulate(d,f,t,t+2*STEP,'breakout',.001); self.assertEqual(x['trades'],0); self.assertEqual(x['missing_entry_bars'],1)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--self-test',action='store_true'); p.add_argument('--days',type=int,default=730); p.add_argument('--out',default='research_v2_out'); args=p.parse_args()
    if args.self_test:
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); raise SystemExit(0 if result.wasSuccessful() else 1)
    if args.days<TRAIN+TEST: raise SystemExit('Not enough days')
    import collect
    end=int(time.time()*1000)//DAY*DAY; start=end-args.days*DAY; rows={}; coverage={}; errors={}
    try:
        for m in base.MARKETS:
            try:
                rr=base.download(m,start,end,collect.get); coverage[m]={'candles':len(rr),'expected':(end-start)//STEP,'first':iso(rr[0][0]) if rr else None,'last':iso(rr[-1][0]) if rr else None}
                if len(rr)<200: raise ValueError('Insufficient history')
                rows[m]=rr
            except Exception as e: errors[m]=str(e)
    finally: collect.close_ws()
    if 'BTC-EUR' not in rows or len(rows)<3: raise SystemExit('Insufficient coverage')
    results=walk(rows,start,end); out=Path(args.out); out.mkdir(parents=True,exist_ok=True)
    report={'status':'exploratory_not_validated','generated_utc':datetime.now(timezone.utc).isoformat(),'start':iso(start),'end_exclusive':iso(end),'coverage':coverage,'errors':errors,'rules':RULES,'fee_each_side':FEE,'friction_each_side':COSTS,'training_days':TRAIN,'test_days':TEST,'min_training_trades_each_cost':MIN_TRADES,**results,'limitations':['Historical data already inspected in v1; not a fresh independent holdout. Fixed current watchlist and survival bias. No historical spread or order book. Simulated next-open execution; stops may gap. Candle close drawdown excludes unobserved intrabar excursions. Missing held-position candles invalidate the run, never imputed. Model closes positions at fold boundaries; balance and risk halt carry across folds. No tax calculation. No trading signal or account access.']}
    (out/'research_v2.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    lines=['# Walk-forward research v2 — exploratory only','',report['generated_utc'],'','| Test start UTC | Selected using preceding 180 days | Trades low/high friction | Net EUR low/high friction |','|---|---|---:|---:|']
    for f in results['folds']:
        x,y=(f['test'][str(k)] for k in COSTS); lines.append(f"| {f['test_start']} | {f['selected'] or 'cash'} | {x['trades']} / {y['trades']} | {x['net_eur']} / {y['net_eur']} |")
    lines+=['','Totals: '+str(results['totals']),'','Coverage: '+str(coverage),'','Errors: '+str(errors),'']+report['limitations']
    (out/'research_v2.md').write_text('\n'.join(lines),encoding='utf-8')

if __name__=='__main__': main()
