"""Protocole 3B préenregistré. Validation historique uniquement."""
from collections import defaultdict
from itertools import groupby
import random
from math import isfinite

import model3b as b

CONTENDERS=("P1","M25","M50","M75")
MODELS=("frequences","elo","P0")+CONTENDERS
WEIGHTS={"M25":.25,"M50":.50,"M75":.75}
PREREG="dcbf10594d19acec16b8475bdb8630ec935d3619"
DRAWS=10000
ALPHA=.05/16
EXPECTED={"PL":760,"FL1":611}


def strength(rating):
    return min(1.5,max(2/3,10**((rating-1500)/800)))


class OpponentState(b.State):
    """Même état que P0, buts historiques corrigés par Elo adverse du matin."""
    def update_day(self, matches, elo_predictions):
        factors=[(strength(self.elo[m.home]),strength(self.elo[m.away])) for m in matches]
        super().update_day(matches,elo_predictions)
        # Remplace uniquement les contributions des buts ajoutées par P0.
        # Les moyennes ligue et compteurs de matchs restent inchangés.
        for m,(fh,fa) in zip(matches,factors):
            home,away=self.stats[m.home],self.stats[m.away]
            home[0]+=m.hg*(fa-1)
            home[1]+=m.ag*(1/fa-1)
            away[3]+=m.ag*(fh-1)
            away[4]+=m.hg*(1/fh-1)


def mix(elo,poisson,weight):
    return b.normalized(tuple(weight*e+(1-weight)*p for e,p in zip(elo,poisson)))


def walk(rows):
    if any(m.season not in b.ALLOWED or m.day >= b.CUTOFF for m in rows):
        raise b.ValidationError("Examen final interdit")
    standard=b.State()
    adjusted=OpponentState()
    result=[]
    for day,group in groupby(sorted(rows,key=lambda m:(m.day,m.home,m.away)),key=lambda m:m.day):
        ms=list(group)
        season=ms[0].season
        if any(m.season!=season for m in ms):
            raise b.ValidationError("Saisons concurrentes le même jour")
        clubs={k for m in ms for k in (m.home,m.away)}
        standard.prepare_day(season,day,clubs)
        adjusted.prepare_day(season,day,clubs)
        elo=[]
        for m in ms:
            e=standard.elo_probs(m)
            elo.append(e)
            if season in b.VALID:
                p0=b.score_probs(*standard.rates(m))
                p1=b.score_probs(*adjusted.rates(m))
                p={"frequences":standard.baseline(),"elo":e,"P0":p0,"P1":p1}
                p.update({name:mix(e,p0,w) for name,w in WEIGHTS.items()})
                result.append((m,p))
        # Toute la journée a été prédite avant une seule mise à jour.
        standard.update_day(ms,elo)
        adjusted.update_day(ms,elo)
    return result


def quantile(v,q):
    v=sorted(v)
    return v[int(q*(len(v)-1))]


def interval(v):
    return [quantile(v,.025),quantile(v,.975)]


def summarize(rows):
    n=len(rows)
    if not n:
        raise b.ValidationError("Validation vide")
    blocks=defaultdict(lambda:defaultdict(lambda:[0.]*15))
    totals={m:[0.,0.] for m in MODELS}
    bins={m:[[[0,0.,0] for _ in range(10)] for _ in range(3)] for m in MODELS}
    for row,prob in rows:
        x=blocks[row.season][row.day.isocalendar()[:2]]
        x[-1]+=1
        for j,name in enumerate(MODELS):
            p=prob[name]
            if len(p)!=3 or any(not isfinite(z) or z<0 for z in p) or abs(sum(p)-1)>1e-10:
                raise b.ValidationError("Probabilités invalides")
            br,ll=b.losses(p,row.outcome)
            totals[name][0]+=br;totals[name][1]+=ll
            x[2*j]+=br;x[2*j+1]+=ll
            for i,pp in enumerate(p):
                bin=bins[name][i][min(9,int(10*pp))]
                bin[0]+=1;bin[1]+=pp;bin[2]+=row.outcome==i
    # Même jeu de semaines pour toutes les métriques et variantes.
    boot={m:[[],[],[],[]] for m in MODELS}
    rng=random.Random(731)
    for _ in range(DRAWS):
        agg=[0.]*15
        for per_season in blocks.values():
            vs=list(per_season.values())
            for v in rng.choices(vs,k=len(vs)):
                for j,z in enumerate(v):
                    agg[j]+=z
        count=agg[-1]
        p0b,p0l=agg[4]/count,agg[5]/count
        for j,name in enumerate(MODELS):
            br,ll=agg[2*j]/count,agg[2*j+1]/count
            for a,z in zip(boot[name],(br,ll,br-p0b,ll-p0l)):
                a.append(z)
    result={}
    for name in MODELS:
        cal=[]
        for i in range(3):
            obs=[];ece=0.
            for count,sp,sy in bins[name][i]:
                if count:
                    pr,ob=sp/count,sy/count
                    ece+=count/n*abs(pr-ob)
                    obs.append({"n":count,"mean_probability":pr,"observed_frequency":ob})
            cal.append({"class":("home","draw","away")[i],"ece":ece,"bins":obs})
        br,ll=[z/n for z in totals[name]]
        br0,ll0=[z/n for z in totals["P0"]]
        v=boot[name]
        result[name]={"n":n,"brier":br,"log_loss":ll,"ece":sum(c["ece"] for c in cal)/3,
            "calibration":cal,"brier_ci95":interval(v[0]),"log_loss_ci95":interval(v[1]),
            "delta_brier":br-br0,"delta_log_loss":ll-ll0,
            "delta_brier_ci95":interval(v[2]),"delta_log_loss_ci95":interval(v[3]),
            "adjusted_upper_brier":quantile(v[2],1-ALPHA),
            "adjusted_upper_log_loss":quantile(v[3],1-ALPHA)}
    return result


def select(leagues):
    gates={}
    for v in CONTENDERS:
        per={}
        for c,ms in leagues.items():
            g=ms[v]
            per[c]={"credible_brier":g["adjusted_upper_brier"]<0,
                    "credible_log_loss":g["adjusted_upper_log_loss"]<0,
                    "calibration_ok":g["ece"]<=ms["P0"]["ece"]+.01}
        gates[v]=per
    eligible=[v for v in CONTENDERS if all(all(g.values()) for g in gates[v].values())]
    chosen=min(eligible,key=lambda v:sum(ms[v]["log_loss"] for ms in leagues.values())) if eligible else "P0"
    return chosen,gates


def evaluate(read,registry):
    result={"lot":"3B_last_round","preregistered_commit":PREREG,"fit":b.FIT,"validation":b.VALID,
            "source":b.SOURCE,"revision":b.REV,"holdout_read":False,"final_exam_authorized":False,
            "bootstrap_draws":DRAWS,"one_sided_alpha":ALPHA,"leagues":{}}
    for c in b.LEAGUES:
        all_rows=[];exclusions=[]
        for season in b.ALLOWED:
            rows,exc=b.load_archive(read,c,season,registry)
            all_rows.extend(rows);exclusions.extend(exc)
        validation=walk(all_rows)
        if len(validation)!=EXPECTED[c]:
            raise b.ValidationError("Effectif différent du protocole")
        result["leagues"][c]={"fit_matches":sum(m.season in b.FIT for m in all_rows),
                              "validation_matches":len(validation),"exclusions":exclusions,
                              "metrics":summarize(validation)}
    result["selected_candidate"],result["gates"]=select({c:x["metrics"] for c,x in result["leagues"].items()})
    return result
