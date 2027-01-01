"""Areas the service covers.

`l3` are the WGSRPD level-3 codes used by the WCVP checklist. They are botanical,
not political: a few cover several countries, and `coarse` says so, because a
"native" status there may only be true of a neighbouring country.
`inv` is the country name as spelled in the EU-Forest file.
bbox = (west, south, east, north), mainland-centred, only used to frame the map.
"""

BALKANS = "NW Balkan Peninsula (former Yugoslavia)"
BALTIC = "Baltic States"
CZSK = "Czechia and Slovakia"

EUROPE_BBOX = (-25.0, 34.0, 45.0, 71.5)

COUNTRIES = {
    "AL": dict(name="Albania", l3=["ALB"], inv=None, bbox=(19.1, 39.6, 21.1, 42.7)),
    "AT": dict(name="Austria", l3=["AUT"], inv="Austria", bbox=(9.5, 46.3, 17.2, 49.1)),
    "BA": dict(name="Bosnia and Herzegovina", l3=["YUG"], coarse=BALKANS, inv=None, bbox=(15.7, 42.5, 19.7, 45.3)),
    "BE": dict(name="Belgium", l3=["BGM"], inv="Belgium", bbox=(2.5, 49.4, 6.5, 51.6)),
    "BG": dict(name="Bulgaria", l3=["BUL"], inv="Bulgaria", bbox=(22.3, 41.2, 28.7, 44.3)),
    "BY": dict(name="Belarus", l3=["BLR"], inv="Belarus", bbox=(23.1, 51.2, 32.8, 56.2)),
    "CH": dict(name="Switzerland", l3=["SWI"], inv="Switzerland", bbox=(5.9, 45.8, 10.6, 47.9)),
    "CY": dict(name="Cyprus", l3=["CYP"], inv="Cyprus", bbox=(32.2, 34.5, 34.7, 35.8)),
    "CZ": dict(name="Czechia", l3=["CZE"], coarse=CZSK, inv="Czech Rep", bbox=(12.0, 48.5, 18.9, 51.1)),
    "DE": dict(name="Germany", l3=["GER"], inv="Germany", bbox=(5.8, 47.2, 15.1, 55.1)),
    "DK": dict(name="Denmark", l3=["DEN"], inv="Denmark", bbox=(8.0, 54.5, 15.3, 57.8)),
    "EE": dict(name="Estonia", l3=["BLT"], coarse=BALTIC, inv="Estonia", bbox=(21.7, 57.5, 28.3, 59.8)),
    "ES": dict(name="Spain", l3=["SPA", "BAL"], inv="Spain", bbox=(-9.4, 35.9, 4.4, 43.9)),
    "FI": dict(name="Finland", l3=["FIN"], inv="Finland", bbox=(20.5, 59.7, 31.6, 70.1)),
    "FR": dict(name="France", l3=["FRA", "COR"], inv="France", bbox=(-5.2, 41.3, 9.6, 51.2)),
    "GB": dict(name="United Kingdom", l3=["GRB"], inv="United Kingdom", bbox=(-8.2, 49.9, 1.8, 60.9)),
    "GR": dict(name="Greece", l3=["GRC", "KRI"], inv="Greece", bbox=(19.3, 34.8, 28.3, 41.8)),
    "HR": dict(name="Croatia", l3=["YUG"], coarse=BALKANS, inv="Croatia", bbox=(13.4, 42.3, 19.5, 46.6)),
    "HU": dict(name="Hungary", l3=["HUN"], inv="Hungary", bbox=(16.1, 45.7, 22.9, 48.6)),
    "IE": dict(name="Ireland", l3=["IRE"], inv="Ireland", bbox=(-10.6, 51.4, -5.9, 55.5)),
    "IS": dict(name="Iceland", l3=["ICE"], inv=None, bbox=(-24.6, 63.3, -13.4, 66.6)),
    "IT": dict(name="Italy", l3=["ITA", "SAR", "SIC"], inv="Italy", bbox=(6.6, 36.6, 18.6, 47.1)),
    "LT": dict(name="Lithuania", l3=["BLT"], coarse=BALTIC, inv="Lithuania", bbox=(20.9, 53.9, 26.9, 56.5)),
    "LU": dict(name="Luxembourg", l3=["BGM"], coarse="Belgium and Luxembourg", inv=None, bbox=(5.7, 49.4, 6.6, 50.2)),
    "LV": dict(name="Latvia", l3=["BLT"], coarse=BALTIC, inv="Latvia", bbox=(20.9, 55.6, 28.3, 58.1)),
    "MD": dict(name="Moldova", l3=["UKR"], coarse="Ukraine and Moldova", inv="Moldova", bbox=(26.6, 45.4, 30.2, 48.5)),
    "ME": dict(name="Montenegro", l3=["YUG"], coarse=BALKANS, inv=None, bbox=(18.4, 41.8, 20.4, 43.6)),
    "MK": dict(name="North Macedonia", l3=["YUG"], coarse=BALKANS, inv=None, bbox=(20.4, 40.8, 23.1, 42.4)),
    "NL": dict(name="Netherlands", l3=["NET"], inv="Netherlands", bbox=(3.3, 50.7, 7.3, 53.6)),
    "NO": dict(name="Norway", l3=["NOR"], inv="Norway", bbox=(4.5, 57.9, 31.2, 71.3)),
    "PL": dict(name="Poland", l3=["POL"], inv="Polland", bbox=(14.1, 49.0, 24.2, 54.9)),
    "PT": dict(name="Portugal", l3=["POR"], inv="Portugal", bbox=(-9.6, 36.9, -6.2, 42.2)),
    "RO": dict(name="Romania", l3=["ROM"], inv="Romania", bbox=(20.2, 43.6, 29.8, 48.3)),
    "RS": dict(name="Serbia", l3=["YUG"], coarse=BALKANS, inv=None, bbox=(18.8, 42.2, 23.0, 46.2)),
    "SE": dict(name="Sweden", l3=["SWE"], inv="Sweden", bbox=(11.0, 55.3, 24.2, 69.1)),
    "SI": dict(name="Slovenia", l3=["YUG"], coarse=BALKANS, inv="Slovenia", bbox=(13.4, 45.4, 16.6, 46.9)),
    "SK": dict(name="Slovakia", l3=["CZE"], coarse=CZSK, inv="Slovakia", bbox=(16.8, 47.7, 22.6, 49.6)),
    "UA": dict(name="Ukraine", l3=["UKR", "KRY"], inv=None, bbox=(22.1, 44.4, 40.2, 52.4)),
}

# WGSRPD continent 1, plus Cyprus, which WGSRPD files under Asia.
EUROPE_L3 = (
    "DEN FIN FOR GRB ICE IRE NOR SVA SWE AUT BGM CZE GER HUN NET POL SWI BAL COR FRA "
    "POR SAR SPA ALB BUL GRC ITA KRI ROM SIC TUE YUG BLR BLT KRY RUC RUE RUN RUS RUW "
    "UKR CYP"
).split()

# Countries outside Europe, or not only in it. An export of its own can be loaded for each.
ELSEWHERE = {
    "CA": dict(name="Canada", l3="ABT BRC LAB MAN NBR NFL NSC NUN NWT ONT PEI QUE SAS YUK".split(), inv=None, bbox=(-141.0, 41.7, -52.6, 70.0)),
    "CN": dict(name="China", l3=["CHC", "CHH", "CHI", "CHM", "CHN", "CHQ", "CHS", "CHT", "CHX"], inv=None, bbox=(73.5, 18.0, 135.1, 53.6)),
    # Chukotka's far end lies beyond 180°: the box stops there. Kaliningrad is under BLT, with the Baltic States, and Crimea under KRY: see UA.
    "RU": dict(name="Russia", l3="RUC RUE RUN RUS RUW NCS ALT BRY CTA IRK KRA TVA WSB YAK AMU KAM KHA KUR MAG PRM SAK".split(), inv=None, bbox=(19.6, 41.2, 180.0, 74.0)),
    # TUE is its European corner.
    "TR": dict(name="Turkey", l3=["TUR", "TUE"], inv=None, bbox=(25.6, 35.8, 44.9, 42.2)),
    # The 50 states and Washington. The box frames the lower 48: the Aleutians cross 180°. Puerto Rico and the Pacific islands have country codes of their own.
    "US": dict(name="United States", l3=("ALA ARI ARK ASK CAL CNT COL DEL FLA GEO HAW IDA ILL INI IOW KAN KTY LOU MAI MAS MIC MIN MNT MRY MSI MSO NCA NDA NEB "
                                         "NEV NWH NWJ NWM NWY OHI OKL ORE PEN RHO SCA SDA TEN TEX UTA VER VRG WAS WDC WIS WVA WYO ALU").split(), inv=None, bbox=(-124.8, 24.5, -66.9, 49.4)),
}
# Europe's export holds Russia as far as the Urals, and Russia's own all of it. The map of Europe shows what lies between these degrees east.
RUSSIA_IN_EUROPE = (19, 67)
# The same for Turkey: what lies north-west of the Dardanelles, the Sea of Marmara and the Bosporus, by straight lines along them that are right to about 2 km.
TURKEY_IN_EUROPE = "{lat} > min(40.03 + 0.62 * ({lon} - 26.2), 40.62) AND {lon} < 29 + 0.65 * ({lat} - 41)"
# `region`: which export would hold the area; None where records are only read live. Being native has no meaning for the whole world.
AREAS = {
    "WORLD": dict(name="World", l3=None, inv=None, bbox=(-168.0, -48.0, 178.0, 70.0), region=None),
    "EUROPE": dict(name="Europe", l3=EUROPE_L3, inv=None, bbox=EUROPE_BBOX, region="EUROPE"),
    **{code: a | dict(region="EUROPE") for code, a in COUNTRIES.items()},
    **{code: a | dict(region=code) for code, a in ELSEWHERE.items()},
}


def inside(region, lon="lon", lat="lat"):
    """SQL for the records of our own copy that the map of a region shows. `lon` and `lat` are how the table gives the place: `lon` is None if it has none."""
    if region in ELSEWHERE:
        return f"country = '{region}'"
    away = ", ".join(repr(c) for c in ELSEWHERE if c not in ("RU", "TR"))
    west, east = RUSSIA_IN_EUROPE
    return f"country NOT IN ({away})" + (f" AND (country != 'RU' OR {lon} BETWEEN {west} AND {east})"
                                         f" AND (country != 'TR' OR {TURKEY_IN_EUROPE.format(lon=lon, lat=lat)})" if lon else "")
