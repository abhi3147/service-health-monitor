ADSB_LOL_PAYLOAD = {
    "ac": [
        {
            "hex": "80173e",
            "type": "adsb_icao",
            "flight": "IGO5388 ",
            "r": "VT-ICM",
            "t": "A21N",
            "alt_baro": 7150,
            "alt_geom": 7275,
            "gs": 193.7,
            "track": 141.71,
            "baro_rate": -1024,
            "squawk": "2464",
            "lat": 13.222366,
            "lon": 77.436234,
            "seen_pos": 0.0,
        },
        {
            "hex": "8014fd",
            "type": "adsb_icao",
            "flight": "AKJ1344 ",
            "r": "VT-YAD",
            "t": "B38M",
            "alt_baro": "ground",
            "gs": 18.5,
            "true_heading": 92.81,
            "lat": 13.191182,
            "lon": 77.721333,
            "seen_pos": 5.005,
        },
        {
            "hex": "801674",
            "type": "adsb_icao",
            "r": "VT-RTM",
            "t": "A20N",
            "alt_baro": "ground",
            "gs": 6.8,
            "lat": 13.198231,
            "lon": 77.724069,
            "seen_pos": 57.653,
        },
        {
            "hex": "8009b2",
            "type": "adsb_icao_nt",
            "flight": "TXLU02  ",
            "alt_baro": "ground",
            "lat": 13.208243,
            "lon": 77.689651,
            "seen_pos": 44.052,
        },
    ],
    "msg": "No error",
    "now": 1796669607000,
    "total": 4,
}

ADSB_FI_PAYLOAD = {
    "now": 1796669606.001,
    "aircraft": [
        {
            "hex": "80167b",
            "type": "adsb_icao",
            "flight": "AIC8NJ  ",
            "r": "VT-TQX",
            "t": "A20N",
            "desc": "AIRBUS A-320neo",
            "alt_baro": 8150,
            "gs": 222.6,
            "track": 217.33,
            "baro_rate": -1344,
            "squawk": "0571",
            "lat": 13.327652,
            "lon": 77.450156,
            "seen_pos": 0.051,
        }
    ],
    "resultCount": 1,
    "ptime": 0.008,
}

MALFORMED_RECORDS = [
    {"hex": "aaaaaa", "lat": 13.2},
    {"lat": 13.2, "lon": 77.7},
    {"hex": "bbbbbb", "lat": "north", "lon": 77.7},
    {"hex": "cccccc", "lat": 95.0, "lon": 77.7},
    "garbage",
    None,
    {"hex": "dddddd", "lat": 13.2, "lon": 77.7, "alt_baro": 3000, "seen_pos": 1.0},
]

METAR_PAYLOAD = [
    {
        "icaoId": "VOBL",
        "receiptTime": "2026-12-07T18:02:17.184Z",
        "obsTime": 1796666400,
        "temp": 18,
        "dewp": 10,
        "wdir": 80,
        "wspd": 4,
        "visib": 3.73,
        "altim": 1019,
        "rawOb": "METAR VOBL 071800Z 08004KT 6000 FEW012 18/10 Q1019 NOSIG",
        "name": "Bangaluru Intl, KA, IN",
        "fltCat": "MVFR",
    },
    {
        "icaoId": "KJFK",
        "obsTime": 1796665860,
        "temp": 17.8,
        "wdir": "VRB",
        "wspd": 26,
        "visib": "10+",
        "altim": 1002.1,
        "rawOb": "METAR KJFK 071751Z 29026G38KT 10SM SCT055 18/05 A2959",
        "fltCat": "VFR",
    },
]

OPEN_METEO_PAYLOAD = {
    "current": {
        "time": "2026-12-07T18:00",
        "temperature_2m": 19.4,
        "wind_speed_10m": 6.2,
        "wind_direction_10m": 85,
        "visibility": 8000,
        "pressure_msl": 1018.6,
    }
}

FAA_PAYLOAD = {
    "status": {"code": 200, "info": "OK", "count": 4},
    "GroundDelays": {
        "count": 1,
        "groundDelay": [{"airport": "DCA", "avgTime": "44 minutes", "reason": "low ceilings"}],
    },
    "GroundStops": {
        "count": 1,
        "groundStop": {"airport": "LAS", "endTime": "1:15 pm PDT", "reason": "runway maintenance"},
    },
    "ArriveDepartDelays": {
        "count": 1,
        "arriveDepart": [
            {"airport": "JFK", "minTime": "16 minutes", "maxTime": "30 minutes", "reason": "traffic management"}
        ],
    },
    "Closures": {"count": 1, "closure": [{"airport": "SNA", "reason": "airport notice", "reopen": "Oct 17 13:15 UTC"}]},
}
