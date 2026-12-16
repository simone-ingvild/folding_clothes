import sys, csv, random
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
src,out=sys.argv[1],sys.argv[2]
def num(x):
    x=x.strip().replace(',','.'); return None if not x else float(x.rstrip('+'))
T=[]
for r in list(csv.reader(open(src),delimiter=';'))[1:]:
    if not r or not r[0] or not r[4].strip(): continue
    T.append(dict(m=r[0],i=int(r[1]),f=int(r[2]),stop=r[4]=='TRUE',s=[int(r[6]),int(r[7]),int(r[8])],tot=int(r[9]),area=num(r[10]),moved=num(r[11])))
M=['hybrid_4000','fold_3000']; C={'hybrid_4000':'#257de0','fold_3000':'#f47230'}
TXT='#191919'; SUB='#666666'
plt.rcParams.update({'font.size':10,'axes.edgecolor':'#bbbbbb','axes.labelcolor':TXT,'xtick.color':SUB,'ytick.color':SUB,
  'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':'#e6e6e6','grid.linewidth':.8,'axes.axisbelow':True,
  'axes.titleweight':'bold','axes.titlesize':11,'axes.titlelocation':'left'})
mean=lambda v:sum(v)/len(v)
def boot(v,n=10000):
    r=random.Random(0); s=sorted(mean([r.choice(v) for _ in v]) for _ in range(n)); return s[int(.025*n)],s[int(.975*n)]
def occluded(x): return x['area'] is not None and (x['area']>1 or (x['moved'] is not None and x['moved']<x['area']-0.1))
fig,ax=plt.subplots(2,3,figsize=(17,10)); ax=ax.ravel(); W=.36
old=[x for x in T if x['f']<=3]
# A
a=ax[0]
for k,m in enumerate(M):
    v=[x['tot'] for x in old if x['m']==m]; r=random.Random(k)
    a.scatter([k+r.uniform(-.13,.13) for _ in v],[y+r.uniform(-.12,.12) for y in v],s=55,color=C[m],alpha=.75,edgecolor='white',linewidth=1.5,zorder=3)
    lo,hi=boot(v); mu=mean(v)
    a.errorbar(k+.32,mu,yerr=[[mu-lo],[hi-mu]],fmt='D',color=TXT,ms=7,capsize=5,lw=2,zorder=4)
    a.text(k+.42,mu,f'{mu:.2f}',va='center',color=TXT)
a.set_xticks([0,1],M); a.set_xlim(-.5,1.8); a.set_ylim(-.5,6.5); a.set_ylabel('Fold score (0–6)')
a.set_title('A  Model comparison, formations 1–3 (n = 15 each)\n    mean ± 95% CI; difference +0.40, p = 0.53')
# B
a=ax[1]
for k,m in enumerate(M):
    for f in range(1,6):
        t=[x['tot'] for x in T if x['m']==m and x['f']==f]
        xx=f-1+(k-.5)*W
        if not t:
            a.text(xx,.2,'pending',ha='center',va='bottom',rotation=90,fontsize=8,color=SUB); continue
        a.bar(xx,mean(t),W-.03,color=C[m],label=m if f==1 else None,zorder=3)
        a.text(xx,mean(t)+.1,f'{mean(t):.1f}',ha='center',fontsize=9,color=TXT)
        a.text(xx,-.45,f'n={len(t)}',ha='center',fontsize=7.5,color=SUB)
        r=random.Random(f*7+k); a.scatter([xx+r.uniform(-.08,.08) for _ in t],t,s=13,color=TXT,alpha=.45,zorder=4)
a.axvline(2.5,color=SUB,ls='--',lw=1); a.text(2.55,6.25,'new formations →',fontsize=8.5,color=SUB)
a.set_xticks(range(5),[f'F{f}' for f in range(1,6)]); a.set_ylim(-.7,6.6); a.set_ylabel('Mean fold score (dots = trials)')
a.legend(frameon=False,loc='upper right',bbox_to_anchor=(1,.93)); a.set_title('B  Score by shirt formation\n    F1–3 vs F4–5: 3.67 vs 2.31, p = 0.007')
# C step success by model, F1-3
a=ax[2]; steps=['Grab right\nsleeve','Grab right\nbottom','Grab bottom\n& fold up']
for k,m in enumerate(M):
    t=[x for x in old if x['m']==m]
    full=[sum(x['s'][j]==2 for x in t)/len(t)*100 for j in range(3)]
    part=[sum(x['s'][j]==1 for x in t)/len(t)*100 for j in range(3)]
    xs=[j+(k-.5)*W for j in range(3)]
    a.bar(xs,full,W-.03,color=C[m],label=f'{m} full',zorder=3)
    a.bar(xs,part,W-.03,bottom=[f+.8 for f in full],color=C[m],alpha=.35,hatch='///',edgecolor='white',label=f'{m} partial',zorder=3)
    for xx,ff in zip(xs,full): a.text(xx,ff/2,f'{ff:.0f}%',ha='center',va='center',color='white',fontsize=9,fontweight='bold')
a.set_xticks(range(3),steps); a.set_ylim(0,112); a.set_ylabel('% of trials')
a.legend(frameon=False,fontsize=8,loc='upper right',ncol=2); a.set_title('C  Step success by model, formations 1–3\n    no step differs significantly (all p ≥ 0.43)')
# D step success old vs new formations (pooled)
a=ax[3]; G=[('Formations 1–3',[x for x in T if x['f']<=3],'#6a4ce2'),('Formations 4–5',[x for x in T if x['f']>=4],'#00b894')]
pv=['p < 0.0001','p = 0.03','p = 0.70']
for k,(lab,t,col) in enumerate(G):
    full=[sum(x['s'][j]==2 for x in t)/len(t)*100 for j in range(3)]
    xs=[j+(k-.5)*W for j in range(3)]
    a.bar(xs,full,W-.03,color=col,label=f'{lab} (n={len(t)})',zorder=3)
    for xx,ff in zip(xs,full): a.text(xx,ff+2,f'{ff:.0f}%',ha='center',fontsize=9,color=TXT)
for j in range(3): a.text(j,103,pv[j],ha='center',fontsize=8.5,color=SUB)
a.set_xticks(range(3),steps); a.set_ylim(0,112); a.set_ylabel('% trials with full success (both models)')
a.legend(frameon=False,fontsize=8.5,loc='upper right',bbox_to_anchor=(1,.86)); a.set_title('D  New formations break the first grasp\n    sleeve grasp 87% → 8%')
# E stop outcomes
a=ax[4]
def cls(x):
    done=x['s'][2]==2
    if x['stop']: return 0 if done else 1
    if occluded(x): return 2
    if x['area']<=0.65: return 3
    return 4
cats=[('Stopped, fold done','#00b894',TXT),('Stopped too early','#ec4647','white'),('No stop: arm over shirt','#f2a600',TXT),
      ('No stop: area OK, shape check failed','#6a4ce2','white'),('No stop: area > 0.65 (fold not done)','#b5b5b5',TXT)]
rows=[('F1–3',[x for x in T if x['f']<=3]),('F4–5',[x for x in T if x['f']>=4]),('All',T)]
for gi,(g,t) in enumerate(rows):
    left=0
    for ci,(name,col,tc) in enumerate(cats):
        n=sum(cls(x)==ci for x in t); w=n/len(t)*100
        a.barh(gi,max(w-.6,0),left=left,color=col,height=.6,label=name if gi==0 else None,zorder=3)
        if n: a.text(left+w/2,gi,str(n),ha='center',va='center',color=tc,fontsize=9,fontweight='bold')
        left+=w
a.set_yticks(range(3),[f'{g} (n={len(t)})' for g,t in rows]); a.invert_yaxis(); a.set_xlim(0,100); a.set_xlabel('% of trials ("fold done" = fold-up step fully completed)')
a.grid(axis='y',visible=False); a.legend(frameon=False,fontsize=8,loc='upper center',bbox_to_anchor=(.5,-.15),ncol=2)
a.set_title('E  Stopping condition outcome\n    16/21 stops premature; 17 runs blocked by the arm')
# F area vs score, unoccluded
a=ax[5]
for m in M:
    for stp in (True,False):
        t=[x for x in T if x['m']==m and x['stop']==stp and x['area'] is not None and not occluded(x)]
        r=random.Random(len(t)+stp)
        a.scatter([x['area'] for x in t],[x['tot']+r.uniform(-.1,.1) for x in t],s=70,marker='o' if stp else 's',
                  facecolor=C[m] if stp else 'white',edgecolor=C[m],linewidth=2,zorder=3)
a.axvline(.65,color=TXT,ls='--',lw=1); a.text(.645,.25,'stop threshold 0.65',fontsize=8.5,color=TXT,ha='right')
h=[Line2D([],[],marker='o',ls='',color=C[M[0]],ms=8,label=M[0]),Line2D([],[],marker='o',ls='',color=C[M[1]],ms=8,label=M[1]),
   Line2D([],[],marker='o',ls='',color=SUB,ms=8,label='stopped'),Line2D([],[],marker='s',ls='',mfc='white',mec=SUB,mew=2,ms=8,label='not stopped')]
a.legend(handles=h,frameon=False,fontsize=8,loc='upper center',bbox_to_anchor=(.6,1),ncol=2)
a.set_xlabel('Finished area ratio (runs without arm in view)'); a.set_ylabel('Fold score (0–6)'); a.set_ylim(0,6.6)
a.set_title('F  Area ratio vs fold quality\n    low area does not mean a good fold')
fig.suptitle('Folding evaluation: hybrid_4000 vs fold_3000 (formations 4–5 for hybrid in progress: 7 trials pending)',fontsize=14,fontweight='bold',x=.01,ha='left',color=TXT)
fig.tight_layout(rect=(0,0,1,.96)); fig.savefig(out,dpi=150)
