#!/usr/bin/env python3
"""
Actualizador automático de datos del FC Barcelona (Temporada 2026/27)
Fuentes públicas gratuitas (sin claves de pago):
  - Fútbol (LaLiga, Champions, Copa del Rey, Supercopa): API pública de ESPN (equipo 83).
    * Consulta tanto /schedule (resultados pasados) como /schedule?fixture=true (partidos futuros)
      y también /soccer/all/teams/83/schedule?fixture=true como respaldo global.
  - Baloncesto Euroliga: API oficial pública de EuroLeague (temporada E2026, equipo BAR).
  - Baloncesto ACB / Copa: TheSportsDB v1 + calendario .ics opcional (variable BASKET_ICS_URL).
  - Posibles eliminatorias: ventanas oficiales 2026/27 (se ocultan si ya hay partido confirmado).
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

MADRID_TZ = ZoneInfo("Europe/Madrid")
UTC_TZ = timezone.utc

SEASON_LABEL = "2026/27"
ESPN_BARCA_ID = "83"
EUROLEAGUE_SEASON = "E2026"
EUROLEAGUE_TEAM = "BAR"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT_DIR / "data" / "datos.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/xml, text/calendar, */*",
}

ESPN_LEAGUES = {
    "laliga": {
        "slug": "esp.1",
        "name": "LaLiga EA Sports",
        "short": "LaLiga",
        "standings": True,
    },
    "champions": {
        "slug": "uefa.champions",
        "name": "UEFA Champions League",
        "short": "Champions",
        "standings": True,
    },
    "copa": {
        "slug": "esp.copa_del_rey",
        "name": "Copa del Rey",
        "short": "Copa",
        "standings": False,
    },
    "supercopa": {
        "slug": "esp.super_cup",
        "name": "Supercopa de España",
        "short": "Supercopa",
        "standings": False,
    },
}

SLUG_TO_COMP = {meta["slug"]: key for key, meta in ESPN_LEAGUES.items()}

POSSIBLE_FOOTBALL_KNOCKOUTS = [
    {"date": "2027-01-10", "comp": "supercopa", "comp_name": "Supercopa de España", "round": "Posible Final", "note": "Solo si el Barça supera la semifinal de la Supercopa."},
    {"date": "2027-01-13", "comp": "copa", "comp_name": "Copa del Rey", "round": "Posible Octavos de final", "note": "Semana prevista para octavos de final (partido único)."},
    {"date": "2027-02-03", "comp": "copa", "comp_name": "Copa del Rey", "round": "Posible Cuartos de final", "note": "Semana prevista para cuartos de final (partido único)."},
    {"date": "2027-02-10", "comp": "copa", "comp_name": "Copa del Rey", "round": "Posible Semifinal (Ida)", "note": "Ventana prevista para la ida de semifinales."},
    {"date": "2027-03-03", "comp": "copa", "comp_name": "Copa del Rey", "round": "Posible Semifinal (Vuelta)", "note": "Ventana prevista para la vuelta de semifinales."},
    {"date": "2027-04-24", "comp": "copa", "comp_name": "Copa del Rey", "round": "Posible Final", "note": "Fecha estimada de la final de la Copa del Rey (La Cartuja)."},
    {"date": "2027-02-16", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Play-off (Ida)", "note": "Solo en caso de terminar entre el 9º y el 24º en la Fase Liga."},
    {"date": "2027-02-23", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Play-off (Vuelta)", "note": "Vuelta del play-off de acceso a octavos."},
    {"date": "2027-03-09", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Octavos (Ida)", "note": "Semana prevista de ida de octavos de final."},
    {"date": "2027-03-16", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Octavos (Vuelta)", "note": "Semana prevista de vuelta de octavos de final."},
    {"date": "2027-04-06", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Cuartos (Ida)", "note": "Semana prevista de ida de cuartos de final."},
    {"date": "2027-04-13", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Cuartos (Vuelta)", "note": "Semana prevista de vuelta de cuartos de final."},
    {"date": "2027-04-27", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Semifinal (Ida)", "note": "Semana prevista de ida de semifinales."},
    {"date": "2027-05-04", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Semifinal (Vuelta)", "note": "Semana prevista de vuelta de semifinales."},
    {"date": "2027-05-29", "comp": "champions", "comp_name": "UEFA Champions League", "round": "Posible Final", "note": "Final de la UEFA Champions League 2026/27."},
]

POSSIBLE_BASKET_KNOCKOUTS = [
    {"date": "2027-02-18", "comp": "copa_acb", "comp_name": "Copa del Rey ACB", "round": "Posible Cuartos de final", "note": "Torneo del KO de la ACB (cuartos de final)."},
    {"date": "2027-02-20", "comp": "copa_acb", "comp_name": "Copa del Rey ACB", "round": "Posible Semifinal", "note": "Semifinales de la Copa del Rey ACB."},
    {"date": "2027-02-21", "comp": "copa_acb", "comp_name": "Copa del Rey ACB", "round": "Posible Final", "note": "Final de la Copa del Rey ACB."},
    {"date": "2027-04-20", "comp": "euroleague", "comp_name": "Euroliga", "round": "Posible Playoff (Partido 1)", "note": "Inicio previsto de los playoffs de cuartos de final de Euroliga."},
    {"date": "2027-04-22", "comp": "euroleague", "comp_name": "Euroliga", "round": "Posible Playoff (Partido 2)", "note": "Segundo partido de los playoffs de Euroliga."},
    {"date": "2027-04-27", "comp": "euroleague", "comp_name": "Euroliga", "round": "Posible Playoff (Partido 3)", "note": "Tercer partido de los playoffs de Euroliga."},
    {"date": "2027-05-21", "comp": "euroleague", "comp_name": "Euroliga", "round": "Posible Final Four (Semifinal)", "note": "Semifinales de la Final Four de Euroliga."},
    {"date": "2027-05-23", "comp": "euroleague", "comp_name": "Euroliga", "round": "Posible Final Four (Final)", "note": "Final de la Euroliga 2026/27."},
    {"date": "2027-06-01", "comp": "acb", "comp_name": "Liga Endesa ACB", "round": "Posible Playoff Cuartos", "note": "Inicio estimado de los playoffs de Liga Endesa."},
    {"date": "2027-06-09", "comp": "acb", "comp_name": "Liga Endesa ACB", "round": "Posible Playoff Semifinal", "note": "Semifinales de los playoffs de Liga Endesa."},
    {"date": "2027-06-18", "comp": "acb", "comp_name": "Liga Endesa ACB", "round": "Posible Final ACB", "note": "Ventana estimada de la final de la Liga Endesa."},
]


def http_get(url: str, timeout: int = 20) -> str | None:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        print(f"[WARN] Error descargando {url}: {exc}", file=sys.stderr)
        return None


def http_get_json(url: str, timeout: int = 20) -> Any | None:
    raw = http_get(url, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"[WARN] JSON inválido desde {url}: {exc}", file=sys.stderr)
        return None


def load_previous_data() -> dict[str, Any]:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def parse_iso_to_madrid(date_str: str) -> datetime | None:
    if not date_str:
        return None
    s = date_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC_TZ)
        return dt.astimezone(MADRID_TZ)
    except ValueError:
        return None


def normalize_barca_name(name: str) -> str:
    low = (name or "").strip().lower()
    if low in ("barcelona", "fc barcelona", "f.c. barcelona", "barca", "barça"):
        return "FC Barcelona"
    return (name or "").strip()


def is_barca_team(team_id: str | None, name: str | None) -> bool:
    if str(team_id or "") == ESPN_BARCA_ID:
        return True
    low = (name or "").lower()
    return "barcelona" in low or "barça" in low or "barca" in low


def extract_score_int(comp_obj: dict[str, Any]) -> int | None:
    score = comp_obj.get("score")
    if isinstance(score, dict):
        val = score.get("value")
        if val is not None:
            try:
                return int(round(float(val)))
            except Exception:
                pass
        dv = score.get("displayValue")
        if dv is not None and str(dv).isdigit():
            return int(dv)
    elif isinstance(score, (int, float)):
        return int(score)
    elif isinstance(score, str) and score.isdigit():
        return int(score)
    return None


def detect_comp_from_event(ev: dict[str, Any]) -> tuple[str, str] | None:
    league = ev.get("league") or {}
    slug = (league.get("slug") or "").lower()
    if slug in SLUG_TO_COMP:
        key = SLUG_TO_COMP[slug]
        return key, ESPN_LEAGUES[key]["name"]

    text = " ".join([
        slug,
        str(league.get("name") or ""),
        str(league.get("shortName") or ""),
        str((ev.get("season") or {}).get("displayName") or ""),
        str((ev.get("seasonType") or {}).get("name") or ""),
    ]).lower()

    if "champions" in text:
        return "champions", ESPN_LEAGUES["champions"]["name"]
    if "copa del rey" in text or "copa_del_rey" in text:
        return "copa", ESPN_LEAGUES["copa"]["name"]
    if "supercopa" in text or "super cup" in text or "super_cup" in text:
        return "supercopa", ESPN_LEAGUES["supercopa"]["name"]
    if "laliga" in text or "la liga" in text or "primera" in text:
        return "laliga", ESPN_LEAGUES["laliga"]["name"]
    return None


def parse_espn_event(ev: dict[str, Any], comp_key: str, comp_name: str) -> dict[str, Any] | None:
    competitions = ev.get("competitions") or []
    if not competitions:
        return None
    c = competitions[0]
    competitors = c.get("competitors") or []
    if len(competitors) < 2:
        return None

    home_c = next((x for x in competitors if x.get("homeAway") == "home"), competitors[0])
    away_c = next((x for x in competitors if x.get("homeAway") == "away"), competitors[1])

    home_team = home_c.get("team") or {}
    away_team = away_c.get("team") or {}

    home_name = normalize_barca_name(home_team.get("displayName") or home_team.get("shortDisplayName") or "Local")
    away_name = normalize_barca_name(away_team.get("displayName") or away_team.get("shortDisplayName") or "Visitante")

    dt_madrid = parse_iso_to_madrid(c.get("date") or ev.get("date") or "")
    if not dt_madrid:
        return None

    status_obj = (c.get("status") or ev.get("status") or {}).get("type") or {}
    state = (status_obj.get("state") or "pre").lower()
    status_name = (status_obj.get("name") or "").upper()
    status_detail = (status_obj.get("shortDetail") or status_obj.get("detail") or "").upper()
    completed = bool(status_obj.get("completed")) or state == "post"
    time_valid = c.get("timeValid", True)

    is_tbd = (
        not bool(time_valid)
        or "TBD" in status_name
        or "TBD" in status_detail
        or (state == "pre" and dt_madrid.hour in (0, 1, 2) and dt_madrid.minute == 0)
    )
    hour_confirmed = not is_tbd

    home_score = extract_score_int(home_c) if (completed or state == "in") else None
    away_score = extract_score_int(away_c) if (completed or state == "in") else None

    barca_is_home = is_barca_team(home_team.get("id"), home_name)
    barca_is_away = is_barca_team(away_team.get("id"), away_name)

    result = None
    if completed and home_score is not None and away_score is not None and (barca_is_home or barca_is_away):
        gf = home_score if barca_is_home else away_score
        ga = away_score if barca_is_home else home_score
        result = "W" if gf > ga else ("D" if gf == ga else "L")

    venue_obj = c.get("venue") or {}
    venue = venue_obj.get("fullName") or venue_obj.get("shortName") or ""
    if not venue and barca_is_home:
        venue = "Spotify Camp Nou"

    round_label = ""
    notes = c.get("notes") or ev.get("notes") or []
    if notes and isinstance(notes, list):
        round_label = notes[0].get("headline") or ""
    if not round_label:
        week = (ev.get("week") or {}).get("number")
        if week and comp_key in ("laliga", "champions"):
            round_label = f"Jornada {week}"
        else:
            st_name = (ev.get("seasonType") or {}).get("name") or ""
            round_label = st_name if st_name else comp_name

    return {
        "id": f"espn-{comp_key}-{ev.get('id')}",
        "sport": "football",
        "comp": comp_key,
        "comp_name": comp_name,
        "round": round_label,
        "date": dt_madrid.strftime("%Y-%m-%d"),
        "time": dt_madrid.strftime("%H:%M") if hour_confirmed else "Por confirmar",
        "iso": dt_madrid.isoformat(),
        "hour_confirmed": hour_confirmed,
        "home": home_name,
        "away": away_name,
        "barca_is_home": barca_is_home,
        "is_barca": barca_is_home or barca_is_away,
        "venue": venue or "Estadio por confirmar",
        "status": "finished" if completed else ("live" if state == "in" else "scheduled"),
        "home_score": home_score,
        "away_score": away_score,
        "result": result,
        "possible": False,
    }


def fetch_football_schedule() -> tuple[list[dict[str, Any]], dict[str, str]]:
    matches_by_key: dict[str, dict[str, Any]] = {}
    source_status: dict[str, str] = {}

    def ingest_event(ev: dict[str, Any], comp_key: str, comp_name: str) -> bool:
        parsed = parse_espn_event(ev, comp_key, comp_name)
        if not parsed:
            return False
        if not ("2026-07-01" <= parsed["date"] <= "2027-07-15"):
            return False
        dedup_key = f"{parsed['date']}|{parsed['comp']}|{parsed['home'].lower()}|{parsed['away'].lower()}"
        existing = matches_by_key.get(dedup_key)
        if existing:
            if existing["status"] == "finished" and parsed["status"] != "finished":
                return False
            if existing["hour_confirmed"] and not parsed["hour_confirmed"] and parsed["status"] == existing["status"]:
                return False
        matches_by_key[dedup_key] = parsed
        return True

    # 1. Por competición: resultados pasados (/schedule) Y partidos futuros (/schedule?fixture=true)
    for comp_key, meta in ESPN_LEAGUES.items():
        slug = meta["slug"]
        past_count = 0
        future_count = 0

        for is_fixture in (False, True):
            suffix = "?fixture=true" if is_fixture else ""
            url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams/{ESPN_BARCA_ID}/schedule{suffix}"
            data = http_get_json(url)
            if not data:
                continue
            for ev in data.get("events") or []:
                if ingest_event(ev, comp_key, meta["name"]):
                    if is_fixture:
                        future_count += 1
                    else:
                        past_count += 1

        source_status[f"espn_{comp_key}"] = f"past:{past_count} future:{future_count}"

    # 2. Respaldo global de todas las competiciones del Barça (captura Copa/Supercopa si algún slug falla)
    global_added = 0
    for is_fixture in (False, True):
        suffix = "?fixture=true" if is_fixture else ""
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{ESPN_BARCA_ID}/schedule{suffix}"
        data = http_get_json(url)
        if not data:
            continue
        for ev in data.get("events") or []:
            detected = detect_comp_from_event(ev)
            if not detected:
                continue
            c_key, c_name = detected
            if ingest_event(ev, c_key, c_name):
                global_added += 1
    source_status["espn_all_backup"] = f"merged:{global_added}"

    matches = sorted(matches_by_key.values(), key=lambda m: (m["date"], m["iso"]))
    return matches, source_status


def fetch_espn_standings(slug: str) -> list[dict[str, Any]]:
    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{slug}/standings"
    data = http_get_json(url)
    if not data:
        return []

    children = data.get("children") or []
    entries: list[dict[str, Any]] = []
    if children:
        entries = ((children[0].get("standings") or {}).get("entries")) or []
    elif data.get("standings"):
        entries = (data["standings"].get("entries")) or []

    rows: list[dict[str, Any]] = []
    for idx, entry in enumerate(entries, start=1):
        team = entry.get("team") or {}
        name = normalize_barca_name(team.get("displayName") or team.get("shortDisplayName") or "")
        stats_map: dict[str, Any] = {}
        for st in entry.get("stats") or []:
            k = st.get("name") or st.get("abbreviation")
            if k:
                stats_map[k] = st.get("value")

        def get_int(*keys: str, default: int = 0) -> int:
            for k in keys:
                if k in stats_map and stats_map[k] is not None:
                    try:
                        return int(round(float(stats_map[k])))
                    except Exception:
                        pass
            return default

        rank = get_int("rank", default=idx)
        gp = get_int("gamesPlayed", "GP")
        wins = get_int("wins", "W")
        draws = get_int("ties", "draws", "D")
        losses = get_int("losses", "L")
        gf = get_int("pointsFor", "GF")
        ga = get_int("pointsAgainst", "GA")
        gd = get_int("pointDifferential", "GD", default=gf - ga)
        pts = get_int("points", "PTS")

        rows.append({
            "pos": rank,
            "team": name,
            "pj": gp,
            "g": wins,
            "e": draws,
            "p": losses,
            "gf": gf,
            "gc": ga,
            "dg": gd,
            "pts": pts,
            "is_barca": is_barca_team(team.get("id"), name),
        })

    rows.sort(key=lambda r: (r["pos"], -r["pts"], -r["dg"]))
    return rows


def to_matchday_item(parsed: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": parsed["id"],
        "date": parsed["date"],
        "time": parsed["time"],
        "iso": parsed["iso"],
        "home": parsed["home"],
        "away": parsed["away"],
        "status": parsed["status"],
        "home_score": parsed["home_score"],
        "away_score": parsed["away_score"],
        "is_barca": parsed["is_barca"],
        "round": parsed["round"],
    }


def fetch_next_matchday_for_comp(
    comp_key: str,
    meta: dict[str, Any],
    barca_matches: list[dict[str, Any]],
    today_str: str,
) -> dict[str, Any]:
    slug = meta["slug"]
    comp_barca = [m for m in barca_matches if m["comp"] == comp_key and not m.get("possible")]
    next_barca = next((m for m in comp_barca if m["date"] >= today_str and m["status"] != "finished"), None)

    if next_barca:
        anchor = datetime.strptime(next_barca["date"], "%Y-%m-%d")
        rnd = next_barca.get("round") or ""
        show_rnd = rnd and rnd.lower() not in (meta["name"].lower(), "regular season", "season")
        label = f"{meta['short']} · {rnd}" if show_rnd else meta["short"]
    else:
        anchor = datetime.strptime(today_str, "%Y-%m-%d")
        label = meta["short"]

    by_id: dict[str, dict[str, Any]] = {}

    def ingest_scoreboard(url: str) -> None:
        data = http_get_json(url)
        if not data:
            return
        for ev in data.get("events") or []:
            parsed = parse_espn_event(ev, comp_key, meta["name"])
            if parsed:
                by_id[parsed["id"]] = to_matchday_item(parsed)

    # 1. Rango de días alrededor del próximo partido del Barça (-2 a +3 días)
    start_dt = anchor - timedelta(days=2)
    end_dt = anchor + timedelta(days=3)
    dates_param = f"{start_dt.strftime('%Y%m%d')}-{end_dt.strftime('%Y%m%d')}"
    ingest_scoreboard(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={dates_param}&limit=100")

    # 2. Si el rango devuelve pocos partidos, consultar día a día
    if len(by_id) < 2:
        for delta in range(-2, 4):
            day_str = (anchor + timedelta(days=delta)).strftime("%Y%m%d")
            ingest_scoreboard(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day_str}")

    # 3. Respaldo final: scoreboard por defecto de ESPN (jornada activa/siguiente)
    if not by_id:
        ingest_scoreboard(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard")

    # 4. Si aun así está vacío pero conocemos el próximo partido del Barça, mostrar al menos ese cruce
    if not by_id and next_barca:
        by_id[next_barca["id"]] = to_matchday_item(next_barca)

    fixtures = list(by_id.values())

    if next_barca and next_barca.get("round") and next_barca["round"].startswith("Jornada"):
        same_round = [f for f in fixtures if f.get("round") == next_barca["round"]]
        if len(same_round) >= 2 and any(f["is_barca"] for f in same_round):
            fixtures = same_round

    fixtures.sort(key=lambda x: (x["date"], x["iso"]))
    return {
        "label": label,
        "comp": comp_key,
        "matches": fixtures,
    }


def fetch_euroleague_basket() -> tuple[list[dict[str, Any]], str]:
    matches: list[dict[str, Any]] = []

    url_v2 = f"https://api-live.euroleague.net/v2/competitions/E/seasons/{EUROLEAGUE_SEASON}/games?teamCode={EUROLEAGUE_TEAM}"
    data = http_get_json(url_v2)
    items = (data.get("data") if isinstance(data, dict) else data) or []
    if isinstance(items, list) and items:
        for g in items:
            dt_madrid = parse_iso_to_madrid(g.get("utcDate") or g.get("date") or "")
            if not dt_madrid:
                continue
            local = g.get("local") or {}
            road = g.get("road") or {}
            home_club = local.get("club") or {}
            away_club = road.get("club") or {}
            home_name = normalize_barca_name(home_club.get("name") or local.get("name") or "Local")
            away_name = normalize_barca_name(away_club.get("name") or road.get("name") or "Visitante")
            home_code = (home_club.get("code") or "").upper()
            barca_home = home_code == EUROLEAGUE_TEAM or is_barca_team(None, home_name)

            played = bool(g.get("played"))
            home_score = local.get("score") if played else None
            away_score = road.get("score") if played else None

            result = None
            if played and home_score is not None and away_score is not None:
                gf = home_score if barca_home else away_score
                ga = away_score if barca_home else home_score
                result = "W" if gf > ga else "L"

            round_num = g.get("round")
            round_name = g.get("roundName") or (f"Jornada {round_num}" if round_num else "Euroliga")
            venue = (g.get("venue") or {}).get("name") or ("Palau Blaugrana" if barca_home else "Pabellón por confirmar")

            matches.append({
                "id": f"el-{EUROLEAGUE_SEASON}-{g.get('gameCode', dt_madrid.strftime('%Y%m%d'))}",
                "sport": "basketball",
                "comp": "euroleague",
                "comp_name": "Euroliga",
                "round": str(round_name),
                "date": dt_madrid.strftime("%Y-%m-%d"),
                "time": dt_madrid.strftime("%H:%M"),
                "iso": dt_madrid.isoformat(),
                "hour_confirmed": True,
                "home": home_name,
                "away": away_name,
                "barca_is_home": barca_home,
                "is_barca": True,
                "venue": venue,
                "status": "finished" if played else "scheduled",
                "home_score": home_score,
                "away_score": away_score,
                "result": result,
                "possible": False,
            })
        return matches, f"ok v2 ({len(matches)})"

    url_v1 = f"https://api-live.euroleague.net/v1/schedules?seasonCode={EUROLEAGUE_SEASON}"
    xml_raw = http_get(url_v1)
    if xml_raw:
        try:
            root = ET.fromstring(xml_raw)
            for item in root.findall(".//item"):
                hc = (item.findtext("homecode") or "").strip().upper()
                ac = (item.findtext("awaycode") or "").strip().upper()
                if EUROLEAGUE_TEAM not in (hc, ac):
                    continue
                d_txt = (item.findtext("date") or "").strip()
                t_txt = (item.findtext("startime") or "20:30").strip()
                dt_madrid = None
                for fmt in ("%b %d, %Y %H:%M", "%d %b %Y %H:%M", "%Y-%m-%d %H:%M"):
                    try:
                        dt_madrid = datetime.strptime(f"{d_txt} {t_txt}", fmt).replace(tzinfo=MADRID_TZ)
                        break
                    except ValueError:
                        continue
                if not dt_madrid:
                    continue
                home_name = normalize_barca_name(item.findtext("hometeam") or "Local")
                away_name = normalize_barca_name(item.findtext("awayteam") or "Visitante")
                barca_home = hc == EUROLEAGUE_TEAM
                played = (item.findtext("played") or "").lower() == "true"
                hs_txt = item.findtext("homescore")
                as_txt = item.findtext("awayscore")
                home_score = int(hs_txt) if played and hs_txt and hs_txt.isdigit() else None
                away_score = int(as_txt) if played and as_txt and as_txt.isdigit() else None
                result = None
                if played and home_score is not None and away_score is not None:
                    gf = home_score if barca_home else away_score
                    ga = away_score if barca_home else home_score
                    result = "W" if gf > ga else "L"
                matches.append({
                    "id": f"el-xml-{item.findtext('gamecode', dt_madrid.strftime('%Y%m%d'))}",
                    "sport": "basketball",
                    "comp": "euroleague",
                    "comp_name": "Euroliga",
                    "round": item.findtext("round") or "Euroliga",
                    "date": dt_madrid.strftime("%Y-%m-%d"),
                    "time": dt_madrid.strftime("%H:%M"),
                    "iso": dt_madrid.isoformat(),
                    "hour_confirmed": True,
                    "home": home_name,
                    "away": away_name,
                    "barca_is_home": barca_home,
                    "is_barca": True,
                    "venue": item.findtext("arena") or ("Palau Blaugrana" if barca_home else "Pabellón por confirmar"),
                    "status": "finished" if played else "scheduled",
                    "home_score": home_score,
                    "away_score": away_score,
                    "result": result,
                    "possible": False,
                })
            return matches, f"ok v1-xml ({len(matches)})"
        except Exception as exc:
            print(f"[WARN] Error parseando XML EuroLeague: {exc}", file=sys.stderr)

    return [], "error"


def fetch_acb_thesportsdb() -> tuple[list[dict[str, Any]], str]:
    url = "https://www.thesportsdb.com/api/v1/json/3/eventsseason.php?id=4408&s=2026-2027"
    data = http_get_json(url)
    events = (data or {}).get("events") or []
    matches: list[dict[str, Any]] = []

    for ev in events:
        home_raw = ev.get("strHomeTeam") or ""
        away_raw = ev.get("strAwayTeam") or ""
        if not (is_barca_team(None, home_raw) or is_barca_team(None, away_raw)):
            continue

        ts = ev.get("strTimestamp")
        dt_madrid = parse_iso_to_madrid(ts) if ts else None
        if not dt_madrid:
            d = ev.get("dateEvent")
            t = (ev.get("strTime") or "18:30:00")[:5]
            if not d:
                continue
            try:
                dt_madrid = datetime.strptime(f"{d} {t}", "%Y-%m-%d %H:%M").replace(tzinfo=UTC_TZ).astimezone(MADRID_TZ)
            except ValueError:
                continue

        home_name = normalize_barca_name(home_raw)
        away_name = normalize_barca_name(away_raw)
        barca_home = is_barca_team(None, home_name)

        hs = ev.get("intHomeScore")
        aws = ev.get("intAwayScore")
        played = hs is not None and aws is not None and str(hs).isdigit() and str(aws).isdigit()
        home_score = int(hs) if played else None
        away_score = int(aws) if played else None
        result = None
        if played and home_score is not None and away_score is not None:
            gf = home_score if barca_home else away_score
            ga = away_score if barca_home else home_score
            result = "W" if gf > ga else "L"

        round_num = ev.get("intRound")
        hour_confirmed = not (dt_madrid.hour == 0 and dt_madrid.minute == 0)

        matches.append({
            "id": f"acb-{ev.get('idEvent', dt_madrid.strftime('%Y%m%d'))}",
            "sport": "basketball",
            "comp": "acb",
            "comp_name": "Liga Endesa ACB",
            "round": f"Jornada {round_num}" if round_num else "Liga Endesa",
            "date": dt_madrid.strftime("%Y-%m-%d"),
            "time": dt_madrid.strftime("%H:%M") if hour_confirmed else "Por confirmar",
            "iso": dt_madrid.isoformat(),
            "hour_confirmed": hour_confirmed,
            "home": home_name,
            "away": away_name,
            "barca_is_home": barca_home,
            "is_barca": True,
            "venue": ev.get("strVenue") or ("Palau Blaugrana" if barca_home else "Pabellón por confirmar"),
            "status": "finished" if played else "scheduled",
            "home_score": home_score,
            "away_score": away_score,
            "result": result,
            "possible": False,
        })

    return matches, f"ok ({len(matches)})" if data else "error"


def parse_ics_basket(ics_url: str) -> tuple[list[dict[str, Any]], str]:
    raw = http_get(ics_url)
    if not raw:
        return [], "error"

    unfolded = re.sub(r"\r?\n[ \t]", "", raw)
    blocks = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", unfolded, flags=re.DOTALL)
    matches: list[dict[str, Any]] = []

    for idx, blk in enumerate(blocks):
        fields: dict[str, str] = {}
        for line in blk.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            base_k = k.split(";")[0].strip().upper()
            fields[base_k] = v.strip()

        summary = fields.get("SUMMARY", "").replace("\\,", ",").replace("\\n", " ")
        dtstart = fields.get("DTSTART", "")
        if not summary or not dtstart:
            continue

        dt_madrid = None
        if dtstart.endswith("Z"):
            try:
                dt_madrid = datetime.strptime(dtstart, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC_TZ).astimezone(MADRID_TZ)
            except ValueError:
                pass
        elif "T" in dtstart:
            try:
                dt_madrid = datetime.strptime(dtstart[:15], "%Y%m%dT%H%M%S").replace(tzinfo=MADRID_TZ)
            except ValueError:
                pass
        else:
            try:
                dt_madrid = datetime.strptime(dtstart[:8], "%Y%m%d").replace(tzinfo=MADRID_TZ)
            except ValueError:
                pass

        if not dt_madrid or not ("2026-07-01" <= dt_madrid.strftime("%Y-%m-%d") <= "2027-07-15"):
            continue

        parts = re.split(r"\s+(?:vs\.?|v\.?|-)\s+", summary, maxsplit=1, flags=re.IGNORECASE)
        if len(parts) == 2:
            home_name, away_name = normalize_barca_name(parts[0]), normalize_barca_name(parts[1])
        else:
            home_name, away_name = summary, ""

        low_sum = (summary + " " + fields.get("DESCRIPTION", "")).lower()
        if "euroleague" in low_sum or "euroliga" in low_sum:
            comp, comp_name = "euroleague", "Euroliga"
        elif "copa" in low_sum:
            comp, comp_name = "copa_acb", "Copa del Rey ACB"
        else:
            comp, comp_name = "acb", "Liga Endesa ACB"

        matches.append({
            "id": f"ics-basket-{idx}-{dt_madrid.strftime('%Y%m%d')}",
            "sport": "basketball",
            "comp": comp,
            "comp_name": comp_name,
            "round": comp_name,
            "date": dt_madrid.strftime("%Y-%m-%d"),
            "time": dt_madrid.strftime("%H:%M") if "T" in dtstart else "Por confirmar",
            "iso": dt_madrid.isoformat(),
            "hour_confirmed": "T" in dtstart,
            "home": home_name,
            "away": away_name or "Rival por confirmar",
            "barca_is_home": is_barca_team(None, home_name),
            "is_barca": True,
            "venue": fields.get("LOCATION", "").replace("\\,", ",") or "Pabellón por confirmar",
            "status": "scheduled",
            "home_score": None,
            "away_score": None,
            "result": None,
            "possible": False,
        })

    return matches, f"ok ({len(matches)})"


def merge_possible_knockouts(
    confirmed: list[dict[str, Any]],
    possibles: list[dict[str, Any]],
    sport: str,
    today_str: str,
) -> list[dict[str, Any]]:
    result = list(confirmed)
    confirmed_dates_by_comp: dict[str, list[datetime]] = {}
    for m in confirmed:
        try:
            d = datetime.strptime(m["date"], "%Y-%m-%d")
        except ValueError:
            continue
        confirmed_dates_by_comp.setdefault(m["comp"], []).append(d)

    for idx, p in enumerate(possibles):
        if p["date"] < today_str:
            continue
        p_dt = datetime.strptime(p["date"], "%Y-%m-%d")
        existing = confirmed_dates_by_comp.get(p["comp"], [])
        if any(abs((p_dt - ex).days) <= 2 for ex in existing):
            continue

        result.append({
            "id": f"possible-{sport}-{p['comp']}-{idx}",
            "sport": sport,
            "comp": p["comp"],
            "comp_name": p["comp_name"],
            "round": p["round"],
            "date": p["date"],
            "time": "Por confirmar",
            "iso": f"{p['date']}T21:00:00+01:00",
            "hour_confirmed": False,
            "home": "FC Barcelona (Posible)",
            "away": "Rival por determinar",
            "barca_is_home": True,
            "is_barca": True,
            "venue": "Sede / Estadio por confirmar",
            "status": "possible",
            "home_score": None,
            "away_score": None,
            "result": None,
            "possible": True,
            "note": p.get("note", ""),
        })

    result.sort(key=lambda m: (m["date"], m["iso"]))
    return result


def main() -> int:
    now_madrid = datetime.now(MADRID_TZ)
    today_str = now_madrid.strftime("%Y-%m-%d")
    prev = load_previous_data()

    print(f"[INFO] Actualizando datos FC Barcelona {SEASON_LABEL} ({now_madrid.isoformat()})...")

    fb_confirmed, sources = fetch_football_schedule()
    if not fb_confirmed and prev.get("football_matches"):
        print("[WARN] Sin datos nuevos de fútbol; manteniendo caché anterior.", file=sys.stderr)
        fb_confirmed = [m for m in prev["football_matches"] if not m.get("possible")]

    football_matches = merge_possible_knockouts(
        fb_confirmed, POSSIBLE_FOOTBALL_KNOCKOUTS, "football", today_str
    )

    standings_laliga = fetch_espn_standings(ESPN_LEAGUES["laliga"]["slug"])
    standings_ucl = fetch_espn_standings(ESPN_LEAGUES["champions"]["slug"])
    sources["standings_laliga"] = f"ok ({len(standings_laliga)})" if standings_laliga else "fallback"
    sources["standings_champions"] = f"ok ({len(standings_ucl)})" if standings_ucl else "fallback"

    if not standings_laliga:
        standings_laliga = (prev.get("standings") or {}).get("laliga") or []
    if not standings_ucl:
        standings_ucl = (prev.get("standings") or {}).get("champions") or []

    next_matchday: dict[str, Any] = {}
    for comp_key, meta in ESPN_LEAGUES.items():
        md = fetch_next_matchday_for_comp(comp_key, meta, fb_confirmed, today_str)
        if not md["matches"] and (prev.get("next_matchday") or {}).get(comp_key, {}).get("matches"):
            md = prev["next_matchday"][comp_key]
        next_matchday[comp_key] = md
        sources[f"matchday_{comp_key}"] = f"ok ({len(md['matches'])})"

    basket_map: dict[str, dict[str, Any]] = {}

    el_matches, el_status = fetch_euroleague_basket()
    sources["euroleague_basket"] = el_status
    for m in el_matches:
        basket_map[f"{m['date']}|{m['comp']}"] = m

    acb_matches, acb_status = fetch_acb_thesportsdb()
    sources["acb_basket"] = acb_status
    for m in acb_matches:
        basket_map[f"{m['date']}|{m['comp']}"] = m

    ics_url = os.environ.get("BASKET_ICS_URL", "").strip()
    if ics_url:
        ics_matches, ics_status = parse_ics_basket(ics_url)
        sources["basket_ics"] = ics_status
        for m in ics_matches:
            key = f"{m['date']}|{m['comp']}"
            if key not in basket_map:
                basket_map[key] = m

    basket_confirmed = sorted(basket_map.values(), key=lambda m: (m["date"], m["iso"]))
    if not basket_confirmed and prev.get("basketball_matches"):
        basket_confirmed = [m for m in prev["basketball_matches"] if not m.get("possible")]

    basketball_matches = merge_possible_knockouts(
        basket_confirmed, POSSIBLE_BASKET_KNOCKOUTS, "basketball", today_str
    )

    output = {
        "season": SEASON_LABEL,
        "updated_at": now_madrid.isoformat(),
        "updated_human": now_madrid.strftime("%d/%m/%Y %H:%M CET"),
        "status": "ok",
        "sources": sources,
        "football_matches": football_matches,
        "basketball_matches": basketball_matches,
        "standings": {
            "laliga": standings_laliga,
            "champions": standings_ucl,
        },
        "next_matchday": next_matchday,
    }

    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Guardado {DATA_FILE} | Fútbol: {len(football_matches)} | Basket: {len(basketball_matches)}")
    print(f"[INFO] Fuentes: {json.dumps(sources, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
