import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
d=Path(__file__).resolve().parent
t=list(csv.DictReader((d/'timeline-relative.csv').open()))
r=list(csv.DictReader((d/'instances-public.csv').open()))
plt.rcParams.update({'font.size':9,'pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#8492a2','text.color':'#193047','axes.labelcolor':'#193047'})
fig,(a,b)=plt.subplots(1,2,figsize=(10,3.65),gridspec_kw={'width_ratios':[1.55,1]},layout='constrained')
x=[float(i['seconds']) for i in t]
navy='#17466b';red='#bd501f'
a.step(x,[int(i['states']) for i in t],where='post',color=red,lw=2.7,label='Controller states')
a.step(x,[int(i['ready']) for i in t],where='post',color=navy,lw=1.6,ls='--',label='Ready sources')
a.set(xlim=(0,280),ylim=(-.3,9),yticks=range(0,9,2),xlabel='Elapsed time (s)',ylabel='Count')
a.set_title('(a)  Discovery and state retirement',loc='left',weight='bold',pad=10)
a.legend(loc='upper right',frameon=False,fontsize=8)
a.annotate('p1 recreated',xy=(x[233],2),xytext=(205,4.5),arrowprops={'arrowstyle':'->','color':navy})
r.sort(key=lambda i:int(i['points']),reverse=True)
y=np.arange(len(r))
w=np.array([int(i['startup_body_B']) for i in r])/1000
b.barh(y,w,color=red,label='First 100 samples')
b.barh(y,[int(i['later_body_B'])/1000 for i in r],left=w,color=navy,label='Later samples')
b.set(yticks=y,yticklabels=[i['name'] for i in r],xlabel='HTTP body per instance (kB)',xlim=(0,36))
b.invert_yaxis()
b.set_title('(b)  Startup contribution',loc='left',weight='bold',pad=10)
b.legend(loc='lower right',frameon=False,fontsize=8)
for ax in (a,b):
    ax.set_axisbelow(True)
    ax.grid(axis='y' if ax==a else 'x',color='#dde4e9',lw=.6)
for ext in ['pdf','png']:fig.savefig(d/('lifecycle.'+ext),dpi=240)
