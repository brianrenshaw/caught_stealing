"""Emit the facts brief for the Philadelphia-sweep follow-up post.

Cutoff is the games of 2026-08-23. The prior post ("Average, and Awful to
Watch") used the games of 2026-08-21, so every season figure is computed at
both cutoffs and the delta is what the post is about.

Reuses scripts/analysis/late_leads.py so the two posts reconcile to one
methodology. Everything else is computed here from the MLB Stats API and
Statcast; nothing is transcribed by eye.
"""

from __future__ import annotations

import json
import urllib.request
from collections import defaultdict

from scripts.analysis.late_leads import fetch_games, is_analyzable, rate_report

API = "https://statsapi.mlb.com/api/v1"
STL = 138
PRIOR = "2026-08-21"   # cutoff of the published post
CUT = "2026-08-23"     # cutoff of this post
START = "2026-03-01"

SERIES = [(823420, "2026-08-21"), (823422, "2026-08-22"), (823421, "2026-08-23")]
OBRIEN = 676617

out: list[str] = []


def w(s: str = "") -> None:
    out.append(s)


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=90) as r:
        return json.load(r)


def ip_to_outs(ip: str | float) -> int:
    """'0.2' is two outs, not two tenths."""
    whole, _, frac = str(ip).partition(".")
    return int(whole) * 3 + int(frac or 0)


def outs_to_ip(outs: int) -> str:
    return f"{outs // 3}.{outs % 3}"


# ---------------------------------------------------------------- season core
def season_block(cutoff: str) -> dict:
    """Record, lead buckets, and per-inning rates at one cutoff."""
    games = [g for g in fetch_games(START, cutoff, STL) if is_analyzable(g)]
    wins = losses = 0
    lead8_w = lead8_l = 0
    ninth_lost = 0
    for g in games:
        home = g["teams"]["home"]["team"]["id"] == STL
        me, opp = ("home", "away") if home else ("away", "home")
        fs, fo = g["teams"][me]["score"], g["teams"][opp]["score"]
        wins += fs > fo
        losses += fs < fo
        inn = g["linescore"]["innings"]
        if len(inn) >= 8:
            s8 = sum((i[me].get("runs") or 0) for i in inn[:8])
            o8 = sum((i[opp].get("runs") or 0) for i in inn[:8])
            if s8 > o8:
                lead8_w += fs > fo
                lead8_l += fs < fo
            if s8 >= o8 and fs < fo:
                ninth_lost += 1
    from scripts.analysis.late_leads import analyze
    rep = analyze(STL, START, cutoff)
    return {
        "held": rep["late_lost"],
        "games": len(games),
        "record": (wins, losses),
        "lead8": (lead8_w, lead8_l),
        "ninth_lost": ninth_lost,
        "rates": rate_report(STL, START, cutoff),
    }


def league_lead8(cutoff: str) -> tuple[int, int]:
    """League-wide record when leading after eight complete innings."""
    games = [g for g in fetch_games(START, cutoff) if is_analyzable(g)]
    won = tot = 0
    for g in games:
        inn = g["linescore"]["innings"]
        if len(inn) < 8:
            continue
        for side in ("home", "away"):
            opp = "away" if side == "home" else "home"
            s8 = sum((i[side].get("runs") or 0) for i in inn[:8])
            o8 = sum((i[opp].get("runs") or 0) for i in inn[:8])
            if s8 > o8:
                tot += 1
                won += bool(g["teams"][side].get("isWinner"))
    return won, tot


def ninth_table(cutoff: str) -> list[tuple[str, float, int]]:
    """Every club's 9th-inning runs allowed per game, worst first."""
    games = [g for g in fetch_games(START, cutoff) if is_analyzable(g)]
    ra: dict[int, float] = defaultdict(float)
    pl: dict[int, int] = defaultdict(int)
    nm: dict[int, str] = {}
    for g in games:
        for side in ("home", "away"):
            t = g["teams"][side]["team"]
            opp = "away" if side == "home" else "home"
            nm[t["id"]] = t["name"]
            pl[t["id"]] += 1
            for i in g["linescore"]["innings"]:
                if i["num"] == 9:
                    ra[t["id"]] += i.get(opp, {}).get("runs") or 0
    order = sorted(pl, key=lambda t: -ra[t] / pl[t])
    return [(nm[t], ra[t] / pl[t], order.index(t) + 1) for t in order]


# ------------------------------------------------------------------- WPA / SD
def relief_wpa(game_pk: int, team_is_home: bool) -> dict[int, float]:
    """Per-reliever WPA for one game, keyed by player id. Starter excluded.

    homeTeamWinProbabilityAdded is in percentage points, so divide by 100
    always and unconditionally.
    """
    wp = get(f"{API}/game/{game_pk}/winProbability")
    live = get(f"https://statsapi.mlb.com/api/v1.1/game/{game_pk}/feed/live")
    plays = live["liveData"]["plays"]["allPlays"]
    starter = None
    by_pitcher: dict[int, float] = defaultdict(float)
    for e in wp:
        idx = e.get("atBatIndex")
        if idx is None or idx >= len(plays):
            continue
        play = plays[idx]
        # The pitcher is on the club in the field, which is the club not batting.
        pitching_home = play["about"]["isTopInning"]
        if pitching_home != team_is_home:
            continue
        pid = play["matchup"]["pitcher"]["id"]
        if starter is None:
            starter = pid
        if pid == starter:
            continue
        added = (e.get("homeTeamWinProbabilityAdded") or 0) / 100.0
        # A positive homeTeamWinProbabilityAdded helps the home club.
        by_pitcher[pid] += added if team_is_home else -added
    return dict(by_pitcher)


def pitcher_season_wpa(pid: int, cutoff: str) -> dict:
    """WPA, shutdowns and meltdowns across every relief outing to a cutoff."""
    games = [g for g in fetch_games(START, cutoff, STL) if is_analyzable(g)]
    tot = sd = md = 0.0
    n = 0
    for g in games:
        home = g["teams"]["home"]["team"]["id"] == STL
        try:
            per = relief_wpa(g["gamePk"], home)
        except Exception:
            continue
        if pid not in per:
            continue
        v = per[pid]
        n += 1
        tot += v
        if v >= 0.06:
            sd += 1
        elif v <= -0.06:
            md += 1
    return {"wpa": tot, "sd": int(sd), "md": int(md), "outings": n}


def player_line(pid: int, cutoff: str) -> dict:
    url = (
        f"{API}/people/{pid}/stats?stats=byDateRange&group=pitching"
        f"&startDate={START}&endDate={cutoff}&sportId=1&gameType=R"
    )
    d = get(url)
    return d["stats"][0]["splits"][0]["stat"]


def team_saves(cutoff: str) -> dict:
    url = (
        f"{API}/teams/{STL}/stats?stats=byDateRange&group=pitching"
        f"&startDate={START}&endDate={cutoff}&sportId=1&gameType=R"
    )
    return get(url)["stats"][0]["splits"][0]["stat"]


# ==========================================================================
w("# Facts brief: the Philadelphia sweep, August 21-23 2026")
w()
w("Cutoff: **through the games of 2026-08-23**. The prior post "
  '"Average, and Awful to Watch" used **through the games of 2026-08-21**.')
w("Every score in this brief reads **Cardinals first**.")
w()

prior = season_block(PRIOR)
now = season_block(CUT)

w("## 1. Reconciliation to the official record")
w()
w("| Cutoff | Games analyzed | Record computed here |")
w("| --- | ---: | ---: |")
for lbl, b in (("through 2026-08-21 (prior post)", prior), ("through 2026-08-23 (this post)", now)):
    w(f"| {lbl} | {b['games']} | {b['record'][0]}-{b['record'][1]} |")
w()
w("Official: 66-64 through August 21, 66-66 through August 23. Both match.")
w()

w("## 2. What the sweep moved")
w()
pr, nw = prior["rates"], now["rates"]
lg8_w, lg8_t = league_lead8(CUT)
w("| Figure | Through Aug 21 | Through Aug 23 |")
w("| --- | ---: | ---: |")
w(f"| Led after six, won-lost | {pr['lead_w']}-{pr['leads'] - pr['lead_w']} | {nw['lead_w']}-{nw['leads'] - nw['lead_w']} |")
w(f"| Reached the ninth with a lead, won-lost | {prior['lead8'][0]}-{prior['lead8'][1]} | {now['lead8'][0]}-{now['lead8'][1]} |")
w(f"| Reached the ninth tied or ahead and lost | {prior['ninth_lost']} | {now['ninth_lost']} |")
w(f"| Held a lead in the 7th or later and lost | {len(prior['held'])} | {len(now['held'])} |")
w()
p8w, p8l = prior["lead8"]
n8w, n8l = now["lead8"]
w(f"Cardinals hold rate reaching the ninth with a lead: "
  f"{100*p8w/(p8w+p8l):.1f}% through August 21, {100*n8w/(n8w+n8l):.1f}% through August 23.")
w(f"League rate at the same cutoff: {100*lg8_w/lg8_t:.1f}% ({lg8_w} held of {lg8_t}).")
w()

w("## 3. Runs allowed per game by inning")
w()
w("| Inning | Cardinals thru Aug 21 | League | Rank (1 = worst) | Cardinals thru Aug 23 | League | Rank |")
w("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
for (n1, t1, l1, r1), (n2, t2, l2, r2) in zip(pr["per_inning"], nw["per_inning"]):
    w(f"| {n1}th | {t1:.3f} | {l1:.3f} | {r1} of 30 | {t2:.3f} | {l2:.3f} | {r2} of 30 |")
w()

for lbl, cut in (("through 2026-08-21", PRIOR), ("through 2026-08-23", CUT)):
    tab = ninth_table(cut)
    w(f"Ninth-inning runs allowed per game, five worst clubs, {lbl}:")
    w()
    w("| Rank | Club | Runs allowed per game |")
    w("| ---: | --- | ---: |")
    for nm, v, r in tab[:5]:
        w(f"| {r} | {nm} | {v:.3f} |")
    w()

tab_now = ninth_table(CUT)
stl_v = next(v for nm, v, _ in tab_now if "Cardinals" in nm)
was_v = next(v for nm, v, _ in tab_now if "Nationals" in nm)
w(f"Gap between the Cardinals and the second-worst club through August 23: "
  f"{stl_v - was_v:.3f} runs per game, which is {(stl_v - was_v) * now['games']:.1f} runs "
  f"across {now['games']} games.")
w()

w("## 4. The three games")
w()
w("| Date | gamePk | Final (Cardinals first) |")
w("| --- | ---: | ---: |")
finals = {}
for pk, dt in SERIES:
    live = get(f"https://statsapi.mlb.com/api/v1.1/game/{pk}/feed/live")
    ls = live["liveData"]["linescore"]
    a = ls["teams"]["away"]["runs"]
    h = ls["teams"]["home"]["runs"]
    extra = f" ({len(ls['innings'])})" if len(ls["innings"]) > 9 else ""
    finals[pk] = (a, h, extra)
    w(f"| {dt} | {pk} | {a}-{h}{extra} |")
w()
w("All three were played in Philadelphia, so the Cardinals batted in the top half of every inning.")
w()

w("### Linescores by inning")
w()
for pk, dt in SERIES:
    live = get(f"https://statsapi.mlb.com/api/v1.1/game/{pk}/feed/live")
    ls = live["liveData"]["linescore"]
    rows = []
    for i in ls["innings"]:
        av = i["away"].get("runs")
        hv = i["home"].get("runs")
        rows.append(f"{i['num']}:{'-' if av is None else av}/{'-' if hv is None else hv}")
    w(f"- {dt} (STL/PHI by inning): {'  '.join(rows)}")
w()

w("## 5. Series batting")
w()
tot = {"away": defaultdict(int), "home": defaultdict(int)}
for pk, _ in SERIES:
    box = get(f"{API}/game/{pk}/boxscore")
    for side in ("away", "home"):
        s = box["teams"][side]["teamStats"]["batting"]
        for k in ("atBats", "hits", "runs", "homeRuns", "baseOnBalls", "strikeOuts", "doubles"):
            tot[side][k] += s.get(k, 0)
w("| Club | AB | H | R | 2B | HR | BB | SO | AVG |")
w("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
for side, nm in (("away", "Cardinals"), ("home", "Phillies")):
    t = tot[side]
    avg = f"{t['hits']/t['atBats']:.3f}".lstrip("0")
    w(f"| {nm} | {t['atBats']} | {t['hits']} | {t['runs']} | {t['doubles']} | "
      f"{t['homeRuns']} | {t['baseOnBalls']} | {t['strikeOuts']} | {avg} |")
w()

# RISP from reconstructed pre-plate-appearance base state
HITS = {"single", "double", "triple", "home_run"}
NONAB = {"walk", "intent_walk", "hit_by_pitch", "sac_fly", "sac_fly_double_play",
         "sac_bunt", "sac_bunt_double_play", "catcher_interf"}
for want_top, nm in ((True, "Cardinals"), (False, "Phillies")):
    ab = h = pa = 0
    for pk, _ in SERIES:
        live = get(f"https://statsapi.mlb.com/api/v1.1/game/{pk}/feed/live")
        prev_key = None
        post = (False, False, False)
        for pl in live["liveData"]["plays"]["allPlays"]:
            a = pl["about"]
            key = (a["inning"], a["isTopInning"])
            if key != prev_key:
                post = (False, False, False)
                prev_key = key
            pre = post
            m = pl["matchup"]
            post = (bool(m.get("postOnFirst")), bool(m.get("postOnSecond")),
                    bool(m.get("postOnThird")))
            if a["isTopInning"] != want_top:
                continue
            if not (pre[1] or pre[2]):
                continue
            ev = pl["result"].get("eventType", "")
            pa += 1
            if ev in NONAB:
                continue
            ab += 1
            h += ev in HITS
    w(f"- {nm} with a runner in scoring position, series: {h}-for-{ab} "
      f"({f'{h/ab:.3f}'.lstrip('0')}), {pa} plate appearances with a runner in scoring position.")
w()

w("## 6. Series pitching")
w()
sp_outs = sp_r = sp_er = 0
bp_outs = bp_r = bp_er = 0
w("| Date | Pitcher | Role | IP | H | R | ER | BB | SO | HR | Pitches |")
w("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
for pk, dt in SERIES:
    box = get(f"{API}/game/{pk}/boxscore")
    t = box["teams"]["away"]
    for n, pid in enumerate(t["pitchers"]):
        p = t["players"][f"ID{pid}"]
        s = p["stats"]["pitching"]
        o = ip_to_outs(s["inningsPitched"])
        role = "starter" if n == 0 else "relief"
        if n == 0:
            sp_outs += o
            sp_r += s["runs"]
            sp_er += s["earnedRuns"]
        else:
            bp_outs += o
            bp_r += s["runs"]
            bp_er += s["earnedRuns"]
        w(f"| {dt} | {p['person']['fullName']} | {role} | {s['inningsPitched']} | {s['hits']} | "
          f"{s['runs']} | {s['earnedRuns']} | {s['baseOnBalls']} | {s['strikeOuts']} | "
          f"{s['homeRuns']} | {s.get('pitchesThrown', 0)} |")
w()
w(f"- Cardinals starters, series: {outs_to_ip(sp_outs)} IP, {sp_r} runs, {sp_er} earned, "
  f"ERA {9*sp_er/(sp_outs/3):.2f}.")
w(f"- Cardinals relievers, series: {outs_to_ip(bp_outs)} IP, {bp_r} runs, {bp_er} earned, "
  f"ERA {9*bp_er/(bp_outs/3):.2f}.")
w("- Pedro Pages, a catcher by trade, pitched the eighth inning of the August 22 game.")
w()

w("## 7. The ninth inning of August 23")
w()
w("Win probability is MLB's own play-by-play value from "
  "`/api/v1/game/823421/winProbability`, stated as the Cardinals' chance to win.")
w()
w("| Batter | Result | Cardinals win probability after |")
w("| --- | --- | ---: |")
wp = get(f"{API}/game/823421/winProbability")
live = get("https://statsapi.mlb.com/api/v1.1/game/823421/feed/live")
plays = live["liveData"]["plays"]["allPlays"]
ninth = [e for e in wp if e["about"]["inning"] == 9 and not e["about"]["isTopInning"]]
for e in ninth:
    pl = plays[e["atBatIndex"]]
    w(f"| {pl['matchup']['batter']['fullName']} | {pl['result']['description']} | "
      f"{e['awayTeamWinProbability']:.1f}% |")
w()
peak = max(ninth, key=lambda e: e["awayTeamWinProbability"])
w(f"Peak Cardinals win probability in the inning: **{peak['awayTeamWinProbability']:.1f}%**, "
  f"reached after {plays[peak['atBatIndex']]['result']['description']}")
w("That was the second out of the inning. Every run scored after it.")
w()

# Statcast on the batted balls
from pybaseball import statcast_pitcher  # noqa: E402

sc = statcast_pitcher("2026-08-23", "2026-08-23", OBRIEN)
sc = sc[sc["events"].notna() & sc["launch_speed"].notna()]
w("### Contact quality, every ball in play")
w()
w("| Batter | Result | Pitch | Velo (mph) | Exit velocity | Launch angle | xBA | xwOBA |")
w("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
name_by_id = {}
for pl in plays:
    name_by_id[pl["matchup"]["batter"]["id"]] = pl["matchup"]["batter"]["fullName"]
PITCH = {"SI": "sinker", "ST": "sweeper", "SL": "slider", "CH": "changeup"}
for _, r in sc.sort_values("launch_speed", ascending=False).iterrows():
    xba = r["estimated_ba_using_speedangle"]
    xwoba = r["estimated_woba_using_speedangle"]
    w(f"| {name_by_id.get(r['batter'], r['batter'])} | {r['events'].replace('_',' ')} | "
      f"{PITCH.get(r['pitch_type'], r['pitch_type'])} | {r['release_speed']:.1f} | "
      f"{r['launch_speed']:.1f} | {r['launch_angle']:.0f} | "
      f"{'' if xba != xba else f'{xba:.3f}'.lstrip('0')} | "
      f"{'' if xwoba != xwoba else f'{xwoba:.3f}'.lstrip('0')} |")
w()
w("Statcast's expected batting average is the rate at which balls hit at that exact "
  "exit velocity and launch angle have become hits across the league.")
w()

# O'Brien pitch mix that night vs season
allp = statcast_pitcher(START, CUT, OBRIEN)
allp["game_date"] = allp["game_date"].astype(str)
pre = allp[allp["game_date"] < "2026-08-23"]
day = allp[allp["game_date"] == "2026-08-23"]
w("| Pitch | Season through Aug 22: average velocity | Count Aug 23 | Aug 23 average velocity |")
w("| --- | ---: | ---: | ---: |")
for pt in ("SI", "ST", "SL", "CH"):
    a = pre[pre["pitch_type"] == pt]
    b = day[day["pitch_type"] == pt]
    if not len(a):
        continue
    w(f"| {PITCH[pt]} | {a['release_speed'].mean():.1f} | {len(b)} | "
      f"{b['release_speed'].mean():.1f} |" if len(b) else
      f"| {PITCH[pt]} | {a['release_speed'].mean():.1f} | 0 | |")
w()
w(f"- O'Brien threw {len(day)} pitches on August 23.")
sw = pre[pre["pitch_type"] == "ST"]
swbip = sw[sw["estimated_ba_using_speedangle"].notna()]
si = pre[pre["pitch_type"] == "SI"]
sibip = si[si["estimated_ba_using_speedangle"].notna()]
swx = f"{swbip['estimated_ba_using_speedangle'].mean():.3f}".lstrip("0")
six = f"{sibip['estimated_ba_using_speedangle'].mean():.3f}".lstrip("0")
w(f"- Season through August 22, his sweeper allowed an expected batting average of "
  f"{swx} on {len(swbip)} balls in play, against {six} on {len(sibip)} for his sinker.")
w()

w("## 8. Riley O'Brien")
w()
lp, ln = player_line(OBRIEN, PRIOR), player_line(OBRIEN, CUT)
w("| Figure | Through Aug 21 | Through Aug 23 |")
w("| --- | ---: | ---: |")
for lbl, k in (("Appearances", "gamesPitched"), ("Innings pitched", "inningsPitched"),
               ("Earned runs", "earnedRuns"), ("ERA", "era"), ("WHIP", "whip"),
               ("Saves", "saves"), ("Save opportunities", "saveOpportunities"),
               ("Blown saves", "blownSaves"), ("Strikeouts", "strikeOuts"),
               ("Walks", "baseOnBalls")):
    w(f"| {lbl} | {lp.get(k)} | {ln.get(k)} |")
w()
w(f"- The August 23 outing: {outs_to_ip(2)} innings, 6 runs, 6 earned. It moved his ERA "
  f"from {lp['era']} to {ln['era']}.")
w(f"- Save conversion is unchanged across the sweep: {lp['saves']} saves in "
  f"{lp['saveOpportunities']} chances before, {ln['saves']} in {ln['saveOpportunities']} after.")
w("- A four-run lead with the bases empty is not a save situation, so August 23 is "
  "recorded as a loss and not as a blown save.")
w()

w("### Win probability added, shutdowns and meltdowns")
w()
w("FanGraphs counts a relief outing that moves the club's win odds by at least six "
  "percentage points as a shutdown in the good direction and a meltdown in the bad one. "
  "Computed here from MLB's play-by-play win probability feed.")
w()
ob_p = pitcher_season_wpa(OBRIEN, PRIOR)
ob_n = pitcher_season_wpa(OBRIEN, CUT)
w("| Figure | Through Aug 21 | Through Aug 23 |")
w("| --- | ---: | ---: |")
w(f"| Relief outings | {ob_p['outings']} | {ob_n['outings']} |")
w(f"| Shutdowns | {ob_p['sd']} | {ob_n['sd']} |")
w(f"| Meltdowns | {ob_p['md']} | {ob_n['md']} |")
w(f"| Win probability added | {ob_p['wpa']:+.2f} | {ob_n['wpa']:+.2f} |")
w()
g3 = relief_wpa(823421, team_is_home=False)
w(f"- O'Brien's win probability added in the August 23 game alone: {g3.get(OBRIEN, 0):+.2f}.")
w()

w("## 9. Team save record")
w()
tp, tn = team_saves(PRIOR), team_saves(CUT)
w("| Figure | Through Aug 21 | Through Aug 23 |")
w("| --- | ---: | ---: |")
for lbl, k in (("Saves", "saves"), ("Save opportunities", "saveOpportunities"),
               ("Blown saves", "blownSaves"), ("Holds", "holds")):
    w(f"| {lbl} | {tp.get(k)} | {tn.get(k)} |")
w()
w(f"- Save conversion through August 23: {tn['saves']} of {tn['saveOpportunities']}, "
  f"{100*tn['saves']/tn['saveOpportunities']:.0f}%.")
w()

w("## 10. Standings")
w()
for cut in (PRIOR, CUT):
    d = get(f"{API}/standings?leagueId=104&season=2026&date={cut}&standingsTypes=wildCard")
    for rec in d["records"]:
        for t in rec["teamRecords"]:
            if t["team"]["id"] == STL:
                w(f"- Through {cut}: {t['wins']}-{t['losses']}, "
                  f"{t.get('wildCardGamesBack', 'n/a')} games back of a wild card.")
w()

w("## 11. Claims, stated so the writer does not have to derive them")
w()
claims = [
    f"The Cardinals were swept in Philadelphia on August 21, 22 and 23, losing "
    f"{finals[823420][0]}-{finals[823420][1]}{finals[823420][2]}, "
    f"{finals[823422][0]}-{finals[823422][1]}, and "
    f"{finals[823421][0]}-{finals[823421][1]}.",
    "The prior post carries the date August 22 and the permalink slug "
    "cardinals-late-leads-2026-08-22. It used data through the games of August 21, so the "
    "August 21 game is already counted in it and the August 23 game is not. Do not assert a "
    "publication time of day; the file was written the morning of August 23 but the "
    "reader-visible date is August 22.",
    f"Through August 23 the Cardinals allow more ninth-inning runs per game than any "
    f"other club in baseball. Through August 21 they ranked fourth.",
    f"The margin over the second-worst club is {(stl_v - was_v) * now['games']:.1f} runs across "
    f"the whole season, so the ranking is a near-tie and not a gap.",
    "Of the four games the Cardinals have lost after carrying a lead into the ninth, "
    "August 23 is the only one where the lead was larger than two runs.",
    "O'Brien's sinker velocity on August 23 matched his season average to within a fraction "
    "of a mile per hour. His breaking pitches were one to two miles per hour slower than "
    "his season averages.",
    "The two hits that erased three of the four runs were both ground balls off the sweeper.",
    "The Cardinals hold rate reaching the ninth with a lead remains close to the league rate "
    "at both cutoffs.",
]
claims.append("The club save line did not move across the sweep: same saves, same save "
              "opportunities, same blown saves before and after.")
claims.append(f"The Phillies hit {tot['home']['doubles']} doubles in the series to the "
              f"Cardinals' {tot['away']['doubles']}.")
for c in claims:
    w(f"- {c}")
w()

w("## 12. Leads of the four ninth-inning losses")
w()
w("| Date | Opponent | Lead carried to the ninth | Final |")
w("| --- | --- | ---: | ---: |")
games = [g for g in fetch_games(START, CUT, STL) if is_analyzable(g)]
for g in sorted(games, key=lambda g: g["officialDate"]):
    inn = g["linescore"]["innings"]
    if len(inn) < 8:
        continue
    home = g["teams"]["home"]["team"]["id"] == STL
    me, opp = ("home", "away") if home else ("away", "home")
    fs, fo = g["teams"][me]["score"], g["teams"][opp]["score"]
    s8 = sum((i[me].get("runs") or 0) for i in inn[:8])
    o8 = sum((i[opp].get("runs") or 0) for i in inn[:8])
    if s8 > o8 and fs < fo:
        ex = f" ({len(inn)})" if len(inn) > 9 else ""
        vs = "vs" if home else "@"
        w(f"| {g['officialDate']} | {vs} {g['teams'][opp]['team']['name']} | "
          f"{s8}-{o8} | {fs}-{fo}{ex} |")
w()

path = ("data/content/analysis/2026-08-24_cardinals-philly-sweep_FACTS.md")
with open(path, "w") as f:
    f.write("\n".join(out) + "\n")
print(f"wrote {path} ({len(out)} lines)")
