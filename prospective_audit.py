"""Prospective audit of the frozen V3 paper experiment. Never trades.
Fixed review horizon and eligibility gates; no sequential significance testing.
The sole purpose of a passing gate is eligibility for human review, not purchase.
"""
import argparse
import json
import math
import random
import statistics
import subprocess
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

UTC=timezone.utc
START=datetime.fromisoformat('2026-12-15T22:45:01.031000+00:00')
END=START+timedelta(days=182)
FINGERPRINT='f50cbd6597ce94a8ab1da2347982d8781d71d1b9d7c0be397b4e1f3d24b12158'
VERSION='v3.0-frozen'
RULE='momentum_hourly'
MIN_TRADES=50
MIN_COVERAGE=.95
MAX_DD=10.
H=3600
WEEK=7*24*H
STATE='paper_v3_state.json'

def parse(s):
    t=datetime.fromisoformat(s)
    if t.tzinfo is None: raise ValueError('naive timestamp')
    return t.astimezone(UTC)
def dt(ms):
    return datetime.fromtimestamp(ms/1000,UTC)
def num(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x): raise ValueError('invalid numeric field')
    return float(x)
def git(*args):
    return subprocess.check_output(['git',*args],text=True,encoding='utf-8')
def snapshots():
    commits=git('log','--first-parent','--format=%H','--reverse','--',STATE).splitlines()
    result=[]
    for sha in commits:
        s=json.loads(git('show',sha+':'+STATE))
        if s.get('started_utc') is not None: result.append((sha,s))
    return result

def block_lower(weekly,block,draws=10000):
    """Circular moving-block percentile lower bound, exploratory and conditional
    on a reasonably stable process. Does not handle structural breaks."""
    n=len(weekly)
    if n<block*4: return None
    rng=random.Random(27451+block)
    samples=[]
    for _ in range(draws):
        v=[]
        while len(v)<n:
            i=rng.randrange(n)
            v.extend(weekly[(i+j)%n] for j in range(block))
        samples.append(sum(v[:n]))
    samples.sort()
    return samples[int(.05*draws)]

def audit(history,now):
    if now.tzinfo is None: raise ValueError('naive evaluation timestamp')
    errors=[]; slots=set(); usable=set(); prev=None; latest=None; final=None
    last_t=None; checked=0; losses_over_1=0
    end=min(now,END)
    for sha,s in history:
        try:
            t=dt(s['last_check_ms'])
            if t>end: continue
            r=s['last_report']
            observed= max(t,parse(r['quote_utc'])) if r.get('quote_utc') else t
            if observed>end: continue
            if observed-t>timedelta(minutes=30): raise ValueError('check exceeded observation window')
            if t<START or parse(s['started_utc'])!=START: raise ValueError('start mismatch')
            if s['fingerprint']!=FINGERPRINT or s['version']!=VERSION or s['rule']!=RULE: raise ValueError('model changed')
            if last_t is not None and t<=last_t: raise ValueError('nonincreasing check timestamp')
            l=s['ledger']
            if prev is not None:
                if l[:len(prev['ledger'])]!=prev['ledger']: raise ValueError('ledger rewrite')
                if prev['halted'] and not s['halted']: raise ValueError('halt reset')
                if prev['invalid'] and not s['invalid']: raise ValueError('invalid reset')
            if abs(num(s['balance'])-(100+sum(num(x['pnl']) for x in l)))>max(.0001,len(l)*1e-8): raise ValueError('balance does not reconcile')
            if num(s['dd'])<0 or num(s['peak'])<100: raise ValueError('invalid drawdown or peak')
            if prev is not None and (s['dd']<prev['dd'] or s['peak']<prev['peak']): raise ValueError('drawdown or peak reset')
            for x in l:
                entry=dt(x['entry_ms']); exit=dt(x['exit_ms'])
                if not START<=entry<=exit<=observed: raise ValueError('invalid trade timestamp')
                if num(x['risk_eur'])>1.000001: raise ValueError('planned loss exceeds limit')
            r=s['last_report']
            if abs((parse(r['checked_utc'])-t).total_seconds())>.001: raise ValueError('report time mismatch')
            slot=int(t.timestamp())//H
            slots.add(slot)
            action=r['action']
            # Eligible check: either a fresh scan of >=8 markets or a priced position.
            # A halted/invalid portfolio is never eligible for promotion anyway.
            timely=t.minute<30
            scan=r.get('markets_ready',0)>=8 and action in ('cash','paper_entry')
            priced=action in ('hold','sampled_stop','sampled_target','sampled_risk_halt','sampled_time_exit') and r.get('bid_vwap') is not None
            if timely and (scan or priced): usable.add(slot)
            prev=s; latest=s; last_t=t; checked+=1
        except Exception as e:
            errors.append({'commit':sha,'error':str(e)})
    first_slot=math.ceil(START.timestamp()/H)
    last_slot=int(end.timestamp())//H
    expected=set(range(first_slot,last_slot))
    n=len(expected)
    observed=len(expected&slots); good=len(expected&usable)
    coverage=good/n if n else None
    ledger=latest['ledger'] if latest else []
    net=sum(num(x['pnl']) for x in ledger)
    wins=[num(x['pnl']) for x in ledger if x['pnl']>0]
    losses=[num(x['pnl']) for x in ledger if x['pnl']<0]
    losses_over_1=sum(x< -1.000001 for x in losses)
    weekly=[0.]*26
    for x in ledger:
        idx=int((dt(x['exit_ms'])-START).total_seconds()//WEEK)
        if 0<=idx<26: weekly[idx]+=x['pnl']
    # Pre-registered final review only; no repeated testing or early promotion.
    finished=now>=END
    bounds={}
    if finished and len(ledger)>=MIN_TRADES and not errors and latest and latest['position'] is None:
        bounds={str(b):block_lower(weekly,b) for b in (2,4)}
    gates={
        'fixed_horizon_completed':finished,
        'at_least_50_closed_trades':len(ledger)>=MIN_TRADES,
        'usable_hourly_coverage_at_least_95pct':coverage is not None and coverage>=MIN_COVERAGE,
        'integrity_ok':not errors and latest is not None,
        'final_observation_within_two_hours':finished and last_t is not None and END-last_t<=timedelta(hours=2),
        'no_open_position_at_review':latest is not None and latest['position'] is None,
        'not_halted_or_invalid':latest is not None and not latest['halted'] and not latest['invalid'],
        'drawdown_below_10_eur':latest is not None and latest['dd']<MAX_DD,
        'no_realized_loss_above_1_eur':losses_over_1==0,
        'positive_net_after_simulated_costs':net>0,
        'positive_lower_bounds_both_block_lengths':len(bounds)==2 and all(v is not None and v>0 for v in bounds.values())
    }
    # Even passing does not authorize real funds.
    decision='collecting_prospective_evidence' if not finished else ('eligible_for_independent_review_only' if all(gates.values()) else 'not_eligible_for_real_money_review')
    if errors or (latest and (latest['halted'] or latest['invalid'] or losses_over_1)):
        decision='risk_or_integrity_review_required'
    return {'protocol':'prospective-audit-v1','evaluated_utc':now.isoformat(),'start_utc':START.isoformat(),'fixed_review_utc':END.isoformat(),
            'decision':decision,'model_fingerprint':FINGERPRINT,'gates':gates,'checks':{'records':checked,'expected_completed_hour_slots':n,
            'observed_slots':observed,'usable_slots':good,'usable_coverage':coverage,'last_check_utc':last_t.isoformat() if last_t else None},
            'metrics':{'closed_trades':len(ledger),'wins':len(wins),'losses':len(losses),'realized_net_eur':round(net,6),
            'profit_factor':sum(wins)/-sum(losses) if losses else None,'drawdown_eur':latest['dd'] if latest else None,
            'losses_over_1_eur':losses_over_1,'position_open':bool(latest and latest['position'])},
            'weekly_realized_pnl_eur':[round(x,6) for x in weekly] if finished else None,
            'one_sided_95pct_block_bootstrap_lower_eur':bounds,'integrity_errors':errors,
            'limitations':['Thresholds are conservative project rules, not a statistically justified sample size or guarantee.',
            'Block bootstrap is conditional on approximate stationarity and is not proof of persistent alpha; 26 weekly blocks is a small sample.',
            'Hourly GitHub checks are not continuous, and observed quote simulations are not guaranteed real fills.',
            'Weekly realized PnL ignores unrealized PnL; the final review requires no open position. No tax calculation or cash interest benchmark.',
            'The fixed model lost money in exploratory historical tests. An inconclusive or failing review is not an invitation to tune this experiment.',
            'Eligibility only permits independent review; actual order protection, fees, current liquidity, user confirmation and tax records still need verification.']}

def main():
    p=argparse.ArgumentParser(); p.add_argument('--test',action='store_true'); a=p.parse_args()
    if a.test:
        r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        raise SystemExit(0 if r.wasSuccessful() else 1)
    report=audit(snapshots(),datetime.now(UTC))
    Path('prospective_audit.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    lines=['# Prospective V3 validation audit','',f"Generated: {report['evaluated_utc']}",f"Fixed review: {report['fixed_review_utc']}",
           f"Decision: {report['decision']}",'','| Gate | Satisfied |','|---|---|']
    lines.extend(f"| {k} | {'yes' if v else 'no'} |" for k,v in report['gates'].items())
    lines+=['','Checks: '+str(report['checks']),'','Metrics: '+str(report['metrics']),'','Limitations:']+['- '+v for v in report['limitations']]
    Path('prospective_audit.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(report['decision'],report['metrics'])

class Tests(unittest.TestCase):
    def initial(self):
        return {'started_utc':START.isoformat(),'last_check_ms':int(START.timestamp()*1000),'version':VERSION,
                'rule':RULE,'fingerprint':FINGERPRINT,'ledger':[],'balance':100,'dd':0,'peak':100,'halted':False,'invalid':False,
                'position':None,'last_report':{'checked_utc':START.isoformat(),'action':'no_new_fresh_signal'}}
    def test_initial(self):
        r=audit([('a',self.initial())],START+timedelta(minutes=1))
        self.assertEqual(r['decision'],'collecting_prospective_evidence'); self.assertEqual(r['metrics']['closed_trades'],0)
        self.assertFalse(r['gates']['fixed_horizon_completed'])
    def test_wrong_hash(self):
        s=self.initial(); s['fingerprint']='changed'
        self.assertEqual(audit([('a',s)],START+timedelta(hours=1))['decision'],'risk_or_integrity_review_required')
    def test_no_trades_final(self):
        r=audit([('a',self.initial())],END)
        self.assertEqual(r['decision'],'not_eligible_for_real_money_review')
    def test_bootstrap(self):
        self.assertEqual(block_lower([1.]*26,2,100),26.)
        self.assertEqual(block_lower([-1.]*26,4,100),-26.)
    def test_bad_balance(self):
        s=self.initial(); s['balance']=101
        self.assertFalse(audit([('a',s)],START)['gates']['integrity_ok'])
    def test_coverage(self):
        a=self.initial(); t=START.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1,minutes=12)
        b={**a,'last_check_ms':int(t.timestamp()*1000),'last_report':{'checked_utc':t.isoformat(),'action':'cash','markets_ready':13}}
        r=audit([('a',a),('b',b)],t+timedelta(hours=1))
        self.assertEqual(r['checks']['expected_completed_hour_slots'],1)
        self.assertEqual(r['checks']['usable_coverage'],1)
    def test_exit_after_check_start(self):
        a=self.initial(); t=START.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1,minutes=12)
        q=t+timedelta(seconds=30)
        b={**a,'last_check_ms':int(t.timestamp()*1000),'balance':99.5,'dd':.5,
           'ledger':[{'entry_ms':int(START.timestamp()*1000),'exit_ms':int(q.timestamp()*1000),'risk_eur':.5,'pnl':-.5}],
           'last_report':{'checked_utc':t.isoformat(),'quote_utc':q.isoformat(),'action':'sampled_stop','bid_vwap':100}}
        r=audit([('a',a),('b',b)],q+timedelta(minutes=1))
        self.assertTrue(r['gates']['integrity_ok']); self.assertEqual(r['metrics']['closed_trades'],1)
    def test_no_early_approval(self):
        r=audit([('a',self.initial())],START+timedelta(days=180))
        self.assertEqual(r['one_sided_95pct_block_bootstrap_lower_eur'],{})
if __name__=='__main__': main()
