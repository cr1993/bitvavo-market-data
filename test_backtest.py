import unittest
import backtest as b

class ResearchTests(unittest.TestCase):
    def test_duplicates(self):
        r=[0,100,101,99,100,10000]
        self.assertEqual(len(b.clean([r,r],0,b.STEP)),1)
        with self.assertRaises(ValueError):
            b.clean([r,[0,100,102,99,100,10000]],0,b.STEP)
    def test_pagination_boundaries(self):
        def fake(path,**kw):
            return [[t,100,101,99,100,1] for t in range(kw['start'],kw['end']+1,b.STEP)]
        self.assertEqual(len(b.download('BTC-EUR',0,2001*b.STEP,fake)),2001)
    def test_stop_first_and_costs(self):
        t=b.STEP
        f={'c':100,'ema20':99,'ema50':98,'atr':2,'rsi':60,'ret':.1,'vol':2,'turnover':1e6,'prev':99,'high':99}
        d={'X-EUR':{t:(t,100,120,95,100,10000)}}
        out=b.simulate(d,{'X-EUR':{0:f}},t,t+2*b.STEP,'momentum',.001)
        self.assertEqual(out['ledger'][0]['reason'],'stop')
        self.assertTrue(-1<=out['net_eur']<0)
    def test_missing_open_position(self):
        t=b.STEP
        f={'c':100,'ema20':99,'ema50':98,'atr':2,'rsi':60,'ret':.1,'vol':2,'turnover':1e6,'prev':99,'high':99}
        d={'X-EUR':{t:(t,100,101,99,100,10000)}}
        out=b.simulate(d,{'X-EUR':{0:f}},t,t+3*b.STEP,'momentum',.001)
        self.assertEqual(out['status'],'invalid_gap')
        self.assertIsNone(out['net_eur'])
    def test_no_future_features(self):
        rows=[(i*b.STEP,100+i*.01,101+i*.01,99+i*.01,100+i*.01,10000) for i in range(200)]
        a=b.features(rows[:150]); z=b.features(rows)
        self.assertEqual(a[149*b.STEP],z[149*b.STEP])

if __name__=='__main__': unittest.main()
