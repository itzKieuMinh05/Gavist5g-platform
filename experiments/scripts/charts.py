"""Shared typography and color scales for standalone research figures."""
from common import *
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
INK="#162D43"; MUTED="#4C6774"; TEAL="#047C79"; GOLD="#D67F28"; BLUE="#3968B1"; WINE="#964464"
PAL=[TEAL,BLUE,GOLD,WINE,"#75629B","#486E32","#B55442","#4D7185"]
SEA=LinearSegmentedColormap.from_list("ocean",["#F2F7F7","#ABDAD7","#3A9C9C","#125360"])
mpl.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"text.color":INK,"axes.labelcolor":INK,
    "xtick.color":MUTED,"ytick.color":MUTED,"axes.spines.top":False,"axes.spines.right":False,
    "axes.spines.left":False,"axes.spines.bottom":False,"axes.titleweight":"bold","axes.titlepad":12,
    "axes.axisbelow":True,"axes.grid":False,"grid.color":"#DDE6E8","grid.linewidth":.7,
    "legend.frameon":False,"savefig.dpi":180,"savefig.facecolor":"white"})
def finish_plot(fig,folder,name):
    folder=FIG/folder; folder.mkdir(exist_ok=True,parents=True)
    for ext in ["png","pdf"]:
        path=folder/(name+"."+ext)
        assert not path.exists()
        fig.savefig(path,bbox_inches="tight",pad_inches=.18)
    plt.close(fig)
def heat(ax,a,rows,cols,title,fmt=".2f",cmap=SEA,vmin=0,vmax=1,fs=9):
    arr=np.asarray(a,dtype=float)
    ax.imshow(arr,cmap=cmap,aspect="auto",vmin=vmin,vmax=vmax)
    ax.set_xticks(range(len(cols)),cols);ax.set_yticks(range(len(rows)),rows)
    ax.tick_params(length=0,pad=7)
    ax.set_title(title,loc="left")
    for (i,j),v in np.ndenumerate(arr):
        rel=(v-vmin)/(vmax-vmin)
        color="white" if rel>.66 or (vmin<0 and rel<.2) else INK
        ax.text(j,i,format(v,fmt) if np.isfinite(v) else "—",ha="center",va="center",color=color,fontsize=fs)
def short(v):
    return str(v).replace("PrimeVideo","Prime Video").replace("YouTube","YouTube").replace("VAL","Valorant")
