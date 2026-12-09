#!/usr/bin/env python3
"""Construit docs/epg.json pour l'app Programme TV.

1. Télécharge le guide XMLTV (xmltvfr.fr par défaut) ou lit un fichier local.
2. Garde uniquement les chaînes de channels.txt (bouquet Canal+), dans cet ordre.
3. Garde les programmes de maintenant -3 h à +48 h.
4. Calcule, pour aujourd'hui et demain, le programme « Ce soir » et « 2e partie ».

Usage :
    python3 build_epg.py                      # télécharge la source
    python3 build_epg.py --input guide.xml    # fichier local (.xml, .zip ou .gz)
"""
from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, date
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Paris")
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_URLS = [
    "https://xmltvfr.fr/xmltv/xmltv_fr.zip",
    "https://xmltvfr.fr/xmltv/xmltv.zip",
    "https://xmltvfr.fr/xmltv/xmltv_fr.xml.gz",
]
MIN_DURATION = 15 * 60          # un « vrai » programme dure au moins 15 min
PRIME_MIN = 40 * 60             # un programme de soirée dure en général au moins 40 min
DESC_MAX = 700                  # longueur max du résumé (taille du JSON)


# ---------------------------------------------------------------- utilitaires
def normalize(name: str) -> str:
    """'Canal+ Cinéma(s)' -> 'canalpluscinemas'."""
    s = name.replace("+", "plus").replace("&", "et")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def parse_time(value: str) -> int | None:
    """'20261209210000 +0100' -> timestamp UTC (secondes)."""
    if not value:
        return None
    value = value.strip()
    m = re.match(r"^(\d{12,14})\s*([+-]\d{4})?$", value)
    if not m:
        return None
    digits, offset = m.groups()
    digits = digits.ljust(14, "0")
    dt = datetime.strptime(digits, "%Y%m%d%H%M%S")
    if offset:
        sign = 1 if offset[0] == "+" else -1
        delta = timedelta(hours=int(offset[1:3]), minutes=int(offset[3:5]))
        return int((dt - sign * delta).replace(tzinfo=ZoneInfo("UTC")).timestamp())
    return int(dt.replace(tzinfo=TZ).timestamp())


def load_channel_list(path: str) -> list[tuple[str, list[str]]]:
    """Retourne [(nom affiché, [clés normalisées]), ...] sans doublons."""
    result, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            names = [n.strip() for n in line.split("|") if n.strip()]
            display = names[0]
            if normalize(display) in seen:
                continue
            seen.add(normalize(display))
            keys = []
            for n in names:
                k = normalize(n)
                if k and k not in keys:
                    keys.append(k)
            result.append((display, keys))
    return result


def open_source(input_path: str | None, urls: list[str]) -> io.BufferedIOBase:
    """Ouvre la source XMLTV (zip, gz ou xml brut) et renvoie un flux XML."""
    if input_path:
        with open(input_path, "rb") as f:
            data = f.read()
    else:
        data, errors = None, []
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "ProgrammeTV/1.0"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                print(f"Source : {url} ({len(data) // 1024} Ko)")
                break
            except Exception as e:  # noqa: BLE001
                errors.append(f"{url} : {e}")
        if data is None:
            raise RuntimeError("Aucune source accessible :\n" + "\n".join(errors))

    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        xml_names = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not xml_names:
            raise RuntimeError("Le zip ne contient aucun fichier .xml")
        biggest = max(xml_names, key=lambda n: z.getinfo(n).file_size)
        return io.BytesIO(z.read(biggest))
    if data[:2] == b"\x1f\x8b":
        return io.BytesIO(gzip.decompress(data))
    return io.BytesIO(data)


def text_of(elem: ET.Element, tag: str) -> str | None:
    child = elem.find(tag)
    if child is not None and child.text and child.text.strip():
        return child.text.strip()
    return None


def program_to_dict(p: ET.Element, start: int, stop: int) -> dict:
    out: dict = {"s": start, "e": stop, "t": text_of(p, "title") or "Programme"}
    st = text_of(p, "sub-title")
    if st and st != out["t"]:
        out["st"] = st
    desc = text_of(p, "desc")
    if desc:
        out["d"] = desc if len(desc) <= DESC_MAX else desc[: DESC_MAX - 1].rstrip() + "…"
    cats = [c.text.strip() for c in p.findall("category") if c.text and c.text.strip()]
    if cats:
        out["c"] = cats[0]
        if len(cats) > 1 and cats[1].lower() != cats[0].lower():
            out["c2"] = cats[1]
    icon = p.find("icon")
    if icon is not None and icon.get("src"):
        out["i"] = icon.get("src")
    for ep in p.findall("episode-num"):
        if ep.get("system") == "onscreen" and ep.text:
            out["ep"] = ep.text.strip()
            break
    else:
        ep = p.find("episode-num[@system='xmltv_ns']")
        if ep is not None and ep.text:
            parts = ep.text.strip().split(".")
            try:
                season = int(parts[0].split("/")[0]) + 1 if parts[0].strip() else None
                episode = int(parts[1].split("/")[0]) + 1 if len(parts) > 1 and parts[1].strip() else None
                if season and episode:
                    out["ep"] = f"S{season} E{episode}"
                elif episode:
                    out["ep"] = f"E{episode}"
            except ValueError:
                pass
    rating = p.find("rating/value")
    if rating is not None and rating.text:
        out["r"] = rating.text.strip()
    year = text_of(p, "date")
    if year:
        out["y"] = year[:4]
    credits = p.find("credits")
    if credits is not None:
        directors = [d.text.strip() for d in credits.findall("director") if d.text]
        actors = [a.text.strip() for a in credits.findall("actor") if a.text]
        if directors:
            out["dir"] = ", ".join(directors[:2])
        if actors:
            out["act"] = ", ".join(actors[:6])
    star = p.find("star-rating/value")
    if star is not None and star.text:
        out["n"] = star.text.strip()
    return out


# ---------------------------------------------------------------- soirée
def _at(day: date, hour: int, minute: int) -> int:
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ).timestamp())


def _covering(programs: list[dict], ts: int, exclude: int = -1) -> int:
    for i, p in enumerate(programs):
        if i != exclude and p["s"] <= ts < p["e"]:
            return i
    return -1


def evening_indexes(programs: list[dict], day: date) -> list[int]:
    """[index « Ce soir », index « 2e partie »] pour une chaîne et un jour (-1 si rien).

    Ce soir   : premier programme d'au moins 40 min qui commence entre 20h35 et 21h45,
                sinon d'au moins 15 min, sinon celui qui passe à 21h00.
    2e partie : premier programme d'au moins 15 min qui commence après la fin du
                programme de soirée (et pas avant 22h20), avant 0h30 ;
                sinon celui qui passe à 22h45.
    """
    long_enough = lambda p: p["e"] - p["s"] >= MIN_DURATION  # noqa: E731
    lo, hi = _at(day, 20, 35), _at(day, 21, 45)
    in_window = [i for i, p in enumerate(programs) if lo <= p["s"] <= hi]
    # d'abord un vrai programme de soirée (>= 40 min), ex. le film après « C'est Canteloup »
    prime = next((i for i in in_window if programs[i]["e"] - programs[i]["s"] >= PRIME_MIN), -1)
    if prime == -1:
        prime = next((i for i in in_window if long_enough(programs[i])), -1)
    if prime == -1:
        prime = _covering(programs, _at(day, 21, 0))

    threshold = _at(day, 22, 20)
    if prime != -1:
        threshold = max(threshold, programs[prime]["e"] - 120)
    limit = _at(day + timedelta(days=1), 0, 30)
    second = next((i for i, p in enumerate(programs)
                   if i != prime and threshold <= p["s"] <= limit and long_enough(p)), -1)
    if second == -1:
        second = _covering(programs, _at(day, 22, 45), exclude=prime)
    return [prime, second]


# ---------------------------------------------------------------- principal
def build(stream, channel_list, now: int) -> tuple[dict, str]:
    window_start, window_end = now - 3 * 3600, now + 48 * 3600

    key_to_rank: dict[str, int] = {}
    for rank, (_, keys) in enumerate(channel_list):
        for k in keys:
            key_to_rank.setdefault(k, rank)

    source_channels: dict[str, dict] = {}   # id source -> {name, logo}
    rank_to_source: dict[int, str] = {}
    programs: dict[str, list[dict]] = {}
    kept_ids: set[str] = set()

    for _, elem in ET.iterparse(stream, events=("end",)):
        if elem.tag == "channel":
            cid = elem.get("id")
            names = [d.text.strip() for d in elem.findall("display-name") if d.text]
            icon = elem.find("icon")
            source_channels[cid] = {"names": names, "logo": icon.get("src") if icon is not None else None}
            for n in names + [cid.split(".")[0]]:
                rank = key_to_rank.get(normalize(n))
                if rank is not None and rank not in rank_to_source:
                    rank_to_source[rank] = cid
                    kept_ids.add(cid)
                    break
            elem.clear()
        elif elem.tag == "programme":
            cid = elem.get("channel")
            if cid in kept_ids:
                start, stop = parse_time(elem.get("start")), parse_time(elem.get("stop"))
                if start and stop and stop > start and stop > window_start and start < window_end:
                    programs.setdefault(cid, []).append(program_to_dict(elem, start, stop))
            elem.clear()

    today = datetime.fromtimestamp(now, TZ).date()
    if datetime.fromtimestamp(now, TZ).hour < 5:      # après minuit : la soirée d'hier
        today -= timedelta(days=1)
    days = [today, today + timedelta(days=1)]

    channels_out, evenings = [], {d.isoformat(): {} for d in days}
    report = ["Chaînes trouvées :"]
    missing = []
    for rank, (display, _) in enumerate(channel_list):
        cid = rank_to_source.get(rank)
        progs = sorted(programs.get(cid, []), key=lambda p: p["s"]) if cid else []
        # supprime les doublons de début
        dedup = []
        for p in progs:
            if dedup and p["s"] == dedup[-1]["s"]:
                continue
            dedup.append(p)
        if not dedup:
            missing.append(display)
            continue
        out_id = normalize(display)
        channels_out.append({
            "id": out_id,
            "name": display,
            "logo": source_channels[cid]["logo"],
            "programs": dedup,
        })
        for d in days:
            evenings[d.isoformat()][out_id] = evening_indexes(dedup, d)
        report.append(f"  {display}  <-  {cid} ({len(dedup)} programmes)")

    report.append(f"\nChaînes de la liste absentes de la source ({len(missing)}) :")
    report += [f"  {m}" for m in missing]
    unused = [f"  {cid} : {' / '.join(c['names'])}" for cid, c in sorted(source_channels.items())
              if cid not in kept_ids]
    report.append(f"\nChaînes de la source non utilisées ({len(unused)}) — à ajouter dans channels.txt si besoin :")
    report += unused

    data = {"generated": now, "tz": "Europe/Paris", "channels": channels_out, "evenings": evenings}
    return data, "\n".join(report) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="fichier XMLTV local (.xml, .zip, .gz)")
    ap.add_argument("--channels", default=os.path.join(HERE, "channels.txt"))
    ap.add_argument("--out", default=os.path.join(HERE, "..", "docs"))
    ap.add_argument("--now", type=int, help="horodatage de référence (tests)")
    ap.add_argument("--min-channels", type=int, default=5,
                    help="échoue si moins de chaînes trouvées (évite de publier un guide vide)")
    args = ap.parse_args(argv)

    urls = os.environ.get("EPG_URLS", "").split() or DEFAULT_URLS
    channel_list = load_channel_list(args.channels)
    stream = open_source(args.input, urls)
    data, report = build(stream, channel_list, args.now or int(time.time()))

    n = len(data["channels"])
    print(f"{n} chaînes, {sum(len(c['programs']) for c in data['channels'])} programmes")
    if n < args.min_channels:
        print(report)
        print(f"ERREUR : seulement {n} chaînes trouvées (< {args.min_channels}).", file=sys.stderr)
        return 1

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "epg.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(args.out, "rapport.txt"), "w", encoding="utf-8") as f:
        f.write(report)
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8") as f:
        f.write("<!doctype html><meta charset=utf-8><title>Programme TV</title>"
                "<p>Données du guide : <a href=epg.json>epg.json</a> · <a href=rapport.txt>rapport</a></p>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
