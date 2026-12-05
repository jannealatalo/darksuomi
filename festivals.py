#!/usr/bin/env python3
"""
Festivals across Finland for darksuomi.fi/festivals (frontend/data/festivals.json).

Every festival is one entry in FESTIVALS below: its name, place, links and
how to read its dates and line-up. Two kinds:

  - Festivals that already have their own scraper (Tuska, Hellsinki Metal
    Festival, Ankea, Teurastamo, Flow, Ruisrock): their festival-day gigs are
    read back from the city's events.json ("from_store"), so the page shows
    exactly what the gig list has.
  - The rest are read from their own sites here: the dates from a page
    (the latest "29.-31.7.2027" style range on it) or fixed in the entry, and
    the line-up with a CSS selector, per day where the site gives days. A
    festival in one of darksuomi's cities ("store") also gets its festival
    days into that city's gig list, like the festivals with their own scraper.
    A site that doesn't list acts yet still shows with its dates and links.

A festival that is over stays on the page under "Already happened" (with
"past": true) until its next edition has dates, or for PAST_KEPT_DAYS at most;
one whose site fails keeps its last known entry. The exit code is 1 when any site failed
(the nightly health report lists it), after saving the rest.

Usage:
  python festivals.py
  python festivals.py --only kuopiorock   # one festival, for testing
"""

import argparse
import json
import re
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from eventstore import load_events, merge, save_events

FESTIVALS_FILE = Path(__file__).parent / "frontend" / "data" / "festivals.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; event-calendar-bot/1.0)"}
PAGE_DELAY = 1.0

RANGE = re.compile(r"(\d{1,2})\.?\s*[–-]\s*(\d{1,2})\.\s?(\d{1,2})\.\s?(20\d\d)")
WEEKDAYS = {"maanantai": 0, "tiistai": 1, "keskiviikko": 2, "torstai": 3, "perjantai": 4,
            "lauantai": 5, "sunnuntai": 6, "ma": 0, "ti": 1, "ke": 2, "to": 3, "pe": 4,
            "la": 5, "su": 6}
NOTE = ("Day split not announced yet: every announced act is listed on every "
        "day until the festival says who plays which day.")

# Facebook pages (the part after facebook.com/), from the links on each
# festival's own site (2.12.2026). Madness and Death, Turku
# Saatanalle, Harsh Ways and Pirtinvirta from the user. Not found: the
# Humppafestivaali.
FACEBOOK: dict[str, str] = {
    "kesamosso": "moysanmusaklubi",
    "turkusaatanalle": "profile.php?id=100064182454054",
    "harshways": "profile.php?id=100094905880057",
    "pirtinvirta": "profile.php?id=61573563642905",
    "madnessanddeath": "profile.php?id=61562835128778",
    "kadotus": "lutakkoclub",
    "steelfest": "steelfestopenair",
    "sonicrites": "sonicritesfestival",
    "teurastamo": "teurastamofestivaali",
    "ankea": "ankeafestival",
    "nummirock": "Nummirock",
    "provinssi": "Provinssifestival",
    "vauhtiajot": "Vauhtiajot",
    "tapiola": "TapiolaFestivaali",
    "metallivuori": "Metallivuori",
    "aitoo": "aitoonkirkastusjuhlat",
    "soundvault": "SoundVaultFi",
    "tuska": "TuskaFestival",
    "iltaetelapuistossa": "propromotion",
    "ruisrock": "ruisrock",
    "wanaja": "WanajaFestival",
    "puska": "PuskaMetalFestival",
    "ruossirock": "profile.php?id=100087412902807",
    "porijazz": "porijazz",
    "darkriver": "kymidarkriver",
    "ilosaarirock": "ilosaarirock",
    "johnsmith": "johnsmithrockfestival",
    "tammerfest": "Tammerfest",
    "karjurock": "karjurockfestivaali",
    "mellakka": "mellakkafestival",
    "pieksfest": "profile.php?id=61583809937745",
    "saimaapunk": "p/Saimaa-Punk-Festivaali-61569460679332",
    "dbtl": "downbythelaituri",
    "kuopiorock": "Kuopiorock",
    "jytakesa": "jytakesagogo",
    "kaaos": "profile.php?id=61568190320103",
    "kaivopuistoblues": "p/Kaivopuisto-Blues-61581977034919",
    "qstock": "Qstock",
    "balticmetalstorm": "balticmetalstorm",
    "hellsinki": "hellsinkimetalfestival",
    "flow": "FlowFestival",
    "blockfest": "Blockfest",
}

# key, name, city shown on the page, place, site, tickets, instagram, then
# how to read it. "store": the city gig list the festival days also go to
# (None = Helsinki), only for festivals inside darksuomi's cities.
FESTIVALS: list[dict] = [
    # Festivals with their own scrapers: read back from the gig lists.
    {"key": "tuska", "name": "Tuska", "city": "Helsinki", "place": "Suvilahti",
     "site": "https://tuska.fi/", "instagram": "tuskafestival",
     "from_store": (None, "Suvilahti (Tuska)")},
    {"key": "hellsinki", "name": "Hellsinki Metal Festival", "city": "Helsinki",
     "place": "Nordis", "site": "https://hellsinkimetalfestival.fi/",
     "instagram": "hellsinkimetalfestival",
     "from_store": (None, "Nordis (Hellsinki Metal Festival)")},
    {"key": "ankea", "name": "Ankea Festival", "city": "Tampere", "place": "Hiedanranta",
     "site": "https://ankeafestival.com/", "instagram": "ankeafestival",
     "from_store": ("tampere", "Hiedanranta (Ankea Festival)")},
    {"key": "teurastamo", "name": "Teurastamo Festivaali", "city": "Helsinki",
     "place": "Teurastamo", "site": "https://teurastamofestivaali.fi/",
     "instagram": "teurastamofestivaali",
     "from_store": (None, "Teurastamo (Teurastamo Festivaali)")},
    {"key": "flow", "name": "Flow Festival", "city": "Helsinki", "place": "Suvilahti",
     "site": "https://www.flowfestival.com/en/", "instagram": "flowfestivalhelsinki",
     "from_store": (None, "Suvilahti (Flow Festival)")},
    {"key": "ruisrock", "name": "Ruisrock", "city": "Turku", "place": "Ruissalo",
     "site": "https://ruisrock.fi/en/", "instagram": "ruisrock",
     "from_store": ("turku", "Ruissalo (Ruisrock)")},

    # Read from their own sites.
    {"key": "madnessanddeath", "name": "Madness and Death Fest", "city": "Kuopio",
     "place": "Sawohouse Underground", "instagram": "sawomade",
     "site": "https://biletti.fi/e/madness-and-death-fest-2027-kuopio",
     # No site of its own: dates and running order from the Biletti page
     # (organiser SawoMaDe ry). Next year's needs a new link here.
     "timetable": "https://biletti.fi/e/madness-and-death-fest-2027-kuopio",
     "dates": ("2027-01-15", "2027-01-16"),
     "note": "Two days of Sawonian black metal. K-18."},
    {"key": "kadotus", "name": "Kadotus Metal Meeting", "city": "Jyväskylä",
     "place": "Tanssisali Lutakko", "instagram": "lutakkoclub",
     "site": "https://www.jelmu.net/en/event/kadotus-metal-meeting-2027",
     "tickets": "https://www.jelmu.net/event/kadotus-metal-meeting-2027-2pv",
     # A Jelmu event page per year; next year's needs a new link here.
     "dates": ("2027-02-12", "2027-02-13"),
     "day_lines": ("https://www.jelmu.net/en/event/kadotus-metal-meeting-2027", "Ikäraja"),
     "note": "A two-day winter indoor metal festival. K-18."},
    {"key": "steelfest", "name": "Steelfest", "city": "Hyvinkää", "place": "Villatehdas",
     "site": "https://steelfest.fi/pages/steelfest-2027", "instagram": "steelfestofficial",
     # One text block of paragraphs: band names in capitals, set notes in
     # normal case, then the visitor info from "AT THE FESTIVAL" on.
     "caps_lines": ("https://steelfest.fi/pages/steelfest-2027", "div.x-rte p", "AT THE FESTIVAL")},
    {"key": "nummirock", "name": "Nummirock", "city": "Kauhajoki", "place": "Nummijärvi",
     "site": "https://nummirock.fi/", "instagram": "nummirock",
     "acts": ("https://nummirock.fi/", "ul.bandilogot_container_img li img[alt]")},
    {"key": "provinssi", "name": "Provinssi", "city": "Seinäjoki", "place": "Törnävänsaari, Seinäjoki",
     "site": "https://www.provinssi.fi/", "instagram": "provinssi",
     "acts": ("https://www.provinssi.fi/", ".artist-card__title")},
    {"key": "vauhtiajot", "name": "Seinäjoen Vauhtiajot", "city": "Seinäjoki",
     "place": "Kirkkokatu, city centre", "site": "https://www.vauhtiajot.fi/",
     "instagram": "vauhtiajot",
     "tickets": "https://www.tiketti.fi/vauhtiajot-2027-kirkkokadun-festivaalialue-seinajoki-lippuja/119544",
     "dates": ("2027-07-22", "2027-07-24"),
     "acts": ("https://www.vauhtiajot.fi/ohjelma/", ".artist-name"),
     "note": "Finland's biggest city festival, in its 24th year. K-18."},
    {"key": "tapiola", "name": "Tapiola Festivaali", "city": "Espoo",
     "place": "GolfStar Range, Leppävaara", "site": "https://www.tapiolafestivaali.fi/",
     "instagram": "tapiolafestivaali",
     "store": None, "venue": "GolfStar Range (Tapiola Festivaali)",
     "tickets": "https://www.tiketti.fi/tapiola-festivaali-2027-golfstar-leppavaara-espoo-lippuja/120100",
     "dates": ("2027-08-20", "2027-08-21"),
     "acts": ("https://www.tapiolafestivaali.fi/ohjelma/", ".artist-name"),
     "note": "Two days at GolfStar in Leppävaara, with a retro stage. K-18."},
    {"key": "metallivuori", "name": "Metallivuori", "city": "Turku",
     "place": "Uittamon kansanpuisto", "site": "https://metallivuori.fi/",
     "instagram": "metallivuori", "store": "turku", "venue": "Uittamo (Metallivuori)",
     "tickets": "https://metallivuori.fi/liput/",
     # The dates are on the front page; the line-up comes later. The gig rows go
     # in before it, titled by the festival, and take the acts once they are out.
     "dates": ("2027-07-16", "2027-07-17"), "gigs_without_lineup": True,
     "note": "Two days of heavy music in Uittamo park by the sea. Line-up to come."},
    {"key": "wanaja", "name": "Wanaja Festival", "city": "Hämeenlinna", "place": "Linnanpuisto",
     "site": "https://wanajafestival.fi/", "instagram": "wanajafestival",
     "acts": ("https://wanajafestival.fi/ohjelma/", ".artist-title h3")},
    {"key": "porijazz", "name": "Pori Jazz", "city": "Pori", "place": "Kirjurinluoto",
     "site": "https://porijazz.fi/", "instagram": "porijazz",
     "day_sections": ("https://porijazz.fi/fi/ohjelma/", "section.day-section", "a.artist-card h3")},
    {"key": "darkriver", "name": "Dark River Festival", "city": "Kotka",
     "place": "Kyminlinna", "site": "https://darkriverfestival.com/",
     "instagram": "dark_river_festival",
     # The 2027 dates are only in a news post (3.11.2026), without the year.
     "dates": ("2027-07-16", "2027-07-17"),
     # The first act, announced on Instagram in late November 2026; more are
     # typed in here as they are announced.
     "known_acts": ["Omnium Gatherum"]},
    {"key": "ilosaarirock", "name": "Ilosaarirock", "city": "Joensuu", "place": "Laulurinne",
     "site": "https://ilosaarirock.fi/", "instagram": "ilosaarirock",
     "acts": ("https://ilosaarirock.fi/ohjelma/", ".sg-artists-list__item-title")},
    {"key": "johnsmith", "name": "John Smith Rock Festival", "city": "Laukaa",
     "place": "Peurunka", "site": "https://johnsmith.fi/", "instagram": "johnsmithrockfestival",
     # The announced acts are headings; the 2026 timetable below them isn't.
     "acts": ("https://johnsmith.fi/ohjelma/", ".notranslate h2.elementor-heading-title")},
    {"key": "tammerfest", "name": "Tammerfest", "city": "Tampere", "place": "Ratina, Tampere",
     "site": "https://tammerfest.fi/", "instagram": "tammerfest", "store": "tampere",
     "venue": "Tammerfest", "acts": ("https://tammerfest.fi/ohjelma/", ".artist-title h3")},
    {"key": "kuopiorock", "name": "Kuopiorock", "city": "Kuopio", "place": "Väinölänniemi",
     "site": "https://kuopiorock.fi/", "instagram": "kuopiorock",
     "acts": ("https://kuopiorock.fi/ohjelma/", ".artist-title h3")},
    {"key": "kaaos", "name": "Kaaos Festival", "city": "Vaasa", "place": "Vaskiluoto",
     "site": "https://kaaosfestival.fi/", "instagram": "kaaosfestival",
     # The site shows the acts only as logo images, so the line-up is typed in
     # from the announcements (13 of 20 by 27.10.2026). The nightly run warns
     # when the site's logo count no longer matches, i.e. new acts are out.
     "known_acts": ["Tarja", "Soilwork", "Blaze Bayley", "Marko Hietala", "Old Man's Child",
                    "Scar Symmetry", "Smash Into Pieces", "The Unguided", "Fimbul Winter",
                    "Black Spikes", "Zero Nine", "Lillmåns", "Numento"],
     "logos": r"/uploads/\d{4}/\d{2}/logo-[a-z][a-z0-9]*"},
    {"key": "jytakesa", "name": "Jytäkesä Go-Go", "city": "Helsinki", "place": "Suvilahti",
     "site": "https://jytakesagogo.com/", "instagram": "jytakesagogo", "store": None,
     "venue": "Suvilahti (Jytäkesä Go-Go)", "dates": ("2027-07-30", "2027-07-31"),
     "tickets": "https://www.tiketti.fi/jytakesa-go-go-2027-suvilahti-helsinki-lippuja/119733",
     # The artist page lags behind the news (8 of the 19 acts on 1.12.2026),
     # so the announced acts are typed in and the site's are added on top.
     "acts": ("https://jytakesagogo.com/artistit/", "img[alt*=artistiprofiilikuva]"),
     "known_acts": ["Tehosekoitin", "The Hellacopters (SE)", "Antti Autio",
                    "The Good The Bad and The Zugly (NO)", "The Courettes (DK)", "Death Hawks",
                    "Havukruunu", "Tinyhawk & Bizzarro", "Joku Iiris", "Black Magic Six",
                    "Anal Thunder", "Notkea Rotta Allstars", "Jonna Tervomaa", "Eläkeläiset",
                    "Aavikko", "Amuri", "Kohti Tuhoa", "BaBa ZuLa (TR)"]},
    {"key": "saimaapunk", "name": "Saimaa Punk Festivaali", "city": "Lappeenranta",
     "place": "Linnoitus", "site": "https://saimaapunkfestivaali.fi/",
     "instagram": "saimaapunkfestivaali",
     "tickets": "https://www.tiketti.fi/saimaa-punk-festivaali-2027-lappeenrannan-linnoitus-lippuja/122197",
     "day_headings": ("https://saimaapunkfestivaali.fi/ohjelma/", "h2", "h4")},
    {"key": "mellakka", "name": "Mellakka Festival", "city": "Hämeenlinna", "place": "Linnanpuisto",
     "site": "https://mellakkafestival.fi/", "instagram": "mellakkafestival",
     "tickets": "https://www.tiketti.fi/tapahtuma/122276",
     "acts": ("https://mellakkafestival.fi/", "h3.elementor-heading-title")},
    {"key": "puska", "name": "Puska Metal Festival", "city": "Helsinki", "place": "Malmi airport, Helsinki (TBC)",
     "site": "https://www.puskafestival.com/", "instagram": "puskafestival",
     # The site gives just "Puska 10.7.2027"; no venue or bands yet. Once a
     # venue is out, set "place" (and "venue" + "acts" for the gig list).
     "dates": ("2027-07-10", "2027-07-10"),
     "note": "Free entry, open to all – a DIY metal city festival held since 2010. The venue is to be confirmed; the map shows Malmi airport."},
    {"key": "harshways", "name": "Harsh Ways Fest V", "city": "Turku", "place": "Turku city centre, location not disclosed yet",
     "site": "https://www.instagram.com/harshwayssyndicate/p/DgQbq1Ate0z/",
     "instagram": "harshwayssyndicate",
     # No website: everything is from the Instagram poster (27.11.2026),
     # which can't be read nightly, so the line-up is typed in here.
     "dates": ("2027-07-30", "2027-07-31"),
     "known_acts": ["Black Leather Jesus", "Karjalan Sissit", "Richard Ramirez", "Snuff",
                    "Ahola & Silander", "Edge of Decay", "Ochu", "Oklep",
                    "Primitive Isolation Tactics", "R.O.S.", "Rotat"],
     "note": "Harsh noise and industrial. A private event – you are invited: entry 70 €, "
             "ask Harsh Ways Syndicate for details. The location is not disclosed yet; the map shows the centre of Turku."},
    {"key": "pirtinvirta", "name": "Pirtinvirran puistojuhlat", "city": "Varkaus",
     "place": "Itsenäisyydenpuisto", "site": "https://pirtinvirranpuistojuhlat.fi/",
     "instagram": "pirtinvirranpuistojuhlat",
     "tickets": "https://www.tiketti.fi/tapahtuma/122731",
     "day_lines": ("https://pirtinvirranpuistojuhlat.fi/", "Lipunmyynti")},
    {"key": "kaivopuistoblues", "name": "Kaivopuisto Blues", "city": "Helsinki",
     "place": "Kaivopuisto", "site": "https://kaivopuistoblues.fi/",
     "instagram": "kaivopuistoblues", "store": None, "venue": "Kaivopuisto (Kaivopuisto Blues)",
     "day_pages": (["https://kaivopuistoblues.fi/ohjelma/perjantai/",
                    "https://kaivopuistoblues.fi/ohjelma/lauantai/"], "h2.artist-name")},
    {"key": "sonicrites", "name": "Sonic Rites", "city": "Helsinki", "place": "Ääniwalli",
     "site": "https://www.sonicrites.com/", "instagram": "sonicritesfestival", "store": None,
     "venue": "Ääniwalli (Sonic Rites)", "tickets": "https://events.liveto.io/events/sonic-rites-2027",
     # The site writes the dates in English ("21-22 of May, 2027"), so they are
     # fixed here; the acts are the menu's links to each band's page.
     "dates": ("2027-05-21", "2027-05-22"),
     "acts": ("https://www.sonicrites.com/", 'a[href^="/program/"]:not([href="/program/"])'),
     "note": "Doom, sludge, post-metal, industrial and darker alternative rock."},
    {"key": "kesamosso", "name": "Kesä Mössö", "city": "Lahti", "place": "Hämeenkatu 16, Lahti",
     "site": "https://moysa.fi/kesa-mosso", "instagram": "kesamosso",
     # Möysän Musaklubi's festival: the site has a tab per day, each a list of
     # acts (the dates are in the tab titles only, so they're fixed here).
     "dates": ("2027-06-18", "2027-06-19"),
     "day_lists": ("https://moysa.fi/kesa-mosso", "div.km-artistit", "h3.km-artisti-nimi"),
     "note": "Three stages in 2027: pop, rock and metal. K-18."},
    {"key": "karjurock", "name": "Karjurock", "city": "Uusikaupunki", "place": "Lokalahti, Nopperla",
     "site": "https://karjurock.fi/", "instagram": "karjurockfestivaali",
     "tickets": "https://www.ticketmaster.fi/karjurock",
     "day_cards": ("https://karjurock.fi/", "div.js-filterable.artist", ".hidden_info h2", ".hidden_info .date"),
     "note": "\"The world's toughest countryside festival\" – its 20th year."},
    {"key": "ruossirock", "name": "Ruossirock", "city": "Ruovesi", "place": "Vinhan kirjakauppa, garden stage",
     "site": "https://vinhankirjakauppa.fi/tapahtuma/ruossirock/", "instagram": "vinhan_kirjakauppa_oy",
     # The bookshop's event page gives the day only; the bands come out in
     # spring 2027. Then add "acts" (or "known_acts") here.
     "dates": ("2027-07-10", "2027-07-10"),
     "note": "A summer festival of tribute bands, 16–22 on the Saturday of the Noitakäräjät week. "
             "Line-up out in spring 2027."},
    {"key": "dbtl", "name": "Down by the Laituri (DBTL)", "city": "Turku",
     "place": "Tuomiokirkkotori & Brahenpuisto", "site": "https://dbtl.fi/",
     "instagram": "downbythelaituri", "tickets": "https://www.ticketmaster.fi/dbtl",
     "store": "turku", "venue": "Tuomiokirkkotori (DBTL)",
     # Same site template as Karjurock (same organiser).
     "day_cards": ("https://dbtl.fi/", "div.js-filterable.artist", ".hidden_info h2", ".hidden_info .date"),
     "note": "Turku's city festival turns 40; one more act still to come for each day."},
    {"key": "turkusaatanalle", "name": "Turku Saatanalle XIV", "city": "Turku", "place": "Fuusio",
     "site": "https://www.metallihelvetti.net/",
     # The organiser's front page: "March 5.-6.2027", then one linked <h3>
     # per band. No "venue": the Fuusio scraper puts the gig in Turku's list
     # itself once it's within its ~4 weeks.
     "dates": ("2027-03-05", "2027-03-06"),
     "acts": ("https://www.metallihelvetti.net/", "h3:has(a)"),
     "note": "Black metal, two days. One more band to be announced. 2-day ticket 73,50 € "
             "(70 € with a Fuusio member card), K18."},
    {"key": "pieksfest", "name": "PieksFest", "city": "Pieksämäki", "place": "Poleenin puisto",
     "site": "https://pieksfest.fi/", "instagram": "pieksfest",
     "dates": ("2027-07-23", "2027-07-24"),  # the site writes "23.7.-24.7.2027"
     "day_headings": ("https://pieksfest.fi/artistit/", "h2", ".perusfontti p")},
    {"key": "balticmetalstorm", "name": "Baltic Metal Storm", "city": "Turku", "place": "Linnanpuisto",
     "site": "https://balticmetalstorm.fi/", "instagram": "balticmetalstorm",
     "tickets": "https://www.ticketmaster.fi/balticmetalstorm",
     "store": "turku", "venue": "Linnanpuisto (Baltic Metal Storm)",
     # Same site template as Karjurock and DBTL (United Festivals). It took
     # over from SmugglerRok (Lieto), which ended in 2026.
     "day_cards": ("https://balticmetalstorm.fi/", "div.js-filterable.artist", ".hidden_info h2",
                   ".hidden_info .date"),
     "note": "Metal and rock in Turku's Linnanpuisto, its second year."},
    {"key": "iltaetelapuistossa", "name": "Ilta Eteläpuistossa", "city": "Tampere",
     "place": "Eteläpuisto", "site": "https://www.propromotion.fi/j-karjalainen-vesterinen-yhtyeineen-ja-battle-beast-tahdittavat-kolmipaivaista-ilta-etelapuistossa-tapahtumaa-tampereella/",
     "instagram": "propromotionoy", "tickets": "https://www.lippu.fi/artist/ilta-etelapuistossa/",
     "store": "tampere", "venue": "Eteläpuisto (Ilta Eteläpuistossa)",
     # No site of its own: the line-up is from ProPromotion's release (2.12.2026).
     "dates": ("2027-07-08", "2027-07-10"),
     "known_days": {"2027-07-08": ["Battle Beast", "Doom Unit"],
                    "2027-07-09": ["Vesterinen Yhtyeineen", "Väyliö's Ultimate Jukebox"],
                    "2027-07-10": ["J. Karjalainen"]},
     "note": "Three evening concerts in the park, doors 18:00, ends 22:00. K18."},
    {"key": "humppa", "name": "Lappeenrannan Humppafestivaalit", "city": "Lappeenranta",
     "place": "Linnoitus (the fortress)",
     "site": "https://saipa.fi/fi-fi/article/uutiset/humppafestivaalit-lappeenrantaan-heinakuussa-2027/9556/",
     "instagram": "lappeenrannanhumppafestivaali",
     # Real, but on the page as a joke (user's wish, 2.12.2026): no acts read
     # on purpose, no "venue" so never in a gig list. Dates from SaiPa's news
     # (23.11.2026); no site of its own yet.
     "dates": ("2027-07-01", "2027-07-03"),
     "note": "For when you want something totally different: three days of humppa, a dance "
             "camp and dance-band evenings in the fortress tent. Bands confirmed: YOU (FI) – "
             "humppa dance lessons are included, so no excuses. And, no blast beats, just "
             "oom-pah – so leave the corpse paint at home. 🪗"},
    {"key": "qstock", "name": "Qstock", "city": "Oulu", "place": "Kuusisaari",
     "site": "https://qstock.fi/", "instagram": "qstock_festival", "store": "oulu",
     "venue": "Kuusisaari (Qstock)", "acts": ("https://qstock.fi/ohjelma/", ".programme-2027__grid a")},
    {"key": "blockfest", "name": "Blockfest", "city": "Tampere", "place": "Ratina",
     "site": "https://blockfest.fi/", "instagram": "blockfest", "store": "tampere",
     "venue": "Ratina (Blockfest)"},
    {"key": "porispere", "name": "Porispere", "city": "Pori", "place": "Kirjurinluoto",
     "site": "https://porispere.fi/", "instagram": "porispere"},
    {"key": "aitoo", "name": "Aitoon Kirkastusjuhlat", "city": "Pälkäne",
     "place": "Aitoo, Honkalantie 4", "site": "https://www.kirkkarit.com/",
     "instagram": "aitoonkirkastusjuhlat",
     "tickets": "https://www.tiketti.fi/aitoon-kirkastusjuhlat-aitoon-honkala-aitoo-lippuja/121980",
     "dates": ("2027-07-10", "2027-07-12"),
     "note": "A village rock and pop festival run by volunteers, since 1882. Youth tickets for 12–17."},
    {"key": "bobcat", "name": "Bobcat Metal Festival", "city": "Hailuoto",
     "place": "Dancing Bobcat Bar, Kittiläntie 89, Hailuoto",
     "site": "https://www.parhaatbileet.fi/lippukauppa/keikka/bobcat-metalfestival-2027/",
     "tickets": "https://www.parhaatbileet.fi/lippukauppa/keikka/bobcat-metalfestival-2027/",
     # The ticket page names the bands only in its summary line ("Peer Günt,
     # Kalmah, Suotana, Undark jne"), so the line-up is typed in here.
     "dates": ("2027-07-24", "2027-07-24"),
     "known_acts": ["Peer Günt", "Kalmah", "Suotana", "Undark"],
     "note": "A new metal festival in the yard of Dancing Bobcat Bar, with camping. "
             "Pre-party on Friday with free entry. K-18."},
    {"key": "soundvault", "name": "SoundVault Festival", "city": "Helsinki",
     "place": "Hanasaaren voimalaitos, Helsinki", "site": "https://festival.soundvaultfi.com/",
     "instagram": "soundvaultfi",
     "dates": ("2027-05-21", "2027-05-22"),
     "acts": ("https://festival.soundvaultfi.com/", "li.group > a"),
     "note": "Hardstyle, hard techno and drum & bass. K-18."},
    {"key": "saarihelvetti", "name": "SaariHelvetti", "city": "Tampere", "place": "Viikinsaari",
     "site": "https://saarihelvetti.fi/"},
]


def soup(url: str) -> BeautifulSoup:
    time.sleep(PAGE_DELAY)
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = "utf-8"
    s = BeautifulSoup(resp.text, "html.parser")
    for el in s(["script", "style", "noscript"]):
        el.decompose()
    return s


def text(el) -> str:
    # A logo image counts by its alt text (Nummirock's band logos).
    raw = el.get("alt", "") if el.name == "img" else el.get_text(" ")
    raw = re.sub(r",\s*\S+\s+artistiprofiilikuva\.?\s*$", "", raw)  # Jytäkesä's alt texts
    return " ".join(raw.split())


def site_dates(page: BeautifulSoup) -> list[date] | None:
    """The latest "29.-31.7.2027" range on the page (the title can still
    carry last year's) as a list of days."""
    found = []
    for d1, d2, mo, y in RANGE.findall(text(page)):
        try:
            found.append((date(int(y), int(mo), int(d1)), date(int(y), int(mo), int(d2))))
        except ValueError:
            continue
    if not found:
        return None
    first, last = max(found)
    if last < first or (last - first).days > 6:
        return None
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


# "TOTO US", "Alesso SE" -> "TOTO (US)", as the venues write it elsewhere.
COUNTRY = re.compile(r"\s+(US|UK|SE|FI|DK|NO|DE|IS|EE|FR|NL|BE|IT|ES|PL|CA|AU|NZ|JP|IE|AT|CH)$")


FILLER = re.compile(r"\W*(lisää tulossa|monta muuta|more to come|and many more"
                    r"|myöhemmin julkaistava esiintyjä)\W*$", re.I)


def names(elements) -> list[str]:
    out: list[str] = []
    for el in elements:
        name = COUNTRY.sub(r" (\1)", text(el))
        if FILLER.match(name):  # "LISÄÄ TULOSSA!", "+ monta muuta"
            continue
        if name and len(name) < 80 and name not in out:
            out.append(name)
    return out


def day_of(label: str, days: list[date]) -> date | None:
    """'Torstai', 'PE 30.7.' -> that festival day."""
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.", label)
    if m:
        return next((d for d in days if (d.day, d.month) == (int(m[1]), int(m[2]))), None)
    word = re.match(r"[a-zäö]+", label.strip().lower())
    wd = WEEKDAYS.get(word[0]) if word else None
    return next((d for d in days if d.weekday() == wd), None)


def scrape(fest: dict) -> dict | None:
    """Dates and line-up from the festival's site; None when no upcoming dates."""
    if "dates" in fest:
        first, last = (date.fromisoformat(d) for d in fest["dates"])
        days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    else:
        days = site_dates(soup(fest["site"]))
    if not days:
        return None
    acts: list[str] = []
    by_day: dict[str, list[str]] = {}
    if "acts" in fest:
        url, selector = fest["acts"]
        acts = names(soup(url).select(selector))
    elif "day_sections" in fest:
        url, section, selector = fest["day_sections"]
        for sec in soup(url).select(section):
            day = day_of(sec.get("id", ""), days)
            found = names(sec.select(selector))
            if day and found:
                by_day.setdefault(day.isoformat(), []).extend(found)
            acts += [a for a in found if a not in acts]
    elif "day_lists" in fest:
        # One list of acts per festival day, in day order (Kesä Mössö's tabs).
        url, list_sel, name_sel = fest["day_lists"]
        for day, lst in zip(days, soup(url).select(list_sel)):
            found = names(lst.select(name_sel))
            if found:
                by_day[day.isoformat()] = found
            acts += [a for a in found if a not in acts]
    elif "day_cards" in fest:
        # One card per act holding its name and its day (Karjurock).
        url, card_sel, name_sel, day_sel = fest["day_cards"]
        for card in soup(url).select(card_sel):
            found = names(card.select(name_sel)[:1])
            label = card.select_one(day_sel)
            day = day_of(text(label), days) if label else None
            if day and found:  # the page has every card twice
                listed = by_day.setdefault(day.isoformat(), [])
                listed += [a for a in found if a not in listed]
            acts += [a for a in found if a not in acts]
    elif "day_headings" in fest:
        # One page: a weekday heading, then that day's acts (Saimaa Punk).
        url, day_sel, act_sel = fest["day_headings"]
        page, day = soup(url), None
        headings = {id(h) for h in page.select(day_sel)}
        for el in page.select(f"{day_sel}, {act_sel}"):  # document order
            if id(el) in headings:
                day = day_of(text(el), days)
                continue
            found = names([el])
            if day and found:  # not the footer after the last day (PieksFest)
                by_day.setdefault(day.isoformat(), []).extend(found)
                acts += [a for a in found if a not in acts]
    elif "timetable" in fest:
        # A plain-text running order: "Perjantai 15.1.2027", then "22:45 BAND"
        # lines (Madness and Death Fest's Biletti page).
        day = None
        for line in soup(fest["timetable"]).get_text("\n").splitlines():
            line = line.strip()
            slot = re.match(r"\d{1,2}[:.]\d{2}\s+(.+)", line)
            if not slot:
                day = day_of(line, days) if re.match(r"[A-Za-zÄÖäö]+tai\b", line) else day
                continue
            name = COUNTRY.sub(r" (\1)", slot[1].strip())
            if day and not re.match(r"ovet|doors", name, re.I):
                by_day.setdefault(day.isoformat(), []).append(name)
                acts += [name] if name not in acts else []
    elif "day_lines" in fest:
        # Plain text: "Pe 12.2.2027", then that day's acts one per line, up to
        # the stop word (Kadotus's Jelmu page, Pirtinvirran puistojuhlat).
        url, stop = fest["day_lines"]
        day = None
        for line in soup(url).get_text("\n").splitlines():
            line = line.strip()
            if day and line.startswith(stop):
                break
            if re.match(r"(Ma|Ti|Ke|To|Pe|La|Su)\s+\d{1,2}\.\d{1,2}\.\d{4}$", line):
                day = day_of(line, days)
            elif day and line and re.search(r"[A-ZÄÖ]", line):
                name = COUNTRY.sub(r" (\1)", line)
                by_day.setdefault(day.isoformat(), []).append(name)
                acts += [name] if name not in acts else []
    elif "day_pages" in fest:
        urls, selector = fest["day_pages"]
        for url in urls:
            page = soup(url)
            found = names(page.select(selector))
            day = day_of(url.rstrip("/").rsplit("/", 1)[-1], days)
            if day and found:
                by_day[day.isoformat()] = found
            acts += [a for a in found if a not in acts]
    elif "caps_lines" in fest:
        url, selector, stop = fest["caps_lines"]
        lines = []
        for el in soup(url).select(selector):
            line = text(el)
            if line.startswith(stop):
                break
            if line and line == line.upper() and '"' not in line and not line.startswith("STEELFEST"):
                lines.append(el)
        acts = names(lines)
    if "known_days" in fest:
        # A line-up per day typed in from the announcement, for events with
        # no page to read (Ilta Eteläpuistossa: a promoter's press release).
        for day, day_acts in fest["known_days"].items():
            by_day[day] = list(day_acts)
            acts += [a for a in day_acts if a not in acts]
    if "known_acts" in fest:
        # Acts from the announcements first, then any the site has on top.
        bare = lambda a: re.sub(r"\s*\([A-Z]{2,3}\)$", "", a).casefold()  # "X (DK)" = "X"
        known = {bare(a) for a in fest["known_acts"]}
        acts = list(fest["known_acts"]) + [a for a in acts if bare(a) not in known]
        if "logos" in fest:
            seen = set(re.findall(fest["logos"], str(soup(fest["site"]))))
            if len(seen) != len(fest["known_acts"]):
                print(f"  ! {fest['name']}: the site has {len(seen)} act logos but known_acts has "
                      f"{len(fest['known_acts'])} – update the list in festivals.py")
    return {"days": [d.isoformat() for d in days], "acts": acts,
            "byDay": by_day if by_day and all(by_day.get(d.isoformat()) for d in days) else None}


def from_store(fest: dict) -> dict | None:
    """A festival with its own scraper: its festival days in the gig list."""
    city, venue = fest["from_store"]
    today = date.today().isoformat()
    gigs = sorted((e for e in load_events(city) if e["venue"] == venue and e["date"][:10] >= today),
                  key=lambda e: e["date"])
    if not gigs:
        return None
    by_day = {}
    acts: list[str] = []
    for e in gigs:
        lineup = [a.strip() for a in e["artist"].split(":", 1)[-1].split(", ") if a.strip()]
        by_day[e["date"][:10]] = lineup
        acts += [a for a in lineup if a not in acts]
    # Per day once any day has its own line-up (Ruisrock's Sunday); the
    # scraper's note then says the others are still open.
    split = len(gigs) > 1 and any(not e.get("note") for e in gigs)
    note = next((e["note"] for e in gigs if e.get("note")), None)
    return {"days": sorted(by_day), "acts": acts, "byDay": by_day if split else None,
            "tickets": gigs[0].get("ticketUrl"), "note": note}


def gig_days(fest: dict, found: dict) -> list[dict]:
    """Festival days for a city gig list, like the festival scrapers write."""
    year = found["days"][0][:4]
    out = []
    for day in found["days"]:
        lineup = (found["byDay"] or {}).get(day) or found["acts"]
        title = f"{fest['name']} {year}: {', '.join(lineup)}" if lineup else f"{fest['name']} {year}"
        gig = {"artist": title,
               "venue": fest["venue"], "city": fest["city"], "date": f"{day}T00:00:00",
               "ticketUrl": fest.get("tickets") or fest["site"],
               "eventUrl": f"{fest['site']}#{day}"}
        if not lineup:
            gig["note"] = "Line-up not announced yet."
        elif not found["byDay"] and len(found["days"]) > 1:
            gig["note"] = NOTE
        out.append(gig)
    return out


PAST_KEPT_DAYS = 330  # a finished festival stays at most this long (next one's usually out)


def recently_over(fest: dict, today: str) -> bool:
    """Ended, but recently enough to show under "Already happened" (and with
    a line-up to show: SaariHelvetti's site still has 2026's bare dates)."""
    if not fest.get("days") or not fest.get("acts") or fest["days"][-1] >= today:
        return False
    ended = date.fromisoformat(fest["days"][-1])
    return (date.fromisoformat(today) - ended).days <= PAST_KEPT_DAYS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", help="one festival key, for testing (saves nothing)")
    args = parser.parse_args()

    old = {}
    if FESTIVALS_FILE.exists():
        old = {f["key"]: f for f in json.loads(FESTIVALS_FILE.read_text(encoding="utf-8"))["festivals"]}
    today = date.today().isoformat()
    out, failed = [], []
    for fest in FESTIVALS:
        if args.only and fest["key"] != args.only:
            continue
        try:
            found = from_store(fest) if "from_store" in fest else scrape(fest)
        except (requests.RequestException, ValueError) as e:
            print(f"✗ {fest['name']}: {e}")
            failed.append(fest["name"])
            prev = old.get(fest["key"])
            if prev and (prev["days"][-1] >= today or recently_over(prev, today)):
                out.append(prev | {"past": prev["days"][-1] < today})  # the last known entry
            continue
        prev = old.get(fest["key"], {})
        if not found and recently_over(prev, today):
            # Over, and the site (or gig list) no longer has it: the last
            # edition stays under "Already happened" until the next one's out.
            out.append(prev | {"past": True})
            print(f"- {fest['name']}: over, kept under Already happened")
            continue
        if not found or (found["days"][-1] < today and not recently_over(found, today)):
            print(f"- {fest['name']}: no upcoming dates on the site yet")
            continue
        entry = {
            "key": fest["key"], "name": fest["name"], "city": fest["city"],
            "place": fest["place"], "days": found["days"], "acts": found["acts"],
            "byDay": found["byDay"], "site": fest["site"],
            "tickets": found.get("tickets") or fest.get("tickets"),
            "instagram": fest.get("instagram"),
            "facebook": (f"https://www.facebook.com/{FACEBOOK[fest['key']]}"
                         if fest["key"] in FACEBOOK else None),
            "note": found.get("note") or fest.get("note"),
            "lineupChanged": (prev.get("lineupChanged") if prev.get("acts") == found["acts"]
                              and prev.get("byDay") == found["byDay"] else today),
            # The site still shows the edition that just ended.
            "past": found["days"][-1] < today,
        }
        out.append(entry)
        split = "per day" if found["byDay"] else "no day split"
        print(f"✓ {fest['name']} {found['days'][0]}–{found['days'][-1][5:]}: "
              f"{len(found['acts'])} acts ({split})" + (" – over" if entry["past"] else ""))
        if ("venue" in fest and (found["acts"] or fest.get("gigs_without_lineup"))
                and not entry["past"] and not args.only):
            events = load_events(fest.get("store"))
            added = merge(gig_days(fest, found), events)
            save_events(events, fest.get("store"))
            print(f"  → {added} new festival days in the {fest.get('store') or 'helsinki'} gig list")

    if args.only:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    out.sort(key=lambda f: (f["days"][0], f["name"]))
    FESTIVALS_FILE.write_text(json.dumps({"updated": today, "festivals": out},
                                         ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ {len(out)} festivals saved" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
