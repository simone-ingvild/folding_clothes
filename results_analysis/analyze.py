import sys, csv, random, math
def num(x):
    x=x.strip().replace(',','.')
    return None if not x else float(x.rstrip('+'))
T=[];skipped=[]
for r in list(csv.reader(open(sys.argv[1]),delimiter=';'))[1:]:
    if not r or not r[0]: continue
    if r[4].strip()=='': skipped.append((r[0],r[1],r[2])); continue
    T.append(dict(m=r[0],i=int(r[1]),f=int(r[2]),last=num(r[3]),stop=r[4]=='TRUE',stopt=num(r[5]),
      s=[int(r[6]),int(r[7]),int(r[8])],tot=int(r[9]),area=num(r[10]),moved=num(r[11]),c=r[12]))
    assert T[-1]['tot']==sum(T[-1]['s'])
print("skipped (not run yet):",skipped)
M=['hybrid_4000','fold_3000']; mean=lambda v:sum(v)/len(v)
def perm(a,b,n=50000):
    r=random.Random(1);o=mean(a)-mean(b);p=a+b;k=0
    for _ in range(n):
        r.shuffle(p);k+=abs(mean(p[:len(a)])-mean(p[len(a):]))>=abs(o)-1e-12
    return o,(k+1)/(n+1)
def fisher(a,b,c,d):
    n=a+b+c+d;r1=a+b;c1=a+c
    pr=lambda x:math.comb(r1,x)*math.comb(n-r1,c1-x)/math.comb(n,c1);p0=pr(a)
    return sum(pr(x) for x in range(max(0,c1-(n-r1)),min(r1,c1)+1) if pr(x)<=p0+1e-12)
def wil(k,n,z=1.96):
    p=k/n;d=1+z*z/n;c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return f"{k}/{n} ({100*(c-h):.0f}-{100*(c+h):.0f}%)"
print("\n== Cells ==")
for f in range(1,6):
    for m in M:
        t=[x for x in T if x['m']==m and x['f']==f]
        if t: print(f"F{f} {m:12s} n={len(t)} scores={[x['tot'] for x in t]} mean={mean([x['tot'] for x in t]):.2f} sleeve full={sum(x['s'][0]==2 for x in t)} rb full={sum(x['s'][1]==2 for x in t)} fold full={sum(x['s'][2]==2 for x in t)} stops={sum(x['stop'] for x in t)}")
old=[x for x in T if x['f']<=3]; new=[x for x in T if x['f']>=4]
print("\n== Old (F1-3) vs new (F4-5) formations ==")
for m in M+['ALL']:
    a=[x for x in old if m=='ALL' or x['m']==m]; b=[x for x in new if m=='ALL' or x['m']==m]
    if not b: continue
    o,p=perm([x['tot'] for x in a],[x['tot'] for x in b])
    print(f"{m}: F1-3 mean {mean([x['tot'] for x in a]):.2f} (n={len(a)}) vs F4-5 {mean([x['tot'] for x in b]):.2f} (n={len(b)}) diff {o:+.2f} p={p:.4f}")
    for j,nm in enumerate(['sleeve','right-bottom','fold-up']):
        A=sum(x['s'][j]==2 for x in a);B=sum(x['s'][j]==2 for x in b)
        print(f"   {nm:12s} full: {wil(A,len(a))} vs {wil(B,len(b))}  fisher p={fisher(A,len(a)-A,B,len(b)-B):.4f}")
print("\n== Model comparison ==")
for lab,sub in [('F1-3',old),('F4 only',[x for x in T if x['f']==4]),('All run',T)]:
    a=[x['tot'] for x in sub if x['m']==M[0]];b=[x['tot'] for x in sub if x['m']==M[1]]
    o,p=perm(a,b); print(f"{lab}: hybrid {mean(a):.2f} (n={len(a)}) vs fold {mean(b):.2f} (n={len(b)}) diff {o:+.2f} p={p:.3f}")
print("\n== Stop outcomes (rule: area<=0.65 & rect>=0.75 for 5 frames) ==")
def cls(x):
    done=x['s'][2]==2
    if x['stop']: return 'stop_correct' if done else 'stop_premature'
    if x['area'] is None: return 'nostop_unknown'
    if x['area']>1.0: return 'nostop_arm' + ('_done' if done else '')
    if x['area']<=0.65: return 'nostop_rect' + ('_done' if done else '')   # area ok -> rectangularity must have failed
    return 'nostop_area' + ('_done' if done else '')
from collections import Counter
for lab,sub in [('F1-3',old),('F4-5',new),('All',T)]:
    print(lab,dict(Counter(cls(x) for x in sub)))
for x in T:
    if not x['stop']: print(f"  {x['m']} #{x['i']} F{x['f']} area={x['area']} moved={x['moved']} score={x['tot']} fold={x['s'][2]} -> {cls(x)}  {x['c']}")
st=[x for x in T if x['stop']]; prem=sum(x['s'][2]!=2 for x in st)
print("premature among stops:",wil(prem,len(st)))
ok=[x['area'] for x in T if x['stop']]; print("stopped-run area range",min(ok),max(ok))
