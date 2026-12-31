"""Lot 3B : validation historique uniquement, sans examen final ni prédiction publique."""
from collections import defaultdict, Counter
from dataclasses import dataclass
from datetime import date
from itertools import groupby
import base64
import hashlib
import json
import math
import random

from history3a import LEAGUES, PINNED_BLOBS, SOURCE, REV, audit_archive

FIT = tuple(f"{y}-{(y+1)%100:02d}" for y in range(2018, 2023))
VALID = ("2023-24", "2024-25")
ALLOWED = FIT + VALID
MODELS = ("frequences", "elo", "poisson", "dixon_coles")
COVID = ("2019-20", "2020-21")
# Exclusion proposée pour la validation, préenregistrée avant calcul.
# Nantes–Toulouse est documenté pour un lot futur ; jamais chargé ici.
EXCLUDE = {("FL1", "2024-25", "2025-03-16", "Montpellier HSC", "AS Saint-Étienne"):
           "Match définitivement interrompu, score entériné par LFP le 02/04/2025"}
CUTOFF = date(2025, 7, 1)
BOOTSTRAP = 1500


class ValidationError(Exception):
    pass


@dataclass(frozen=True)
class Match:
    season: str
    day: date
    home: str
    away: str
    hg: int
    ag: int

    @property
    def outcome(self):
        return 0 if self.hg > self.ag else 1 if self.hg == self.ag else 2


def archive_path(code, season):
    if code not in LEAGUES or season not in ALLOWED:
        raise ValidationError("Saison non autorisée : examen final interdit")
    return f"history/openfootball/{season}/{code}.json"


def source_names(registry, code):
    result = {}
    seen_ids = set()
    for row in registry:
        if row["league"] != code:
            continue
        ident, aliases = row["club_id"], row["source_names"]
        if ident in seen_ids or (len(aliases) > 1 and row["status"] != "approved"):
            raise ValidationError("Identité non approuvée ou dupliquée")
        seen_ids.add(ident)
        for name in aliases:
            if name in result:
                raise ValidationError("Nom de club dupliqué")
            result[name] = ident
    return result


def load_archive(read, code, season, registry):
    # La barrière précède la lecture du fichier, même avec une callback hostile.
    path = archive_path(code, season)
    envelope = read(path)
    info, _ = audit_archive(code, season, envelope, CUTOFF)
    if not info["complete"]:
        raise ValidationError("Archive source incomplète")
    blob = base64.b64decode(envelope["source_bytes_b64"], validate=True)
    rows = json.loads(blob)["matches"]
    names = source_names(registry, code)
    out, excluded, distinct = [], [], set()
    aliases_per_season = defaultdict(set)
    for m in rows:
        h, a = m["team1"], m["team2"]
        if h not in names or a not in names:
            raise ValidationError("Club sans identité")
        aliases_per_season[names[h]].add(h)
        aliases_per_season[names[a]].add(a)
        if names[h] == names[a] or (names[h], names[a]) in distinct:
            raise ValidationError("Match ou identité en double")
        distinct.add((names[h], names[a]))
        ft = m.get("score", {}).get("ft")
        if ft is None:
            continue  # seule saison incomplète légitime : matchs annulés COVID, audit déjà vérifié
        k = (code, season, m["date"], h, a)
        if k in EXCLUDE:
            excluded.append(EXCLUDE[k])
            continue
        d = date.fromisoformat(m["date"])
        if d >= CUTOFF:
            raise ValidationError("Date interdite")
        out.append(Match(season, d, names[h], names[a], *ft))
    if any(len(v)>1 for v in aliases_per_season.values()):
        raise ValidationError("Un club figure deux fois dans la saison")
    return out, excluded


def normalized(x):
    total = sum(x)
    if total <= 0 or any(v < 0 for v in x):
        raise ValidationError("Probabilités invalides")
    return tuple(v/total for v in x)


def score_probs(h, a, rho=0.0):
    # Sommes de Poisson tronquées à 30 buts ; masse résiduelle négligeable aux taux bornés.
    hp, ap = [math.exp(-h)], [math.exp(-a)]
    for i in range(1,31):
        hp.append(hp[-1]*h/i)
        ap.append(ap[-1]*a/i)
    probs = [0.,0.,0.]
    # Correction Dixon-Coles des seuls quatre petits scores, rho borné pour positivité.
    rho = max(-min(0.99/h,0.99/a), min(rho,0.99,0.99/(h*a)))
    for i,x in enumerate(hp):
        for j,y in enumerate(ap):
            t = tau(i,j,h,a,rho)
            probs[0 if i>j else 1 if i==j else 2] += x*y*t
    return normalized(probs)


def tau(i,j,h,a,r):
    if i==j==0: return 1-h*a*r
    if i==0 and j==1: return 1+h*r
    if i==1 and j==0: return 1+a*r
    if i==j==1: return 1-r
    return 1.


def fit_rho(samples):
    # Profil de vraisemblance conditionnel, grille fixée AVANT validation.
    def ll(r):
        val=0.
        for h,a,i,j in samples:
            t=tau(i,j,h,a,r)
            if min(tau(0,0,h,a,r),tau(0,1,h,a,r),tau(1,0,h,a,r),tau(1,1,h,a,r)) <= 0:
                return -math.inf
            val+=math.log(t)
        return val
    return max((i/100 for i in range(-20,21)), key=lambda r:(ll(r),-abs(r)))


class State:
    """Etat en ligne. Toutes les mises à jour se font APRES le lot du jour."""
    def __init__(self):
        self.counts=[1.,1.,1.]  # lissage de Dirichlet
        self.elo={}
        self.stats=defaultdict(lambda: [0.,0.,0.,0.,0.,0.])
        self.league=[8*1.4,8*1.1,8.]
        self.active=set()
        self.promoted=set()
        self.season=None
        self.last=None

    def prepare_day(self, season, day, clubs):
        if self.last is not None and day <= self.last:
            raise ValidationError("Fuite temporelle : date non strictement croissante")
        if self.season != season:
            preceding=self.active
            self.active=set()
            self.promoted=set()
            for k in list(self.elo):
                self.elo[k]=1500+0.75*(self.elo[k]-1500)
            self._preceding=preceding
            self.season=season
        for k in clubs:
            if k not in self.active:
                promoted=bool(self._preceding and k not in self._preceding)
                if promoted:
                    self.promoted.add(k)
                    self.elo[k]=1450.
                    self.stats.pop(k,None)
                else:
                    self.elo.setdefault(k,1500.)
                self.active.add(k)
        if self.last:
            w=2**(-(day-self.last).days/365)
            for k in self.stats:
                self.stats[k]=[x*w for x in self.stats[k]]
            self.league=[x*w for x in self.league]

    def baseline(self):
        return normalized(self.counts)

    def rates(self,m):
        lh,la,n=self.league
        bh,ba=lh/n,la/n
        hs, hc, hn, _, _, _ = self.stats[m.home]
        _, _, _, aw, ac, an = self.stats[m.away]
        ha=.90 if m.home in self.promoted else 1.
        hd=1.10 if m.home in self.promoted else 1.
        aa=.90 if m.away in self.promoted else 1.
        ad=1.10 if m.away in self.promoted else 1.
        # 8 pseudo-matchs au niveau ligue, atténuent l'incertitude et les petits effectifs.
        lh=(hs+8*bh*ha)/(hn+8)*(ac+8*bh*ad)/(an+8)/bh
        la=(aw+8*ba*aa)/(an+8)*(hc+8*ba*hd)/(hn+8)/ba
        return min(5.,max(.15,lh)),min(5.,max(.15,la))

    def elo_probs(self,m):
        r=10**((self.elo[m.home]-self.elo[m.away]+70)/400)
        q=self.baseline()[1]
        d=2*q/(1-q)
        return normalized((r,d*math.sqrt(r),1.))

    def predict(self,m,rho):
        h,a=self.rates(m)
        return {"frequences":self.baseline(),"elo":self.elo_probs(m),
                "poisson":score_probs(h,a),"dixon_coles":score_probs(h,a,rho)},(h,a)

    def update_day(self,matches,elo_predictions):
        # Tous les deltas sont calculés depuis l'état du matin.
        delta=defaultdict(float)
        for m,p in zip(matches,elo_predictions):
            delta[m.home]+=20*((1. if m.outcome==0 else .5 if m.outcome==1 else 0.)-(p[0]+.5*p[1]))
            delta[m.away]-=20*((1. if m.outcome==0 else .5 if m.outcome==1 else 0.)-(p[0]+.5*p[1]))
            self.counts[m.outcome]+=1
            h,a=self.stats[m.home],self.stats[m.away]
            h[0]+=m.hg;h[1]+=m.ag;h[2]+=1
            a[3]+=m.ag;a[4]+=m.hg;a[5]+=1
            self.league[0]+=m.hg;self.league[1]+=m.ag;self.league[2]+=1
        for k,v in delta.items():
            self.elo[k]+=v
        self.last=matches[0].day


def walk(rows, skip_covid=False):
    if any(m.season not in ALLOWED or m.day >= CUTOFF for m in rows):
        raise ValidationError("Examen final interdit")
    state=State()
    samples=[]
    result=[]
    rho=None
    items=sorted((m for m in rows if not(skip_covid and m.season in COVID)),key=lambda m:(m.day,m.home,m.away))
    for day, group in groupby(items,key=lambda m:m.day):
        ms=list(group)
        season=ms[0].season
        if any(m.season!=season for m in ms):
            raise ValidationError("Saisons concurrentes le même jour")
        state.prepare_day(season,day,{k for m in ms for k in (m.home,m.away)})
        if season in VALID and rho is None:
            rho=fit_rho(samples)
        elo=[]
        for m in ms:
            p,rates=state.predict(m,rho if rho is not None else 0.)
            elo.append(p["elo"])
            if season in FIT:
                samples.append((*rates,m.hg,m.ag))
            else:
                result.append((m,p))
        state.update_day(ms,elo)
    return result,rho


def losses(p,y):
    return sum((p[i]-(i==y))**2 for i in range(3)), -math.log(max(p[y],1e-15))


def metrics(rows,model):
    values=[(m,p[model],losses(p[model],m.outcome)) for m,p in rows]
    n=len(values)
    if not n: raise ValidationError("Validation vide")
    ece=[]
    calibration=[]
    for i in range(3):
        bins=[]
        e=0.
        for b in range(10):
            chunk=[(m,p) for m,p,_ in values if min(9,int(p[i]*10))==b]
            if chunk:
                pr=sum(p[i] for m,p in chunk)/len(chunk)
                obs=sum(m.outcome==i for m,p in chunk)/len(chunk)
                e+=len(chunk)/n*abs(pr-obs)
                bins.append({"n":len(chunk),"mean_probability":pr,"observed_frequency":obs})
        ece.append(e)
        calibration.append({"class":("home","draw","away")[i],"ece":e,
                            "mean_probability":sum(p[i] for _,p,_ in values)/n,
                            "observed_frequency":sum(m.outcome==i for m,_,_ in values)/n,
                            "bins":bins})
    b=sum(v[0] for _,_,v in values)/n
    l=sum(v[1] for _,_,v in values)/n
    # Bloc de semaine ISO, stratifié selon la saison ; CI de l'écart apparié et de la métrique.
    blocks=defaultdict(lambda:defaultdict(lambda:[0.,0.,0.,0.,0]))
    for m,p in rows:
        b1,l1=losses(p[model],m.outcome)
        b0,l0=losses(p["frequences"],m.outcome)
        x=blocks[m.season][m.day.isocalendar()[:2]]
        x[0]+=b1;x[1]+=l1;x[2]+=b1-b0;x[3]+=l1-l0;x[4]+=1
    rng=random.Random(731)
    draws=[[] for _ in range(4)]
    for _ in range(BOOTSTRAP):
        sums=[0.]*5
        for d in blocks.values():
            vs=list(d.values())
            for x in rng.choices(vs,k=len(vs)):
                for i in range(5): sums[i]+=x[i]
        for i in range(4): draws[i].append(sums[i]/sums[4])
    def interval(v):
        v.sort()
        return [v[int(.025*(len(v)-1))],v[int(.975*(len(v)-1))]]
    ci=list(map(interval,draws))
    return {"n":n,"brier":b,"log_loss":l,"ece":sum(ece)/3,"calibration":calibration,
            "brier_ci95":ci[0],"log_loss_ci95":ci[1],"delta_brier_ci95":ci[2],"delta_log_loss_ci95":ci[3],
            "delta_brier":b-sum(losses(p["frequences"],m.outcome)[0] for m,p in rows)/n,
            "delta_log_loss":l-sum(losses(p["frequences"],m.outcome)[1] for m,p in rows)/n}


def evaluate(read, registry):
    report={"lot":"3B","source":SOURCE,"revision":REV,"fit":FIT,"validation":VALID,
            "holdout_read":False,"model_published":False,"odds":"non disponible","leagues":{}}
    for c in LEAGUES:
        rows=[];exclusions=[]
        for season in ALLOWED:
            m,e=load_archive(read,c,season,registry)
            rows.extend(m);exclusions.extend(e)
        validation,rho=walk(rows)
        sensitivity,rho_no_covid=walk(rows,skip_covid=True)
        report["leagues"][c]={"fit_matches":sum(m.season in FIT for m in rows),"validation_matches":len(validation),
          "exclusions":exclusions,"rho":rho,"rho_without_covid":rho_no_covid,
          "metrics":{m:metrics(validation,m) for m in MODELS},
          "without_covid_fit":{m:metrics(sensitivity,m) for m in MODELS}}
    # Un seul candidat global, moyenne des log loss par ligue (pondération égale).
    eligible=MODELS[1:]
    selected=min(eligible,key=lambda m:sum(report["leagues"][c]["metrics"][m]["log_loss"] for c in LEAGUES))
    report["selected_candidate"]=selected
    report["validation_gate"]={c:all(report["leagues"][c]["metrics"][selected][k][1]<0 for k in
                                    ("delta_brier_ci95","delta_log_loss_ci95")) for c in LEAGUES}
    report["final_exam_authorized"]=False
    return report
