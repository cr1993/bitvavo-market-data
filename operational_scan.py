"""Operational market screening, public data only. No trades or validated signals.
Preserves collect.py and its fingerprint for the frozen paper experiment.
"""
import json
import math
import os
import unittest
from pathlib import Path
from datetime import datetime, timezone
import collect as c

STAKE=20.
FEE=.0025
FRICTION=.003
MAX_QUOTE_AGE=120_000
MAX_SCREEN_AGE=10*60_000
MIN_VOL=250000
MAX_SPREAD_PCT=.3
MAX_ATR_PCT=4.
TF=('1h','4h','1d')
# Operational watchlist extension only; preserve frozen research dependencies.
EXTRA_WATCH=('BNB',)
def operational_watchlist():
    return list(dict.fromkeys([*c.WATCH,*EXTRA_WATCH]))
STABLES={'EURC-EUR','USDC-EUR','USDT-EUR','DAI-EUR','EURI-EUR','PYUSD-EUR'}
def ms(s): return int(datetime.fromisoformat(s).timestamp()*1000)
def fresh(stamp,now,limit):
    return -2000<=now-ms(stamp)<=limit

def vwap(levels,amount,side):
    if amount<=0: raise ValueError('invalid amount')
    remaining=amount; qty=cost=0.
    for p,q in sorted(levels,reverse=side=='bid'):
        if not (math.isfinite(p) and math.isfinite(q) and p>0 and q>0): raise ValueError('invalid depth')
        take=min(q,remaining/p if side=='ask' else remaining)
        qty+=take; cost+=p*take
        remaining-=p*take if side=='ask' else take
        if remaining<=1e-10: return cost/qty
    raise ValueError('insufficient observed depth')

def plan(h,book):
    # Fixed 20 EUR inclusive of modeled entry fee. Use observed asks; adverse
    # execution friction on both sides. Exit levels are historical range
    # boundaries, not guaranteed fills or forecasts.
    ask=vwap(book['asks'],STAKE,'ask')
    stop=h['low20']; target=h['high20']
    q=STAKE*(1-FEE)/(ask*(1+FRICTION))
    bid=vwap(book['bids'],q,'bid')
    loss=STAKE-q*stop*(1-FRICTION)*(1-FEE)
    gain=q*target*(1-FRICTION)*(1-FEE)-STAKE
    flags=[]
    if not 0<stop<bid<=ask<target: flags.append('levels_not_ordered_around_book')
    if ask-stop<h['atr14']: flags.append('stop_distance_below_one_4h_ATR')
    if not 0<loss<=1: flags.append('loss_limit')
    if loss<=0 or gain<2*loss: flags.append('reward_risk_below_2')
    if book['spread_pct']>MAX_SPREAD_PCT: flags.append('spread_too_wide')
    return {'ask_vwap':ask,'bid_vwap':bid,'capital_eur':STAKE,'stop_reference':stop,
        'target_reference':target,'estimated_loss_eur':loss,'estimated_gain_eur':gain,
        'reward_risk':gain/loss if loss>0 else None,'flags':flags}

def screen(report,now):
    rows=[]
    for t in report['market_overview']:
        m=t['market']; d=report['detail'].get(m)
        if not d: continue
        row={'market':m,'last':t['last'],'ticker_utc':t['ticker_utc'],'change_24h_pct':t['change_24h_pct'],
            'volume_24h_eur':t['volume_24h_eur'],'flags':[]}
        flags=row['flags']
        if not all(k in d for k in (*TF,'book')): flags.append('incomplete_indicators_or_book'); rows.append(row); continue
        h=d['4h']; day=d['1d']
        row.update({'atr_4h_pct':h['atr_pct'],'rsi_4h':h['rsi14'],'trend_daily':day['close']>day['ema20']>day['ema50'],
                    'trend_4h':h['close']>h['ema20']>h['ema50'],'volume_ratio_4h':h['volume_ratio_vs_previous20'],
                    'last_closed_utc':{k:d[k]['last_closed_utc'] for k in TF}})
        if m in STABLES: flags.append('stablecoin')
        if t['volume_24h_eur']<MIN_VOL: flags.append('low_turnover')
        if not row['trend_daily'] or not row['trend_4h']: flags.append('trend_not_aligned')
        if not 0<h['atr_pct']<=MAX_ATR_PCT: flags.append('atr_above_screen_limit')
        if not fresh(t['ticker_utc'],now,MAX_SCREEN_AGE): flags.append('ticker_stale')
        for tf in TF:
            last=ms(d[tf]['last_closed_utc'])
            expected=now//c.INTERVALS[tf]*c.INTERVALS[tf]
            if last!=expected or not fresh(d[tf]['retrieved_utc'],now,MAX_SCREEN_AGE): flags.append('stale_'+tf)
        try:
            p=plan(h,d['book']); row['range_scenario']=p
            flags.extend(p['flags'])
        except Exception as e: flags.append('invalid_book_or_levels: '+str(e))
        rows.append(row)
    return rows

def execute():
    started=c.now_ms()
    identity={'run_id':os.environ.get('GITHUB_RUN_ID'),'trigger_sha':os.environ.get('GITHUB_SHA'),
              'event':os.environ.get('GITHUB_EVENT_NAME'),'started_utc':c.iso(started)}
    report=None
    try:
        c.WATCH=operational_watchlist()
        report=c.collect()
        rows=screen(report,c.now_ms())
        # Fresh second observation only for those passing the preliminary screen.
        # Re-read order books, recompute costs, and require the same closed candles.
        for r in rows:
            if r['flags']: continue
            try:
                raw=c.get('/'+r['market']+'/book',depth=100)
                stamp=c.now_ms(); b=c.book_summary(raw)
                p=plan(report['detail'][r['market']]['4h'],b)
                r['rechecked_book']={'retrieved_utc':c.iso(stamp),'spread_pct':b['spread_pct'],
                    'bid_depth_eur_within_1pct':b['bid_depth_eur_within_1pct'],
                    'ask_depth_eur_within_1pct':b['ask_depth_eur_within_1pct'],**p}
                r['flags'].extend(p['flags'])
                if any(ms(r['last_closed_utc'][tf])!=stamp//c.INTERVALS[tf]*c.INTERVALS[tf] for tf in TF):
                    r['flags'].append('candle_boundary_crossed')
            except Exception as e: r['flags'].append('book_recheck_failed: '+str(e))
        end=c.now_ms()
        for r in rows:
            if 'rechecked_book' in r and not fresh(r['rechecked_book']['retrieved_utc'],end,MAX_QUOTE_AGE):
                r['flags'].append('rechecked_book_expired')
        valid=sum(all(k in d for k in (*TF,'book')) for d in report['detail'].values())
        counts={k:sum((t['change_24h_pct']>0 if k=='up' else t['change_24h_pct']<0 if k=='down' else t['change_24h_pct']==0) for t in report['market_overview']) for k in ('up','down','flat')}
        status='unavailable' if not report['market_overview'] or not valid else 'partial' if report['errors'] else 'complete'
        result={**identity,'finished_utc':c.iso(end),'status':status,'breadth':counts,'complete_technical_count':valid,
            'selected_count':len(rows),'errors':report['errors'],'rows':rows,
            'candidates':[r['market'] for r in rows if not r['flags'] and 'rechecked_book' in r],
            'max_book_age_seconds':MAX_QUOTE_AGE//1000,'max_screen_age_seconds':MAX_SCREEN_AGE//1000,
            'cost_assumptions':{'fee_each_side':FEE,'extra_friction_each_side':FRICTION,'taxes_included':False},
            'limitations':['Exploratory screen, not a validated trading strategy. The trend, volatility and stop-distance filters are conservative design choices.',
                'Market-wide overview is based on valid EUR tickers; indicators only for selected markets. Historical extremes are reference levels, not predictions.',
                'Freshness measured at retrieval, not guaranteed exchange-side timestamps. Book expires after 120 seconds; verify again at execution.',
                'No orders, account balance, tax calculations or fundamental verification. A passing candidate requires human review.']}
        if status!='unavailable':
            c.save(report,'out'); c.brief(report,'out')
    except Exception as e:
        result={**identity,'finished_utc':c.iso(c.now_ms()),'status':'unavailable','error':str(e),'candidates':[]}
    finally: c.close_ws()
    Path('operational_latest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(result['status'],result.get('candidates'),flush=True)

class Tests(unittest.TestCase):
    def test_watchlist_bnb(self):
        watch=operational_watchlist()
        self.assertIn('BNB',watch)
        self.assertTrue(set(c.WATCH).issubset(watch))
        self.assertEqual(len(watch),len(set(watch)))
    def test_depth(self):
        self.assertAlmostEqual(vwap([[10,1],[11,2]],21,'ask'),10.5)
        self.assertAlmostEqual(vwap([[9,1],[8,2]],2,'bid'),8.5)
        with self.assertRaises(ValueError): vwap([[10,1]],20,'ask')
    def test_costs(self):
        b={'asks':[[100,5]],'bids':[[99.99,5]],'spread_pct':.01}
        p=plan({'low20':97,'high20':110,'atr14':2},b)
        q=20*.9975/(100*1.003)
        self.assertAlmostEqual(p['estimated_loss_eur'],20-q*97*.997*.9975)
        self.assertAlmostEqual(p['estimated_gain_eur'],q*110*.997*.9975-20)
        self.assertEqual(p['flags'],[])
    def test_risk_reject(self):
        b={'asks':[[100,5]],'bids':[[99,5]],'spread_pct':1}
        p=plan({'low20':90,'high20':105,'atr14':2},b)
        self.assertIn('loss_limit',p['flags']); self.assertIn('reward_risk_below_2',p['flags'])
        self.assertIn('spread_too_wide',p['flags'])
    def test_stale(self):
        t=1797374700000
        self.assertTrue(fresh(c.iso(t),t+120000,MAX_QUOTE_AGE))
        self.assertFalse(fresh(c.iso(t),t+120001,MAX_QUOTE_AGE))
        self.assertFalse(fresh(c.iso(t+3000),t,MAX_QUOTE_AGE))
    def test_incomplete(self):
        r={'market_overview':[{'market':'X-EUR','last':1,'ticker_utc':c.iso(0),'change_24h_pct':0,'volume_24h_eur':1}],
           'detail':{'X-EUR':{'1h':{}}}}
        self.assertEqual(screen(r,0)[0]['flags'],['incomplete_indicators_or_book'])

if __name__=='__main__':
    import sys
    if '--test' in sys.argv:
        x=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        raise SystemExit(0 if x.wasSuccessful() else 1)
    execute()
