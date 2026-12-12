"""Work out which country a search is about, for sites with one domain per country.

Not a source (files starting with "_" are skipped by the loader).
"""

from __future__ import annotations

import re

from ..models import Query
from ..textutil import norm

# code -> (display name, other names people type)
COUNTRIES: dict[str, tuple[str, tuple[str, ...]]] = {
    "in": ("India", ("india", "bharat", "ind")),
    "us": ("United States", ("usa", "us", "united states", "united states of america", "u s", "u s a", "america")),
    "gb": ("United Kingdom", ("uk", "united kingdom", "great britain", "britain", "england", "scotland", "wales", "northern ireland", "u k", "gb")),
    "au": ("Australia", ("australia", "aus")),
    "nz": ("New Zealand", ("new zealand", "nz")),
    "ca": ("Canada", ("canada",)),
    "de": ("Germany", ("germany", "deutschland")),
    "fr": ("France", ("france",)),
    "nl": ("Netherlands", ("netherlands", "holland", "the netherlands")),
    "sg": ("Singapore", ("singapore",)),
    "ae": ("United Arab Emirates", ("uae", "united arab emirates", "u a e", "emirates")),
    "sa": ("Saudi Arabia", ("saudi arabia", "ksa", "saudi")),
    "qa": ("Qatar", ("qatar",)),
    "ie": ("Ireland", ("ireland",)),
    "za": ("South Africa", ("south africa",)),
    "br": ("Brazil", ("brazil", "brasil")),
    "mx": ("Mexico", ("mexico",)),
    "es": ("Spain", ("spain", "espana")),
    "it": ("Italy", ("italy", "italia")),
    "pl": ("Poland", ("poland", "polska")),
    "at": ("Austria", ("austria",)),
    "be": ("Belgium", ("belgium",)),
    "ch": ("Switzerland", ("switzerland",)),
    "se": ("Sweden", ("sweden",)),
    "my": ("Malaysia", ("malaysia",)),
    "ph": ("Philippines", ("philippines",)),
    "id": ("Indonesia", ("indonesia",)),
    "hk": ("Hong Kong", ("hong kong",)),
    "jp": ("Japan", ("japan",)),
    "pk": ("Pakistan", ("pakistan",)),
    "bd": ("Bangladesh", ("bangladesh",)),
    "lk": ("Sri Lanka", ("sri lanka",)),
    "np": ("Nepal", ("nepal",)),
}

_CITIES: dict[str, str] = {}


def _add(code: str, names: str) -> None:
    for name in names.split(","):
        name = norm(name)
        if name:
            _CITIES.setdefault(name, code)


_add("in", "bangalore,bengaluru,banglore,mumbai,bombay,navi mumbai,thane,delhi,new delhi,ncr,delhi ncr,noida,"
           "greater noida,gurgaon,gurugram,faridabad,ghaziabad,hyderabad,secunderabad,chennai,madras,pune,poona,"
           "kolkata,calcutta,ahmedabad,ahmadabad,amdavad,gandhinagar,surat,vadodara,baroda,rajkot,bhavnagar,"
           "jamnagar,anand,vapi,jaipur,jodhpur,udaipur,kota,lucknow,kanpur,agra,varanasi,prayagraj,allahabad,"
           "meerut,indore,bhopal,gwalior,jabalpur,nagpur,nashik,aurangabad,kolhapur,solapur,chandigarh,mohali,"
           "panchkula,ludhiana,amritsar,jalandhar,dehradun,patna,ranchi,jamshedpur,bhubaneswar,cuttack,raipur,"
           "guwahati,kochi,cochin,ernakulam,thiruvananthapuram,trivandrum,kozhikode,calicut,thrissur,coimbatore,"
           "madurai,tiruchirappalli,trichy,salem,mysore,mysuru,mangalore,mangaluru,hubli,belgaum,belagavi,"
           "visakhapatnam,vizag,vijayawada,guntur,tirupati,warangal,goa,panaji,pondicherry,puducherry,shimla,"
           "jammu,srinagar,siliguri,gujarat,maharashtra,karnataka,tamil nadu,telangana,kerala,rajasthan,"
           "uttar pradesh,madhya pradesh,west bengal,punjab,haryana,bihar,odisha,andhra pradesh")
_add("us", "new york,nyc,new york city,manhattan,brooklyn,san francisco,bay area,sf bay area,san jose,palo alto,"
           "mountain view,sunnyvale,santa clara,oakland,los angeles,san diego,sacramento,seattle,bellevue,redmond,"
           "portland,austin,dallas,houston,san antonio,fort worth,plano,chicago,boston,cambridge ma,atlanta,miami,"
           "orlando,tampa,jacksonville,denver,boulder,phoenix,scottsdale,las vegas,salt lake city,minneapolis,"
           "detroit,columbus,cleveland,cincinnati,pittsburgh,philadelphia,baltimore,washington dc,washington d c,"
           "arlington,reston,charlotte,raleigh,durham,nashville,kansas city,st louis,indianapolis,milwaukee,"
           "jersey city,newark,irvine,honolulu,california,texas,florida,new jersey,illinois,massachusetts,"
           "virginia,georgia,colorado,arizona,ohio,michigan,pennsylvania,north carolina,washington state")
_add("gb", "london,manchester,birmingham,leeds,liverpool,sheffield,bristol,newcastle,newcastle upon tyne,"
           "nottingham,leicester,coventry,cambridge,oxford,reading,milton keynes,southampton,portsmouth,brighton,"
           "bournemouth,norwich,york,hull,derby,stoke on trent,wolverhampton,plymouth,exeter,bath,swindon,"
           "luton,slough,guildford,edinburgh,glasgow,aberdeen,dundee,cardiff,swansea,belfast")
_add("au", "sydney,melbourne,brisbane,perth,adelaide,canberra,gold coast,hobart,darwin,newcastle nsw,"
           "wollongong,geelong,sunshine coast,cairns,townsville,parramatta,new south wales,nsw,victoria au,"
           "queensland,western australia,south australia,tasmania")
_add("nz", "auckland,wellington,christchurch,hamilton nz,dunedin,tauranga,queenstown")
_add("ca", "toronto,vancouver,montreal,ottawa,calgary,edmonton,winnipeg,quebec city,mississauga,brampton,"
           "waterloo,kitchener,halifax,victoria bc,ontario,british columbia,alberta,quebec")
_add("de", "berlin,munich,munchen,muenchen,hamburg,frankfurt,cologne,koln,stuttgart,dusseldorf,leipzig,dresden,"
           "nuremberg,hannover,bremen,bonn,karlsruhe")
_add("fr", "paris,lyon,marseille,toulouse,nice,nantes,bordeaux,lille,strasbourg")
_add("nl", "amsterdam,rotterdam,the hague,utrecht,eindhoven")
_add("ae", "dubai,abu dhabi,sharjah,ajman,ras al khaimah")
_add("sa", "riyadh,jeddah,dammam,khobar")
_add("qa", "doha")
_add("ie", "dublin,cork,galway,limerick")
_add("za", "johannesburg,cape town,durban,pretoria")
_add("br", "sao paulo,rio de janeiro,brasilia,belo horizonte")
_add("mx", "mexico city,guadalajara,monterrey")
_add("es", "madrid,barcelona,valencia,seville,malaga")
_add("it", "rome,milan,turin,naples,florence,bologna")
_add("pl", "warsaw,krakow,wroclaw,gdansk,poznan")
_add("at", "vienna,graz,linz,salzburg")
_add("be", "brussels,antwerp,ghent")
_add("ch", "zurich,geneva,basel,bern,lausanne")
_add("se", "stockholm,gothenburg,malmo")
_add("my", "kuala lumpur,penang,johor bahru")
_add("ph", "manila,makati,cebu,quezon city")
_add("id", "jakarta,surabaya,bandung,bali")
_add("jp", "tokyo,osaka,kyoto,yokohama")
_add("pk", "karachi,lahore,islamabad,rawalpindi")
_add("bd", "dhaka,chittagong")
_add("lk", "colombo")
_add("np", "kathmandu")

# Two-letter state / province codes people add after a city: "Austin, TX".
# IN (Indiana/India) and DE (Delaware/Germany) are left to the country table.
_US_STATES = set("AL AK AZ AR CA CO CT FL GA HI ID IL IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC "
                 "ND OH OK OR PA RI SC SD TN TX UT VT VA WV WI WY DC".split())
_CA_PROVINCES = set("ON BC QC AB MB SK NS NB NL PE".split())
_AU_STATES = set("NSW VIC QLD TAS ACT".split())

_NAME_TO_CODE: dict[str, str] = {}
for _code, (_name, _aliases) in COUNTRIES.items():
    _NAME_TO_CODE[norm(_name)] = _code
    for _alias in _aliases:
        _NAME_TO_CODE.setdefault(norm(_alias), _code)


def is_country(text: str | None) -> bool:
    """True for a country name or common short form: "USA", "India", "UK"."""
    return norm(text) in _NAME_TO_CODE


def detect_country(q: Query) -> str | None:
    """ISO code of the country the query's location is in, or None if we can't tell.

    "Ahmedabad" -> in, "London, UK" -> gb, "Austin, TX" -> us, "Springfield" -> None.
    """
    parts = [p.strip() for p in q.location.split(",") if p.strip()]
    if not parts:
        return None
    # 1. a country named anywhere, the last part first
    for part in reversed(parts):
        code = _NAME_TO_CODE.get(norm(part))
        if code:
            return code
    # 2. a known city or state name
    for part in parts:
        code = _CITIES.get(norm(part))
        if code:
            return code
    # 3. a state / province code after the city
    for part in parts[1:]:
        token = part.strip().upper()
        if token in _US_STATES:
            return "us"
        if token in _CA_PROVINCES:
            return "ca"
        if token in _AU_STATES:
            return "au"
    # 4. a country or city name inside a longer part: "Greater London Area"
    whole = " " + norm(q.location) + " "
    for name, code in _NAME_TO_CODE.items():
        if len(name) > 3 and f" {name} " in whole:
            return code
    for name, code in _CITIES.items():
        if len(name) > 4 and f" {name} " in whole:
            return code
    return None


def country_code(q: Query, default: str = "in") -> str:
    """Like detect_country, but falls back to `default` (India) when unknown."""
    return detect_country(q) or default


def country_name(code: str | None) -> str:
    """"gb" -> "United Kingdom". Unknown codes come back upper-cased."""
    if not code:
        return ""
    code = code.lower()
    if code == "uk":
        code = "gb"
    entry = COUNTRIES.get(code)
    return entry[0] if entry else code.upper()


_ISO3 = {"ind": "in", "usa": "us", "gbr": "gb", "aus": "au", "can": "ca", "deu": "de", "fra": "fr", "nld": "nl",
         "sgp": "sg", "are": "ae", "irl": "ie", "nzl": "nz", "esp": "es", "ita": "it", "pol": "pl", "bra": "br",
         "mex": "mx", "che": "ch", "swe": "se", "jpn": "jp"}


def name_from_any(value: str | None) -> str:
    """Country name from a 2/3-letter code or a name: "IND" -> "India", "GB" -> "United Kingdom"."""
    key = norm(value)
    if not key:
        return ""
    if key in _ISO3:
        return country_name(_ISO3[key])
    if key in COUNTRIES:
        return country_name(key)
    if key in _NAME_TO_CODE:
        return country_name(_NAME_TO_CODE[key])
    return str(value).strip()


def mentions_place(text: str | None) -> bool:
    """True when the text names a country or a city we know: "Berlin, Germany", "NYC or London"."""
    words = norm(text).split()
    for size in (3, 2, 1):
        for i in range(len(words) - size + 1):
            gram = " ".join(words[i : i + size])
            if gram in _CITIES or (gram in _NAME_TO_CODE and len(gram) > 1):
                return True
    return False
