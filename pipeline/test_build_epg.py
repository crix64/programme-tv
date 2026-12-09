"""Tests du pipeline : python3 -m unittest -v test_build_epg.py"""
import gzip
import io
import json
import os
import tempfile
import unittest
import zipfile
from datetime import datetime, date
from zoneinfo import ZoneInfo

import build_epg as b

TZ = ZoneInfo("Europe/Paris")


def ts(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=TZ).timestamp())


def xt(t):
    return datetime.fromtimestamp(t, TZ).strftime("%Y%m%d%H%M%S %z")


def prog(ch, start, stop, title, extra=""):
    return f'<programme start="{xt(start)}" stop="{xt(stop)}" channel="{ch}"><title>{title}</title>{extra}</programme>'


def make_xml():
    D = (2026, 12, 9)
    parts = ['<?xml version="1.0" encoding="UTF-8"?><tv>',
             '<channel id="TF1.fr"><display-name>TF1</display-name><icon src="http://x/tf1.png"/></channel>',
             '<channel id="CanalPlusCinema.fr"><display-name>Canal+ Cinéma</display-name></channel>',
             '<channel id="Inconnue.fr"><display-name>Chaîne Inconnue</display-name></channel>',
             '<channel id="LCI.fr"><display-name>LCI</display-name></channel>']
    # TF1 : JT 20h-20h40, météo 20h40-20h50 (court), film 21h10-22h55, pub 22h55-23h00, doc 23h00-0h30
    parts += [
        prog("TF1.fr", ts(*D, 20, 0), ts(*D, 20, 40), "Journal"),
        prog("TF1.fr", ts(*D, 20, 40), ts(*D, 20, 50), "Météo"),
        prog("TF1.fr", ts(*D, 20, 50), ts(*D, 21, 10), "C'est Canteloup"),
        prog("TF1.fr", ts(*D, 21, 10), ts(*D, 22, 55), "Le Film",
             '<sub-title>Suite</sub-title><desc lang="fr">Un très bon film.</desc>'
             '<category lang="fr">Film</category><category lang="fr">Policier</category>'
             '<icon src="http://x/film.jpg"/><episode-num system="xmltv_ns">1.4.</episode-num>'
             '<rating system="CSA"><value>-12</value></rating><date>2021</date>'
             '<credits><director>Jean R</director><actor>A</actor><actor>B</actor></credits>'),
        prog("TF1.fr", ts(*D, 22, 55), ts(*D, 23, 0), "Pub"),
        prog("TF1.fr", ts(*D, 23, 0), ts(2026, 12, 10, 0, 30), "Le Doc"),
        # doublon de début : ignoré
        prog("TF1.fr", ts(*D, 23, 0), ts(2026, 12, 10, 0, 30), "Le Doc bis"),
    ]
    # Canal+ Cinéma : un long film 20h00-22h30 qui couvre 21h, puis rien jusqu'à un film 22h30-0h20
    parts += [
        prog("CanalPlusCinema.fr", ts(*D, 20, 0), ts(*D, 22, 30), "Long film"),
        prog("CanalPlusCinema.fr", ts(*D, 22, 30), ts(2026, 12, 10, 0, 20), "Film 2",
             '<episode-num system="onscreen">S2 E5</episode-num>'),
        # hors fenêtre (5 jours plus tard)
        prog("CanalPlusCinema.fr", ts(2026, 12, 15, 20, 0), ts(2026, 12, 15, 22, 0), "Trop tard"),
    ]
    parts += [prog("Inconnue.fr", ts(*D, 21, 0), ts(*D, 22, 0), "Rien")]
    parts.append("</tv>")
    return "".join(parts).encode("utf-8")


CHANNELS = [("TF1", ["tf1"]), ("Canal+ Cinéma(s)", ["canalpluscinemas", "canalpluscinema"]),
            ("France 2", ["france2"]), ("LCI", ["lci"])]
NOW = ts(2026, 12, 9, 18, 0)


class TestUtils(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(b.normalize("Canal+ Cinéma(s)"), "canalpluscinemas")
        self.assertEqual(b.normalize("L'Équipe"), "lequipe")
        self.assertEqual(b.normalize("Science & Vie TV"), "scienceetvietv")

    def test_parse_time(self):
        self.assertEqual(b.parse_time("20261209210000 +0100"), ts(2026, 12, 9, 21, 0))
        self.assertEqual(b.parse_time("20260709210000 +0200"), ts(2026, 7, 9, 21, 0))
        self.assertEqual(b.parse_time("20261209210000"), ts(2026, 12, 9, 21, 0))
        self.assertIsNone(b.parse_time(""))
        self.assertIsNone(b.parse_time("n'importe quoi"))

    def test_channel_list_file(self):
        lst = b.load_channel_list(os.path.join(os.path.dirname(__file__), "channels.txt"))
        names = [n for n, _ in lst]
        self.assertEqual(names[0], "TF1")
        self.assertEqual(len(names), len(set(b.normalize(n) for n in names)))  # pas de doublon (LCI)
        self.assertGreater(len(names), 100)


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.data, self.report = b.build(io.BytesIO(make_xml()), CHANNELS, NOW)
        self.ch = {c["id"]: c for c in self.data["channels"]}

    def test_channels_order_and_filter(self):
        self.assertEqual([c["name"] for c in self.data["channels"]], ["TF1", "Canal+ Cinéma(s)"])
        self.assertIn("France 2", self.report)   # signalée absente
        self.assertIn("LCI", self.report)        # chaîne sans programme -> absente
        self.assertIn("Inconnue.fr", self.report)
        self.assertEqual(self.ch["tf1"]["logo"], "http://x/tf1.png")

    def test_window_and_dedup(self):
        titles = [p["t"] for p in self.ch["canalpluscinemas"]["programs"]]
        self.assertNotIn("Trop tard", titles)
        tf1 = [p["t"] for p in self.ch["tf1"]["programs"]]
        self.assertNotIn("Le Doc bis", tf1)

    def test_details(self):
        film = next(p for p in self.ch["tf1"]["programs"] if p["t"] == "Le Film")
        self.assertEqual(film["st"], "Suite")
        self.assertEqual(film["c"], "Film")
        self.assertEqual(film["c2"], "Policier")
        self.assertEqual(film["ep"], "S2 E5")
        self.assertEqual(film["r"], "-12")
        self.assertEqual(film["y"], "2021")
        self.assertEqual(film["dir"], "Jean R")
        self.assertEqual(film["act"], "A, B")
        self.assertEqual(film["i"], "http://x/film.jpg")
        f2 = next(p for p in self.ch["canalpluscinemas"]["programs"] if p["t"] == "Film 2")
        self.assertEqual(f2["ep"], "S2 E5")

    def test_evenings(self):
        ev = self.data["evenings"]["2026-12-09"]
        tf1 = self.ch["tf1"]["programs"]
        self.assertEqual(tf1[ev["tf1"][0]]["t"], "Le Film")         # saute Météo et Canteloup (trop courts)
        self.assertEqual(tf1[ev["tf1"][1]]["t"], "Le Doc")          # saute la pub
        cc = self.ch["canalpluscinemas"]["programs"]
        self.assertEqual(cc[ev["canalpluscinemas"][0]]["t"], "Long film")  # couvre 21h
        self.assertEqual(cc[ev["canalpluscinemas"][1]]["t"], "Film 2")
        self.assertIn("2026-12-10", self.data["evenings"])

    def test_after_midnight_uses_previous_evening(self):
        data, _ = b.build(io.BytesIO(make_xml()), CHANNELS, ts(2026, 12, 10, 1, 0))
        self.assertIn("2026-12-09", data["evenings"])

    def test_empty_guide(self):
        data, _ = b.build(io.BytesIO(b"<tv></tv>"), CHANNELS, NOW)
        self.assertEqual(data["channels"], [])


class TestEvening(unittest.TestCase):
    D = date(2026, 12, 9)

    def p(self, h1, m1, h2, m2, t, d2=9):
        return {"s": ts(2026, 12, 9, h1, m1), "e": ts(2026, 12, d2, h2, m2), "t": t}

    def test_nothing(self):
        self.assertEqual(b.evening_indexes([], self.D), [-1, -1])

    def test_short_prime_then_second_after_2220(self):
        progs = [self.p(21, 0, 21, 30, "Série 1"), self.p(21, 30, 22, 0, "Série 2"),
                 self.p(22, 0, 22, 30, "Série 3"), self.p(22, 30, 23, 0, "Série 4")]
        self.assertEqual(b.evening_indexes(progs, self.D), [0, 3])

    def test_short_programs_only(self):
        progs = [self.p(20, 50, 21, 15, "Dessin animé 1"), self.p(21, 15, 21, 40, "Dessin animé 2")]
        self.assertEqual(b.evening_indexes(progs, self.D)[0], 0)

    def test_fallback_covering_2245(self):
        progs = [self.p(21, 0, 22, 0, "A"), self.p(22, 0, 23, 30, "B")]
        self.assertEqual(b.evening_indexes(progs, self.D), [0, 1])

    def test_ends_slightly_after_2220(self):
        # le programme de 22h19 compte (tolérance de 2 min sur la fin du prime)
        progs = [self.p(21, 0, 22, 20, "A"), self.p(22, 19, 23, 30, "B")]
        self.assertEqual(b.evening_indexes(progs, self.D), [0, 1])


class TestSources(unittest.TestCase):
    def test_zip_gz_xml(self):
        raw = make_xml()
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as z:
            z.writestr("xmltv_fr.xml", raw)
        for blob in (raw, gzip.compress(raw), zbuf.getvalue()):
            with tempfile.NamedTemporaryFile(delete=False) as f:
                f.write(blob)
            try:
                self.assertEqual(b.open_source(f.name, []).read(), raw)
            finally:
                os.unlink(f.name)

    def test_no_source(self):
        with self.assertRaises(RuntimeError):
            b.open_source(None, ["http://127.0.0.1:9/rien.zip"])

    def test_main_writes_files_and_min_channels(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "g.xml")
            open(src, "wb").write(make_xml())
            out = os.path.join(d, "docs")
            self.assertEqual(b.main(["--input", src, "--out", out, "--now", str(NOW), "--min-channels", "2"]), 0)
            data = json.load(open(os.path.join(out, "epg.json"), encoding="utf-8"))
            self.assertEqual(len(data["channels"]), 2)
            self.assertTrue(os.path.exists(os.path.join(out, "rapport.txt")))
            self.assertEqual(b.main(["--input", src, "--out", out, "--now", str(NOW), "--min-channels", "50"]), 1)


if __name__ == "__main__":
    unittest.main()
