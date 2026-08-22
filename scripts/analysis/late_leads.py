"""Late-lead analysis: how a team fares once it reaches the 7th inning ahead.

Answers three questions off a single MLB Stats API schedule pull:

1. Record when leading / tied after six complete innings.
2. Games where a post-6th lead was surrendered and won back anyway.
3. Games lost after holding a lead at any point from the 7th inning on.

Everything derives from the ``linescore`` hydration on the schedule endpoint,
which returns per-inning runs for both clubs. Half-inning ordering is
reconstructed from that (top precedes bottom within each inning number), so a
lead that flips inside an inning is caught at the correct half.

Usage:
    uv run python -m scripts.analysis.late_leads
    uv run python -m scripts.analysis.late_leads --team 138 --end 2026-08-22
    uv run python -m scripts.analysis.late_leads --league
    uv run python -m scripts.analysis.late_leads --json out.json
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from collections import defaultdict
from datetime import date

API = "https://statsapi.mlb.com/api/v1"
STL = 138

# The schedule endpoint degrades on very wide ranges, so a full season is
# pulled in chunks and de-duplicated by gamePk.
CHUNK_DAYS = 45


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=90) as resp:
        return json.load(resp)


def fetch_games(start: str, end: str, team_id: int | None = None) -> list[dict]:
    """Pull completed regular-season games with linescores, chunked by date."""
    team = f"&teamId={team_id}" if team_id else ""
    # A postponed game and its makeup share a gamePk and both appear on the
    # schedule, so keep whichever entry actually got played.
    best: dict[int, dict] = {}
    d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    cur = d0
    while cur <= d1:
        stop = min(date.fromordinal(cur.toordinal() + CHUNK_DAYS - 1), d1)
        data = _get(
            f"{API}/schedule?sportId=1&startDate={cur}&endDate={stop}"
            f"&gameType=R&hydrate=linescore{team}"
        )
        for day in data.get("dates", []):
            for g in day.get("games", []):
                prior = best.get(g["gamePk"])
                if prior is None or (
                    prior["status"]["codedGameState"] not in ("F", "O")
                    and g["status"]["codedGameState"] in ("F", "O")
                ):
                    best[g["gamePk"]] = g
        cur = date.fromordinal(stop.toordinal() + 1)
    return sorted(best.values(), key=lambda g: g["officialDate"])


def is_analyzable(game: dict) -> bool:
    """Final/official games that reached six complete innings."""
    if game["status"]["codedGameState"] not in ("F", "O"):
        return False
    innings = (game.get("linescore") or {}).get("innings", [])
    return len(innings) >= 6


def half_innings(game: dict, home: bool) -> list[tuple[int, str, int, int]]:
    """Running (inning, half, team_runs, opp_runs) after every half played.

    A half with ``runs: None`` was never played (an unneeded bottom of the 9th)
    and is skipped rather than counted as a scoreless frame.
    """
    innings = (game.get("linescore") or {}).get("innings", [])
    team = opp = 0
    points: list[tuple[int, str, int, int]] = []
    for inn in innings:
        for half in ("away", "home"):
            runs = inn.get(half, {}).get("runs")
            if runs is None:
                continue
            if (half == "home") == home:
                team += runs
            else:
                opp += runs
            points.append((inn["num"], "T" if half == "away" else "B", team, opp))
    return points


def classify(game: dict, side: str) -> dict:
    """Bucket one club's outcome in one game."""
    home = side == "home"
    opp_side = "away" if home else "home"
    points = half_innings(game, home)
    through_6 = [p for p in points if p[0] <= 6][-1]
    post_6 = [p for p in points if p[0] > 6]
    won = bool(game["teams"][side].get("isWinner"))

    after6 = (through_6[2], through_6[3])
    led6 = after6[0] > after6[1]
    tied6 = after6[0] == after6[1]
    # Held a lead at any point from the 7th on, however briefly.
    held_late = led6 or any(p[2] > p[3] for p in post_6)
    # Mirror image: trailed at any point from the end of the 6th on. The deficit
    # must be measured from the after-6 state onward, not from the 7th onward,
    # or a team that trailed after six and went ahead in the 7th reports a
    # negative "deficit" and drops out of the comeback set.
    deficits = [after6[1] - after6[0]] + [p[3] - p[2] for p in post_6]
    trailed_late = max(deficits) > 0
    # Score after the last half of the 8th, for "still losing entering the 9th".
    after8 = next((p for p in reversed(points) if p[0] <= 8), through_6)
    # First half-inning after the 6th at which the lead was no longer held.
    surrendered = next((p for p in post_6 if p[2] <= p[3]), None) if led6 else None

    return {
        "date": game["officialDate"],
        "gamePk": game["gamePk"],
        "home": home,
        "opponent": game["teams"][opp_side]["team"]["name"],
        "won": won,
        "after6": after6,
        "final": (game["teams"][side]["score"], game["teams"][opp_side]["score"]),
        "led6": led6,
        "tied6": tied6,
        "held_late": held_late,
        "surrendered_at": surrendered[:2] if surrendered else None,
        "fell_behind": any(p[2] < p[3] for p in post_6),
        "trailed_late": trailed_late,
        "max_deficit_late": max(deficits),
        "after8": (after8[2], after8[3]),
        "sequence": " ".join(f"{h}{n}:{a}-{b}" for n, h, a, b in post_6),
    }


def analyze(team_id: int, start: str, end: str) -> dict:
    games = fetch_games(start, end, team_id)
    rows, skipped = [], []
    for g in games:
        if not is_analyzable(g):
            skipped.append((g["officialDate"], g["status"]["detailedState"]))
            continue
        side = "home" if g["teams"]["home"]["team"]["id"] == team_id else "away"
        rows.append(classify(g, side))

    led = [r for r in rows if r["led6"]]
    tied = [r for r in rows if r["tied6"]]
    late = [r for r in rows if r["held_late"]]
    trailed = [r for r in rows if r["trailed_late"]]
    return {
        "analyzed": len(rows),
        "skipped": skipped,
        "rows": rows,
        "led6_won": [r for r in led if r["won"]],
        "led6_lost": [r for r in led if not r["won"]],
        "tied6_won": [r for r in tied if r["won"]],
        "tied6_lost": [r for r in tied if not r["won"]],
        "recovered": [r for r in led if r["won"] and r["surrendered_at"]],
        "late_lost": [r for r in late if not r["won"]],
        "late_won": [r for r in late if r["won"]],
        # Comeback wins: trailed at any point from the end of the 6th and won.
        "comebacks": [r for r in trailed if r["won"]],
        "trailed_late": trailed,
        # Of those, the ones still losing when the 9th began.
        "comebacks_from_9th": [r for r in trailed if r["won"] and r["after8"][0] < r["after8"][1]],
    }


def league_table(start: str, end: str) -> list[dict]:
    games = [g for g in fetch_games(start, end) if is_analyzable(g)]
    acc: dict[int, dict] = defaultdict(
        lambda: {"name": "", "lt": 0, "lt_w": 0, "late": 0, "late_w": 0, "cb": 0}
    )
    for g in games:
        for side in ("home", "away"):
            team = g["teams"][side]["team"]
            row = classify(g, side)
            s = acc[team["id"]]
            s["name"] = team["name"]
            if row["led6"] or row["tied6"]:
                s["lt"] += 1
                s["lt_w"] += row["won"]
            if row["held_late"]:
                s["late"] += 1
                s["late_w"] += row["won"]
            if row["trailed_late"] and row["won"]:
                s["cb"] += 1
    return sorted(acc.values(), key=lambda r: -(r["late"] - r["late_w"]))


def rate_report(team_id: int, start: str, end: str) -> dict:
    """League-relative rates for one club: lead-margin matching, per-inning runs
    allowed, and the late-inning run decomposition by game state.

    Margin matching is the important one. "Leading after six" lumps a one-run
    lead with a seven-run lead, and a club that holds thin leads will lose more
    of them than a flat league win rate predicts, without being any worse at
    holding them. Comparing each lead to how the league fares from that exact
    margin removes the confound.
    """
    games = [g for g in fetch_games(start, end) if is_analyzable(g)]

    by_margin: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    inn_ra: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    played: dict[int, int] = defaultdict(int)
    mine: dict[str, list] = {"margins": [], "lead_w": 0, "tie_g": 0, "tie_w": 0}
    close = {"g": 0, "rs": 0, "ra": 0}
    decided = {"g": 0, "rs": 0, "ra": 0}
    lg_rs = lg_ra = lg_n = 0

    for g in games:
        for side in ("home", "away"):
            tid = g["teams"][side]["team"]["id"]
            opp = "away" if side == "home" else "home"
            played[tid] += 1
            lg_n += 1
            points = half_innings(g, side == "home")
            after6 = [p for p in points if p[0] <= 6][-1]
            margin = after6[2] - after6[3]
            won = bool(g["teams"][side].get("isWinner"))
            if margin > 0:
                by_margin[margin][0] += won
                by_margin[margin][1] += 1
            for i in g["linescore"]["innings"]:
                ra = i.get(opp, {}).get("runs") or 0
                rs = i.get(side, {}).get("runs") or 0
                inn_ra[tid][min(i["num"], 10)] += ra
                if i["num"] > 6:
                    lg_rs += rs
                    lg_ra += ra
            if tid != team_id:
                continue
            if margin > 0:
                mine["margins"].append(margin)
                mine["lead_w"] += won
            elif margin == 0:
                mine["tie_g"] += 1
                mine["tie_w"] += won
            bucket = close if abs(margin) <= 3 else decided
            bucket["g"] += 1
            for i in g["linescore"]["innings"]:
                if i["num"] > 6:
                    bucket["rs"] += i.get(side, {}).get("runs") or 0
                    bucket["ra"] += i.get(opp, {}).get("runs") or 0

    lg_rs_pg, lg_ra_pg = lg_rs / lg_n, lg_ra / lg_n
    # Expected wins from this club's own leads, matched margin for margin.
    exp_leads = sum(by_margin[m][0] / by_margin[m][1] for m in mine["margins"])
    tie_exp = mine["tie_g"] * 0.5

    per_inning = []
    for n in range(7, 10):
        team_pg = inn_ra[team_id][n] / played[team_id]
        lg_pg = sum(inn_ra[t][n] for t in played) / sum(played.values())
        worse = sorted(played, key=lambda t: -inn_ra[t][n] / played[t])
        per_inning.append((n, team_pg, lg_pg, worse.index(team_id) + 1))

    def split(b: dict) -> tuple[float, float, float]:
        ra_d = b["ra"] - lg_ra_pg * b["g"]
        rs_d = b["rs"] - lg_rs_pg * b["g"]
        return ra_d, rs_d, rs_d - ra_d

    return {
        "leads": len(mine["margins"]),
        "lead_w": mine["lead_w"],
        "lead_exp": exp_leads,
        "mean_margin": sum(mine["margins"]) / len(mine["margins"]),
        "lg_mean_margin": sum(m * by_margin[m][1] for m in by_margin)
        / sum(v[1] for v in by_margin.values()),
        "tie_g": mine["tie_g"],
        "tie_w": mine["tie_w"],
        "tie_exp": tie_exp,
        "delta": (mine["lead_w"] - exp_leads) + (mine["tie_w"] - tie_exp),
        "per_inning": per_inning,
        "close": (close["g"],) + split(close),
        "decided": (decided["g"],) + split(decided),
    }


def _fmt(row: dict) -> str:
    ha = "vs" if row["home"] else "@"
    return (
        f"{row['date']}  {ha} {row['opponent']:<24} "
        f"aft6 {row['after6'][0]}-{row['after6'][1]:<3} "
        f"final {row['final'][0]}-{row['final'][1]}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--team", type=int, default=STL, help="MLB team id (default 138, STL)")
    ap.add_argument("--start", default=f"{date.today().year}-03-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--league", action="store_true", help="also print the 30-team table")
    ap.add_argument(
        "--rates",
        action="store_true",
        help="league-relative rates: margin matching, per-inning, run decomposition",
    )
    ap.add_argument("--json", dest="json_out", help="write full results to this path")
    args = ap.parse_args()

    res = analyze(args.team, args.start, args.end)
    lw, ll = len(res["led6_won"]), len(res["led6_lost"])
    tw, tl = len(res["tied6_won"]), len(res["tied6_lost"])

    print(f"Games analyzed: {res['analyzed']}   skipped: {len(res['skipped'])}")
    print(f"Led after 6:     {lw}-{ll}")
    print(f"Tied after 6:    {tw}-{tl}")
    print(f"Led or tied:     {lw + tw}-{ll + tl}")
    print(f"Held a lead in the 7th or later: {len(res['late_won'])}-{len(res['late_lost'])}")

    print(f"\nLOST AFTER LEADING THROUGH 6 ({ll}):")
    for r in res["led6_lost"]:
        print(_fmt(r))
        print(f"    surrendered {r['surrendered_at'][1]}{r['surrendered_at'][0]}  {r['sequence']}")

    print(f"\nSURRENDERED A POST-6TH LEAD AND WON ANYWAY ({len(res['recovered'])}):")
    for r in res["recovered"]:
        kind = "fell behind" if r["fell_behind"] else "tied only"
        print(f"{_fmt(r)}  [{kind}]")
        print(f"    {r['sequence']}")

    print(f"\nLOST AFTER HOLDING A LEAD IN THE 7TH OR LATER ({len(res['late_lost'])}):")
    for r in res["late_lost"]:
        tag = "led aft 6" if r["led6"] else "took the lead after the 6th"
        print(f"{_fmt(r)}  [{tag}]")
        print(f"    {r['sequence']}")

    cb, ll = len(res["comebacks"]), len(res["late_lost"])
    print(f"\nCOMEBACK WINS, TRAILED FROM THE END OF THE 6TH ON ({cb}):")
    for r in res["comebacks"]:
        ninth = "  [still losing entering the 9th]" if r["after8"][0] < r["after8"][1] else ""
        print(f"{_fmt(r)}  down {r['max_deficit_late']}{ninth}")
    print(f"\nLEDGER: {cb} comeback wins, {ll} late-lead losses, net {cb - ll:+d}")

    if args.league:
        print("\n" + "=" * 74)
        header = (
            f"{'Team':<26}{'Comeback W':>11}{'Late-lead L':>13}{'Net':>6}{'Led/tied aft 6':>18}"
        )
        print(header)
        table = sorted(
            league_table(args.start, args.end), key=lambda r: -(r["cb"] - (r["late"] - r["late_w"]))
        )
        for r in table:
            losses = r["late"] - r["late_w"]
            lt_rec = f"{r['lt_w']}-{r['lt'] - r['lt_w']}"
            print(f"{r['name']:<26}{r['cb']:>11}{losses:>13}{r['cb'] - losses:>+6}{lt_rec:>18}")
        n = len(table)
        print(
            f"\nMLB average: {sum(r['cb'] for r in table) / n:.1f} comeback wins, "
            f"{sum(r['late'] - r['late_w'] for r in table) / n:.1f} late-lead losses"
        )

    if args.rates:
        r = rate_report(args.team, args.start, args.end)
        print("\n" + "=" * 74)
        print("MARGIN-MATCHED (each lead compared to the league at that exact margin)")
        print(f"  mean lead margin {r['mean_margin']:.2f} vs league {r['lg_mean_margin']:.2f}")
        print(
            f"  {r['leads']} leads: won {r['lead_w']}, expected {r['lead_exp']:.2f}"
            f"  -> {r['lead_w'] - r['lead_exp']:+.2f}"
        )
        print(
            f"  {r['tie_g']} ties:  won {r['tie_w']}, expected {r['tie_exp']:.2f}"
            f"  -> {r['tie_w'] - r['tie_exp']:+.2f}"
        )
        print(f"  NET {r['delta']:+.2f} games")

        print("\nRUNS ALLOWED PER GAME, BY INNING")
        for n, team_pg, lg_pg, rank in r["per_inning"]:
            print(
                f"  {n}th: {team_pg:.3f} vs league {lg_pg:.3f}  "
                f"({team_pg - lg_pg:+.3f})  {rank} of 30 worst"
            )

        print("\nINNINGS 7+ RUN DECOMPOSITION (vs a league-average club)")
        for lbl, key in (("within 3 after six", "close"), ("already decided", "decided")):
            g, ra_d, rs_d, net = r[key]
            print(
                f"  {lbl:<20} {g:>4} games   allowed {ra_d:+6.1f}   "
                f"scored {rs_d:+6.1f}   net {net:+6.1f}"
            )
        total = r["close"][3] + r["decided"][3]
        print(
            f"  {'total':<20} {r['close'][0] + r['decided'][0]:>4} games{'':>32}net {total:+6.1f}"
        )

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
        print(f"\nWrote {args.json_out}")


if __name__ == "__main__":
    main()
