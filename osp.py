import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import requests
import re
from datetime import datetime, date, timedelta
from io import BytesIO

st.set_page_config(
    page_title="Dziennik wyjazdów OSP KSRG Stara Rozedranka",
    page_icon="🚒",
    layout="wide",
    initial_sidebar_state="auto"
)

# --- MOTYW STRAŻACKI + DOPASOWANIE DO IPHONE 15 ---
st.markdown("""
<style>
    .stApp {
        background-color: #0d0d0d;
        color: #f5f5f5;
    }
    section[data-testid="stSidebar"] {
        background-color: #141414;
        border-right: 1px solid #333;
    }
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] p,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3 {
        color: #f5f5f5 !important;
    }
    .kafelek {
        background-color: #1e1e1e;
        border: 1px solid #3a3a3a;
        border-left: 5px solid #d32f2f;
        border-radius: 10px;
        padding: 12px 16px;
        margin-top: 12px;
        margin-bottom: 8px;
        color: #ffffff;
        font-weight: 700;
        font-size: 1.05rem;
    }
    .stButton > button[kind="primary"] {
        background-color: #d32f2f !important;
        color: #ffffff !important;
        border: none !important;
        font-weight: 700;
        border-radius: 8px;
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #b71c1c !important;
    }
    h1, h2, h3, label, .stMarkdown p {
        color: #f5f5f5;
    }
    .podium-wrap {
        display: flex;
        justify-content: center;
        align-items: flex-end;
        gap: 14px;
        margin: 18px 0 8px 0;
        padding: 10px 4px 0 4px;
    }
    .podium-col {
        display: flex;
        flex-direction: column;
        align-items: center;
        width: 140px;
        min-width: 0;
    }
    .podium-name {
        text-align: center;
        line-height: 1.2;
        margin-bottom: 8px;
        font-size: 0.96rem;
        color: #ffffff;
        word-wrap: break-word;
    }
    .podium-name .imie { font-weight: 600; display: block; }
    .podium-name .nazwisko { font-weight: 800; display: block; }
    .podium-step {
        width: 100%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 2rem;
        font-weight: 900;
        border-radius: 10px 10px 0 0;
        color: #0d0d0d;
        border: 2px solid #2b2b2b;
        border-bottom: none;
    }
    .step-1 { height: 125px; background: linear-gradient(180deg, #ffd54f 0%, #d4a017 100%); }
    .step-2 { height: 92px; background: linear-gradient(180deg, #e0e0e0 0%, #9e9e9e 100%); }
    .step-3 { height: 66px; background: linear-gradient(180deg, #e6a972 0%, #a96734 100%); }
    .podium-count {
        margin-top: 8px;
        font-size: 0.9rem;
        font-weight: 700;
        color: #f5f5f5;
        text-align: center;
        background-color: #242424;
        border: 1px solid #3a3a3a;
        border-radius: 6px;
        padding: 4px 8px;
        width: 100%;
    }
    @media (max-width: 640px) {
        h1 { font-size: 1.45rem !important; }
        .kafelek { font-size: 0.95rem !important; padding: 10px 12px !important; }
        .podium-wrap { gap: 6px !important; }
        .podium-col { width: 31% !important; }
        .podium-name { font-size: 0.8rem !important; }
        .podium-step { font-size: 1.5rem !important; }
        .step-1 { height: 95px !important; }
        .step-2 { height: 70px !important; }
        .step-3 { height: 50px !important; }
        .podium-count { font-size: 0.78rem !important; padding: 3px 4px !important; }
    }
</style>
""", unsafe_allow_html=True)

# --- FUNKCJA AUTO-ZWIJANIA BOCZNEGO MENU PO KLIKNIĘCIU ---
def auto_zwijaj_menu():
    components.html("""
        <script>
        const doc = window.parent.document;
        const sidebar = doc.querySelector('section[data-testid="stSidebar"]');
        if (sidebar) {
            const radios = sidebar.querySelectorAll('div[role="radiogroup"] label, input[type="radio"]');
            radios.forEach(el => {
                if (!el.dataset.autocloseAttached) {
                    el.dataset.autocloseAttached = "true";
                    el.addEventListener('click', () => {
                        setTimeout(() => {
                            const closeBtn = doc.querySelector('button[data-testid="baseButton-headerNoPadding"]')
                                || doc.querySelector('section[data-testid="stSidebar"] button[kind="header"]')
                                || doc.querySelector('[data-testid="stSidebarCollapseButton"] button')
                                || doc.querySelector('button[aria-label="Close sidebar"]')
                                || doc.querySelector('button[aria-label="Collapse sidebar"]');
                            if (closeBtn) {
                                closeBtn.click();
                            }
                        }, 150);
                    });
                }
            });
        }
        </script>
    """, height=0, width=0)

# --- LOGOWANIE ---
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False
    if st.session_state["authenticated"]:
        return True
    st.title("🚒 Dziennik wyjazdów OSP KSRG Stara Rozedranka")
    pwd = st.text_input("Podaj hasło dostępu:", type="password")
    if st.button("Zaloguj", type="primary", use_container_width=True):
        if pwd == st.secrets["app_password"]:
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Nieprawidłowe hasło.")
    return False

if not check_password():
    st.stop()

# --- KONFIGURACJA ---
SCRIPT_URL = st.secrets["apps_script_url"]

COLS_WYJAZDY = [
    "nr_wyjazdu", "data", "godz_alarmu", "miejscowosc", "sily_srodki",
    "rodzaj_zdarzenia", "godz_wyjazdu", "godz_powrotu", "czas_min",
    "kwartal", "uwagi", "obsada"
]

RODZAJE_ZDARZEN = [
    "MZ - Miejscowe zagrożenie",
    "P - Pożar",
    "AF - Alarm fałszywy",
    "ZAB - Zabezpieczenie rejonu (KP PSP)",
    "C / INNE - Ćwiczenia / inne"
]

SZCZEGOLY_MZ = [
    "Usunięcie powalonego drzewa z drogi lub posesji",
    "Usunięcie połamanych konarów zwisających nad ciągiem komunikacyjnym",
    "Zabezpieczenie zerwanego dachu budynku",
    "Usunięcie uszkodzonych elementów konstrukcyjnych grożących upadkiem (np. rynny, blachy, reklamy)",
    "Zabezpieczenie zerwanej lub zwisającej linii energetycznej",
    "Usunięcie nawisów śnieżnych i sopli z dachu",
    "Odśnieżanie dachu obiektu wielkopowierzchniowego",
    "Wypompowanie wody z zalanej piwnicy lub budynku",
    "Wypompowanie wody z zalanej drogi lub posesji",
    "Udrażnianie zatkanych przepustów i studzienek kanalizacyjnych",
    "Umacnianie i podwyższanie wałów przeciwpowodziowych workami z piaskiem",
    "Ewakuacja ludności oraz mienia z terenów zagrożonych powodzią",
    "Zabezpieczenie miejsca wypadku lub kolizji drogowej",
    "Uwolnienie osoby poszkodowanej zakleszczonej w pojeździe (użycie narzędzi hydraulicznych)",
    "Neutralizacja i sorpcja wycieków płynów eksploatacyjnych z jezdni",
    "Działania ratownicze podczas wypadku kolejowego lub wykolejenia pociągu",
    "Zabezpieczenie miejsca zdarzenia w transporcie lotniczym",
    "Podjęcie osoby tonącej z wody",
    "Podjęcie osoby, pod którą załamał się lód",
    "Poszukiwanie osoby zaginionej na akwenie wodnym (z łodzi lub przez grupę nurkową)",
    "Wydobycie zatopionego pojazdu lub obiektu z wody",
    "Uszczelnienie wycieku substancji niebezpiecznej ze zbiornika lub cysterny",
    "Likwidacja skażenia chemicznego lub biologicznego",
    "Neutralizacja plamy substancji ropopochodnej na rzece lub zbiorniku wodnym",
    "Zabezpieczenie miejsca rozszczelnienia gazociągu lub sieci ciepłowniczej",
    "Pomiar stężenia tlenku węgla (czadu) lub innych gazów w budynku",
    "Przeszukiwanie gruzowiska po zawaleniu się budynku",
    "Stabilizacja naruszonej konstrukcji obiektu budowlanego",
    "Działania po osunięciu się mas ziemnych",
    "Udzielenie kwalifikowanej pierwszej pomocy (KPP) w izolowanym zdarzeniu medycznym (brak wolnego ZRM)",
    "Prowadzenie resuscytacji krążeniowo-oddechowej (RKO) i użycie defibrylatora AED",
    "Pomoc Zespołowi Ratownictwa Medycznego w zniesieniu i transporcie pacjenta do karetki",
    "Siłowe otwarcie mieszkania (na wniosek Policji lub ZRM w celu ratowania życia)",
    "Zabezpieczenie lądowiska dla śmigłowca Lotniczego Pogotowia Ratunkowego (LPR)",
    "Poszukiwanie osoby zaginionej w terenie otwartym lub leśnym",
    "Usunięcie gniazda owadów błonkoskrzydłych (os, szerszeni) stwarzającego zagrożenie",
    "Uwolnienie lub ratowanie uwięzionego zwierzęcia (np. z studni, bagna, lodu)",
]

SZCZEGOLY_POZAR = [
    "Pożar suchych traw / nieużytków",
    "Pożar sadzy w kominie",
    "Pożar budynku mieszkalnego",
    "Pożar budynku gospodarczego (stodoła / obora / garaż)",
    "Pożar lasu / ściółki leśnej",
    "Pożar samochodu / pojazdu",
    "Pożar śmieci / kontenera / wysypiska",
    "Pożar słomy / balotów / zboża na pniu",
    "Pożar budynku użyteczności publicznej",
    "Pożar obiektu przemysłowego / magazynowego",
    "Pożar instalacji fotowoltaicznej",
    "Inny pożar",
]

SZCZEGOLY_ZAB = [
    "Zabezpieczenie rejonu operacyjnego KP PSP w Sokółce",
    "Zabezpieczenie rejonu na czas działań w JRG Sokółka",
    "Zabezpieczenie imprezy masowej / uroczystości",
    "Inne zabezpieczenie rejonu",
]

WSZYSTKIE_SZCZEGOLY = list(dict.fromkeys(SZCZEGOLY_MZ + SZCZEGOLY_POZAR + SZCZEGOLY_ZAB))

NAJCZESCIEJ_UZYWANE = [
    "OSP KSRG Rozedranka Stara",
    "JRG Sokółka",
    "Policja",
]

DOMYSLNE_JEDNOSTKI = [
    "JRG Sokółka",
    "PJRG Sokółka w Dąbrowie Białostockiej",
    "Policja",
    "Zespół Ratownictwa Medycznego (ZRM)",
    "Lotnicze Pogotowie Ratunkowe (LPR)",
    "Pogotowie Gazowe",
    "Pogotowie Energetyczne",
    "Straż Graniczna",
    "Wojska Obrony Terytorialnej (WOT)",
    "Nadleśnictwo / Służba Leśna",
    "Służba Drogowa / Zarząd Dróg",
    "Pomoc Drogowa",
    "Zarządzanie Kryzysowe",
    "Weterynarz / PIW",
    "Sanepid / PSSE",
    "Pogotowie Wodociągowe",
    "Straż Gminna / Miejska",
    "WOPR / Ratownictwo Wodne",
    "Grupa Poszukiwawczo-Ratownicza (GPR)",
    "OSP KSRG Suchowola",
    "OSP KSRG Czerwonka",
    "OSP KSRG Dryga",
    "OSP KSRG Kuźnica",
    "OSP KSRG Starowlany",
    "OSP KSRG Korycin",
    "OSP KSRG Ostra Góra",
    "OSP KSRG Janów",
    "OSP KSRG Szudziałowo",
    "OSP KSRG Zubrzyca Wielka",
    "OSP KSRG Sidra",
    "OSP KSRG Jacowlany",
    "OSP KSRG Nowy Dwór",
    "OSP KSRG Krynki",
    "OSP KSRG Rozedranka Stara",
    "OSP KSRG Kamionka Stara",
    "OSP KSRG Olsza",
    "OSP KSRG Reszkowce",
    "OSP Pokośno",
    "OSP Jatwież Duża",
    "OSP Domuraty",
    "OSP Wólka",
    "OSP Horodnianka",
    "OSP Karpowicze",
    "OSP Saczkowce",
    "OSP Krukowszczyzna",
    "OSP Przystawka",
    "OSP Rudawka",
    "OSP Wierzchlesie",
    "OSP Chwaszczewo",
    "OSP Chilmony",
    "OSP Lipina",
    "OSP Słojniki",
    "OSP Jaczno",
    "OSP Dąbrowa Białostocka",
    "OSP Brzozowo - Kolonia",
    "OSP Ostrowie",
    "OSP Kamienna Stara",
]

# --- FUNKCJE CZYSZCZĄCE DATY, GODZINY I NUMERY Z GOOGLE SHEETS ---
def czysc_date(val) -> str:
    s = str(val or "").strip().lstrip("'")
    if not s or s.lower() == "nan":
        return ""
    if "T" in s and s.endswith("Z"):
        try:
            dt = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S") + timedelta(hours=1)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            return s[:10]
    return s[:10]

def czysc_godzine(val) -> str:
    s = str(val or "").strip().lstrip("'")
    if not s or s.lower() == "nan":
        return ""
    if "T" in s and s.endswith("Z"):
        try:
            t_part = s.split("T")[1][:5]
            return t_part
        except Exception:
            return s
    return s

def normalizuj_godzine(val: str) -> str:
    """Zamienia '0918' -> '09:18', '918' -> '09:18', '9:05' -> '09:05'."""
    s = czysc_godzine(val)
    if not s:
        return ""
    cyfry = re.sub(r"\D", "", s)
    if len(cyfry) == 4:
        return f"{cyfry[:2]}:{cyfry[2:]}"
    if len(cyfry) == 3:
        return f"0{cyfry[0]}:{cyfry[1:]}"
    if ":" in s:
        parts = s.split(":")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            return f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    return s

def czysc_nr_wyjazdu(val) -> str:
    s = str(val or "").strip().lstrip("'")
    if "T" in s and s.endswith("Z"):
        try:
            dt = datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S") + timedelta(hours=1)
            return f"{dt.month}/{dt.year}"
        except Exception:
            return s
    return s

def posortuj_jednostki(lista: list) -> list:
    unikalne = sorted(list(set([str(x).strip() for x in lista if str(x).strip()])))
    top = [x for x in NAJCZESCIEJ_UZYWANE if x in unikalne]
    reszta = [x for x in unikalne if x not in top]
    return top + reszta

def read_sheet(sheet_name: str, expected_cols: list) -> pd.DataFrame:
    resp = requests.get(SCRIPT_URL, params={"sheet": sheet_name}, timeout=20)
    resp.raise_for_status()
    rows = resp.json()
    if isinstance(rows, dict) and "error" in rows:
        return pd.DataFrame(columns=expected_cols)
    if not rows or len(rows) < 2:
        return pd.DataFrame(columns=expected_cols)
    headers = [str(h).strip() for h in rows[0]]
    data = rows[1:]
    df = pd.DataFrame(data, columns=headers)
    for c in expected_cols:
        if c not in df.columns:
            df[c] = ""
    df = df[expected_cols].dropna(how="all")
    if sheet_name == "Wyjazdy" and not df.empty:
        df["nr_wyjazdu"] = df["nr_wyjazdu"].apply(czysc_nr_wyjazdu)
        df["data"] = df["data"].apply(czysc_date)
        df["godz_alarmu"] = df["godz_alarmu"].apply(czysc_godzine)
        df["godz_wyjazdu"] = df["godz_wyjazdu"].apply(czysc_godzine)
        df["godz_powrotu"] = df["godz_powrotu"].apply(czysc_godzine)
    return df

def save_sheet(sheet_name: str, df: pd.DataFrame):
    df_clean = df.fillna("").astype(str).copy()
    if sheet_name == "Wyjazdy":
        for col in ["nr_wyjazdu", "data", "godz_alarmu", "godz_wyjazdu", "godz_powrotu"]:
            if col in df_clean.columns:
                df_clean[col] = df_clean[col].apply(
                    lambda x: f"'{x}" if x and not str(x).startswith("'") else x
                )
    rows = [df_clean.columns.tolist()] + df_clean.values.tolist()
    resp = requests.post(
        SCRIPT_URL,
        json={"sheet": sheet_name, "action": "replace", "rows": rows},
        timeout=20
    )
    resp.raise_for_status()

def oblicz_kwartal(d: date) -> str:
    q = (d.month - 1) // 3 + 1
    return f"Q{q} {d.year}"

def oblicz_czas_min(godz_start: str, godz_koniec: str):
    try:
        gs = normalizuj_godzine(godz_start)
        gk = normalizuj_godzine(godz_koniec)
        if not gs or not gk:
            return None
        t1 = datetime.strptime(gs, "%H:%M")
        t2 = datetime.strptime(gk, "%H:%M")
        diff = t2 - t1
        if diff.total_seconds() < 0:
            diff += timedelta(days=1)
        return int(diff.total_seconds() // 60)
    except Exception:
        return None

def format_czas(minuty) -> str:
    try:
        m = int(float(minuty))
        if m < 0:
            return ""
        dni = m // 1440
        reszta_po_dniach = m % 1440
        godz = reszta_po_dniach // 60
        mins = reszta_po_dniach % 60
        if dni > 0:
            slowo_dni = "dzień" if dni == 1 else "dni"
            return f"{dni} {slowo_dni}, {godz} godz. {mins:02d} min"
        return f"{godz} godz. {mins:02d} min"
    except Exception:
        return ""

def podpowiedz_kolejny_numer(df: pd.DataFrame) -> str:
    biezacy_rok = date.today().year
    if df.empty or "nr_wyjazdu" not in df.columns:
        return f"1/{biezacy_rok}"
    max_nr = 0
    for val in df["nr_wyjazdu"].dropna():
        czysty = czysc_nr_wyjazdu(val)
        m = re.match(r"^\s*(\d+)\s*/\s*(\d{4})\s*$", czysty)
        if m:
            nr, rok = int(m.group(1)), int(m.group(2))
            if rok == biezacy_rok and nr > max_nr:
                max_nr = nr
    return f"{max_nr + 1}/{biezacy_rok}"

def parse_date_safe(val: str) -> date:
    try:
        return datetime.strptime(czysc_date(val)[:10], "%Y-%m-%d").date()
    except Exception:
        return date.today()

def parse_sily_srodki(sily_str: str) -> dict:
    wynik = {}
    if not sily_str:
        return wynik
    for elem in str(sily_str).split(","):
        elem = elem.strip()
        if not elem:
            continue
        m = re.match(r"^(.*?)\s*\((\d+)\)\s*$", elem)
        if m:
            wynik[m.group(1).strip()] = int(m.group(2))
        else:
            wynik[elem] = 1
    return wynik

def pobierz_liste_szczegolow(rodzaj: str) -> list:
    if rodzaj.startswith("MZ"):
        return SZCZEGOLY_MZ
    elif rodzaj.startswith("P"):
        return SZCZEGOLY_POZAR
    elif rodzaj.startswith("ZAB"):
        return SZCZEGOLY_ZAB
    elif rodzaj.startswith("AF"):
        return WSZYSTKIE_SZCZEGOLY
    return []

def zloz_pelny_rodzaj(rodzaj: str, szczegol: str) -> str:
    szczegol = str(szczegol or "").strip()
    if not szczegol:
        return rodzaj
    if rodzaj.startswith("AF"):
        return f"{rodzaj} (według zgłoszenia: {szczegol} — po dojeździe pierwszych służb brak zagrożenia)"
    return f"{rodzaj} ({szczegol})"

def rozdziel_imie_nazwisko(pelne: str):
    parts = str(pelne or "").strip().split(" ", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return parts[0], ""

# --- WCZYTANIE DANYCH ---
df_strazacy = read_sheet("Strazacy", ["imie_nazwisko"])
df_strazacy = df_strazacy[df_strazacy["imie_nazwisko"].astype(str).str.strip() != ""]
lista_strazakow = sorted(df_strazacy["imie_nazwisko"].astype(str).unique().tolist())

df_jednostki = read_sheet("Jednostki", ["nazwa_jednostki"])
df_jednostki = df_jednostki[df_jednostki["nazwa_jednostki"].astype(str).str.strip() != ""]
if df_jednostki.empty:
    df_jednostki = pd.DataFrame({"nazwa_jednostki": sorted(list(set(DOMYSLNE_JEDNOSTKI)))})
    try:
        save_sheet("Jednostki", df_jednostki)
    except Exception:
        pass
lista_jednostek = posortuj_jednostki(df_jednostki["nazwa_jednostki"].astype(str).tolist())

df_wyjazdy = read_sheet("Wyjazdy", COLS_WYJAZDY)

if "edit_idx" not in st.session_state:
    st.session_state["edit_idx"] = None
if "delete_idx" not in st.session_state:
    st.session_state["delete_idx"] = None

# --- MENU BOCZNE ---
st.sidebar.markdown("## 🚒 Menu OSP")
MENU_OPCJE = [
    "➕ Nowy wyjazd",
    "🕒 Uzupełnij po kwartale",
    "🏆 Rankingi",
    "👨‍🚒 Baza strażaków",
    "🚒 Baza jednostek",
    "📊 Wyjazdy i Eksport"
]
wybrana_sekcja = st.sidebar.radio("Wybierz sekcję:", MENU_OPCJE, label_visibility="collapsed")
auto_zwijaj_menu()

st.title("🚒 Dziennik wyjazdów OSP KSRG Stara Rozedranka")

# --- 1: NOWY WYJAZD ---
if wybrana_sekcja == "➕ Nowy wyjazd":
    sugerowany_nr = podpowiedz_kolejny_numer(df_wyjazdy)

    st.markdown('<div class="kafelek">📋 DANE PODSTAWOWE ZDARZENIA</div>', unsafe_allow_html=True)
    with st.container(border=True):
        col1, col2 = st.columns(2)
        with col1:
            nr_wyjazdu = st.text_input("Numer wyjazdu", value=sugerowany_nr, key=f"nowy_nr_{sugerowany_nr}")
            data_wyjazdu = st.date_input("Data", value=date.today(), key="nowy_data")
        with col2:
            miejscowosc = st.text_input("Miejscowość", key="nowy_miejsc")
            uwagi = st.text_input("Uwagi (opcjonalnie)", key="nowy_uwagi")

        cr1, cr2 = st.columns(2)
        with cr1:
            rodzaj = st.selectbox("Rodzaj zdarzenia", options=RODZAJE_ZDARZEN, key="nowy_rodzaj")
        with cr2:
            lista_sz = pobierz_liste_szczegolow(rodzaj)
            wybrany_szczegol = ""
            if lista_sz:
                etykieta = "Według zgłoszenia (alarm fałszywy):" if rodzaj.startswith("AF") else f"Szczegół ({rodzaj.split(' - ')[0]}):"
                tryb = st.radio(
                    f"Sposób wpisania ({etykieta})",
                    ["Wybierz z listy", "Wpisz własne"],
                    horizontal=True,
                    key=f"tryb_sz_{rodzaj}"
                )
                if tryb == "Wybierz z listy":
                    wybrany_szczegol = st.selectbox(
                        etykieta,
                        options=[""] + lista_sz,
                        index=0,
                        placeholder="Scrolluj lub zacznij wpisywać...",
                        key=f"sz_lista_{rodzaj}"
                    )
                else:
                    wybrany_szczegol = st.text_input(
                        f"Wpisz własny opis ({etykieta})",
                        placeholder="Np. konkretny rodzaj zdarzenia...",
                        key=f"sz_wlasny_{rodzaj}"
                    )
                if rodzaj.startswith("AF") and wybrany_szczegol:
                    st.caption(f"Zapisze się jako: *według zgłoszenia: {wybrany_szczegol} — po dojeździe pierwszych służb brak zagrożenia*")
            else:
                wybrany_szczegol = st.text_input("Opis ćwiczeń / inne (opcjonalnie)", key="sz_inne")

    st.markdown('<div class="kafelek">⏱️ CZASY (ALARM / WYJAZD / POWRÓT)</div>', unsafe_allow_html=True)
    with st.container(border=True):
        ct1, ct2, ct3 = st.columns(3)
        with ct1:
            godz_alarmu = st.text_input("Godzina zaalarmowania", placeholder="np. 0905 lub 09:05", key="nowy_alarm")
        with ct2:
            godz_wyjazdu = st.text_input("Godzina wyjazdu", value="", placeholder="np. 0918 lub 09:18", key="nowy_wyj")
        with ct3:
            godz_powrotu = st.text_input("Godzina powrotu", value="", placeholder="np. 1022 lub 10:22", key="nowy_pow")
        st.caption("Wpisz same 4 cyfry bez dwukropka (np. 0918) — dwukropek doda się automatycznie przy zapisie. Z dwukropkiem też działa.")

    st.markdown('<div class="kafelek">👨‍🚒 OBSADA WOZU</div>', unsafe_allow_html=True)
    with st.container(border=True):
        obsada = st.multiselect(
            "Wybierz strażaków jadących na akcję:",
            options=lista_strazakow,
            placeholder="Kliknij, aby wybrać strażaków...",
            key="nowy_obsada"
        )

    st.markdown('<div class="kafelek">🚒 SIŁY I ŚRODKI NA MIEJSCU ZDARZENIA</div>', unsafe_allow_html=True)
    with st.container(border=True):
        wybrane_jednostki = st.multiselect(
            "Wpisz siły i środki",
            options=lista_jednostek,
            placeholder="Wpisz siły i środki (po kliknięciu 3 najczęstsze u góry)",
            key="nowy_jednostki_wybor"
        )

        jednostki_z_liczba = []
        if wybrane_jednostki:
            cols_j = st.columns(min(len(wybrane_jednostki), 3))
            for i, jed in enumerate(wybrane_jednostki):
                with cols_j[i % 3]:
                    ilosc = st.number_input(
                        f"Liczba wozów: {jed}",
                        min_value=1,
                        max_value=20,
                        value=1,
                        step=1,
                        key=f"ilosc_nowy_{jed}"
                    )
                    jednostki_z_liczba.append(f"{jed} ({ilosc})")

        with st.expander("➕ Nie ma jednostki na liście? Dodaj ją do stałej bazy"):
            cd1, cd2 = st.columns([3, 1])
            with cd1:
                nowa_jed_szybko = st.text_input("Nazwa nowej jednostki", placeholder="np. OSP Czarna Białostocka", key="szybka_jed")
            with cd2:
                st.write("")
                if st.button("Dodaj do bazy", key="btn_szybka_jed", use_container_width=True):
                    nj = nowa_jed_szybko.strip()
                    if not nj:
                        st.warning("Wpisz nazwę jednostki.")
                    elif nj in lista_jednostek:
                        st.info("Ta jednostka jest już w bazie.")
                    else:
                        updated_j = pd.concat(
                            [df_jednostki, pd.DataFrame([{"nazwa_jednostki": nj}])],
                            ignore_index=True
                        )
                        save_sheet("Jednostki", updated_j)
                        st.success(f"Dodano do stałej bazy: {nj}")
                        st.rerun()

    st.write("")
    if st.button("💾 ZAPISZ WYJAZD", type="primary", use_container_width=True):
        if not nr_wyjazdu or not miejscowosc:
            st.warning("Wpisz przynajmniej numer wyjazdu i miejscowość.")
        else:
            g_al = normalizuj_godzine(godz_alarmu)
            g_wy = normalizuj_godzine(godz_wyjazdu)
            g_po = normalizuj_godzine(godz_powrotu)

            czas_min = ""
            if g_wy and g_po:
                wynik = oblicz_czas_min(g_wy, g_po)
                if wynik is not None:
                    czas_min = wynik

            czas_wyjazdu_min = oblicz_czas_min(g_al, g_wy)
            pelny_rodzaj = zloz_pelny_rodzaj(rodzaj, wybrany_szczegol)

            nowy = pd.DataFrame([{
                "nr_wyjazdu": nr_wyjazdu.strip(),
                "data": data_wyjazdu.strftime("%Y-%m-%d"),
                "godz_alarmu": g_al,
                "miejscowosc": miejscowosc.strip(),
                "sily_srodki": ", ".join(jednostki_z_liczba),
                "rodzaj_zdarzenia": pelny_rodzaj,
                "godz_wyjazdu": g_wy,
                "godz_powrotu": g_po,
                "czas_min": czas_min,
                "kwartal": oblicz_kwartal(data_wyjazdu),
                "uwagi": uwagi.strip(),
                "obsada": ", ".join(obsada)
            }])
            updated = pd.concat([df_wyjazdy, nowy], ignore_index=True)
            save_sheet("Wyjazdy", updated)

            msg = f"Zapisano wyjazd nr {nr_wyjazdu}!"
            if czas_wyjazdu_min is not None:
                msg += f" Czas wyjazdu od alarmu: {czas_wyjazdu_min} min."
            st.success(msg)
            st.rerun()

# --- 2: UZUPEŁNIANIE PO KWARTALE ---
elif wybrana_sekcja == "🕒 Uzupełnij po kwartale":
    st.markdown('<div class="kafelek">🕒 WYJAZDY BEZ WPISANEJ GODZINY POWROTU</div>', unsafe_allow_html=True)
    brakujace = df_wyjazdy[
        df_wyjazdy["godz_powrotu"].isna() | (df_wyjazdy["godz_powrotu"].astype(str).str.strip() == "")
    ]

    if brakujace.empty:
        st.info("Wszystkie wyjazdy mają już uzupełnione godziny.")
    else:
        opcje = {
            f"{row['nr_wyjazdu']} | {row['data']} | {row['miejscowosc']} ({row['rodzaj_zdarzenia']})": idx
            for idx, row in brakujace.iterrows()
        }
        wybrany_opis = st.selectbox("Wybierz wyjazd do uzupełnienia:", list(opcje.keys()))
        idx = opcje[wybrany_opis]
        wiersz = df_wyjazdy.loc[idx]

        st.write(f"**Zaalarmowanie:** {wiersz['godz_alarmu']} | **Obsada:** {wiersz['obsada']}")

        with st.form("form_uzupelnij"):
            c1, c2 = st.columns(2)
            with c1:
                g_wyj = st.text_input("Godzina wyjazdu", value=str(wiersz["godz_wyjazdu"] or ""), placeholder="np. 0918 lub 09:18")
            with c2:
                g_pow = st.text_input("Godzina powrotu", value=str(wiersz["godz_powrotu"] or ""), placeholder="np. 1022 lub 10:22")

            if st.form_submit_button("Zapisz godziny i policz czas", type="primary", use_container_width=True):
                g_wyj_n = normalizuj_godzine(g_wyj)
                g_pow_n = normalizuj_godzine(g_pow)
                minuty = oblicz_czas_min(g_wyj_n, g_pow_n)
                if minuty is None:
                    st.error("Wpisz godziny w formacie 0918 lub 09:18.")
                else:
                    df_wyjazdy.at[idx, "godz_wyjazdu"] = g_wyj_n
                    df_wyjazdy.at[idx, "godz_powrotu"] = g_pow_n
                    df_wyjazdy.at[idx, "czas_min"] = minuty
                    save_sheet("Wyjazdy", df_wyjazdy)
                    czas_do_wyjazdu = oblicz_czas_min(wiersz["godz_alarmu"], g_wyj_n)
                    info_extra = f" | Czas wyjazdu od alarmu: {czas_do_wyjazdu} min" if czas_do_wyjazdu is not None else ""
                    st.success(f"Zapisano! Czas trwania akcji: {format_czas(minuty)}{info_extra}")
                    st.rerun()

# --- 3: RANKINGI ---
elif wybrana_sekcja == "🏆 Rankingi":
    st.markdown('<div class="kafelek">🏆 STATYSTYKI I RANKINGI</div>', unsafe_allow_html=True)
    if df_wyjazdy.empty:
        st.info("Brak zapisanych wyjazdów do wygenerowania rankingów.")
    else:
        kwartaly_r = ["Wszystkie"] + sorted(df_wyjazdy["kwartal"].dropna().astype(str).unique().tolist())
        wybrany_qr = st.selectbox("Filtruj rankingi po kwartale:", kwartaly_r, key="filtr_ranking")

        dane_r = df_wyjazdy.copy()
        if wybrany_qr != "Wszystkie":
            dane_r = dane_r[dane_r["kwartal"] == wybrany_qr]

        liczba_wyjazdow_strazak = {}
        suma_minut_strazak = {}

        for _, r in dane_r.iterrows():
            obs = str(r["obsada"] or "")
            osoby = [o.strip() for o in obs.split(",") if o.strip()]
            try:
                mins = int(float(r["czas_min"]))
            except Exception:
                mins = 0
            for osoba in osoby:
                liczba_wyjazdow_strazak[osoba] = liczba_wyjazdow_strazak.get(osoba, 0) + 1
                suma_minut_strazak[osoba] = suma_minut_strazak.get(osoba, 0) + mins

        if liczba_wyjazdow_strazak:
            top3 = sorted(liczba_wyjazdow_strazak.items(), key=lambda x: (-x[1], x[0]))[:3]
            m1 = top3[0] if len(top3) > 0 else ("—", 0)
            m2 = top3[1] if len(top3) > 1 else ("—", 0)
            m3 = top3[2] if len(top3) > 2 else ("—", 0)

            im1, naz1 = rozdziel_imie_nazwisko(m1[0])
            im2, naz2 = rozdziel_imie_nazwisko(m2[0])
            im3, naz3 = rozdziel_imie_nazwisko(m3[0])

            st.markdown('<div class="kafelek">🥇 PODIUM — NAJWIĘCEJ WYJAZDÓW</div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown(f"""
                <div class="podium-wrap">
                    <div class="podium-col">
                        <div class="podium-name"><span class="imie">{im2}</span><span class="nazwisko">{naz2}</span></div>
                        <div class="podium-step step-2">2</div>
                        <div class="podium-count">{m2[1]} akcji</div>
                    </div>
                    <div class="podium-col">
                        <div class="podium-name"><span class="imie">{im1}</span><span class="nazwisko">{naz1}</span></div>
                        <div class="podium-step step-1">1</div>
                        <div class="podium-count">{m1[1]} akcji</div>
                    </div>
                    <div class="podium-col">
                        <div class="podium-name"><span class="imie">{im3}</span><span class="nazwisko">{naz3}</span></div>
                        <div class="podium-step step-3">3</div>
                        <div class="podium-count">{m3[1]} akcji</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("### 📊 Wyjazdy i łączny czas według kategorii")
        dane_r["kat_glowna"] = dane_r["rodzaj_zdarzenia"].fillna("Brak").apply(lambda x: str(x).split(" (")[0])
        dane_r["czas_num"] = pd.to_numeric(dane_r["czas_min"], errors="coerce").fillna(0).astype(int)

        kategorie_stats = (
            dane_r.groupby("kat_glowna", as_index=False)
            .agg(Liczba_wyjazdow=("nr_wyjazdu", "count"), Suma_minut=("czas_num", "sum"))
            .sort_values(by=["Liczba_wyjazdow", "Suma_minut"], ascending=False)
        )
        kategorie_stats["Łączny czas akcji"] = kategorie_stats["Suma_minut"].apply(format_czas)
        kategorie_stats = kategorie_stats.rename(columns={
            "kat_glowna": "Kategoria zdarzenia",
            "Liczba_wyjazdow": "Liczba wyjazdów"
        })[["Kategoria zdarzenia", "Liczba wyjazdów", "Łączny czas akcji"]]
        st.dataframe(kategorie_stats, use_container_width=True, hide_index=True)

        st.markdown("### 🔍 Szczegółowo: liczba wyjazdów i łączny czas akcji")
        szczegoly_stats = (
            dane_r.groupby("rodzaj_zdarzenia", as_index=False)
            .agg(Liczba_wyjazdow=("nr_wyjazdu", "count"), Suma_minut=("czas_num", "sum"))
            .sort_values(by=["Suma_minut", "Liczba_wyjazdow"], ascending=False)
        )
        szczegoly_stats["Łączny czas akcji"] = szczegoly_stats["Suma_minut"].apply(format_czas)
        szczegoly_stats = szczegoly_stats.rename(columns={
            "rodzaj_zdarzenia": "Rodzaj zdarzenia (ze szczegółem)",
            "Liczba_wyjazdow": "Liczba wyjazdów"
        })[["Rodzaj zdarzenia (ze szczegółem)", "Liczba wyjazdów", "Łączny czas akcji"]]
        st.dataframe(szczegoly_stats, use_container_width=True, hide_index=True)

        col_r1, col_r2 = st.columns(2)
        with col_r1:
            st.markdown("### 🥇 Ranking: najwięcej wyjazdów")
            if liczba_wyjazdow_strazak:
                df_rank_wyj = pd.DataFrame([
                    {"Strażak": k, "Liczba wyjazdów": v}
                    for k, v in sorted(liczba_wyjazdow_strazak.items(), key=lambda x: x[1], reverse=True)
                ])
                df_rank_wyj.insert(0, "Miejsce", range(1, len(df_rank_wyj) + 1))
                st.dataframe(df_rank_wyj, use_container_width=True, hide_index=True)
            else:
                st.info("Brak przypisanych obsad.")
        with col_r2:
            st.markdown("### ⏱️ Ranking: najwięcej czasu na akcji")
            if suma_minut_strazak:
                df_rank_czas = pd.DataFrame([
                    {"Strażak": k, "Czas na akcjach": format_czas(v)}
                    for k, v in sorted(suma_minut_strazak.items(), key=lambda x: x[1], reverse=True)
                ])
                df_rank_czas.insert(0, "Miejsce", range(1, len(df_rank_czas) + 1))
                st.dataframe(df_rank_czas, use_container_width=True, hide_index=True)
            else:
                st.info("Brak policzonego czasu.")

# --- 4: BAZA STRAŻAKÓW ---
elif wybrana_sekcja == "👨‍🚒 Baza strażaków":
    st.markdown('<div class="kafelek">👨‍🚒 BAZA STRAŻAKÓW (IMIĘ I NAZWISKO)</div>', unsafe_allow_html=True)
    with st.form("form_strazak", clear_on_submit=True):
        nowy_strazak = st.text_input("Imię i nazwisko")
        if st.form_submit_button("Dodaj do bazy", type="primary", use_container_width=True):
            imie = nowy_strazak.strip()
            if not imie:
                st.warning("Wpisz imię i nazwisko.")
            elif imie in lista_strazakow:
                st.warning("Ta osoba jest już w bazie.")
            else:
                updated_s = pd.concat(
                    [df_strazacy, pd.DataFrame([{"imie_nazwisko": imie}])],
                    ignore_index=True
                )
                save_sheet("Strazacy", updated_s)
                st.success(f"Dodano: {imie}")
                st.rerun()

    st.divider()
    st.write(f"**Liczba strażaków w bazie:** {len(lista_strazakow)}")
    st.dataframe(df_strazacy, use_container_width=True, hide_index=True)

    if lista_strazakow:
        do_usuniecia = st.selectbox("Usuń strażaka z bazy:", ["-- wybierz --"] + lista_strazakow)
        if st.button("Usuń wybraną osobę", use_container_width=True) and do_usuniecia != "-- wybierz --":
            updated_s = df_strazacy[df_strazacy["imie_nazwisko"] != do_usuniecia]
            save_sheet("Strazacy", updated_s)
            st.success(f"Usunięto: {do_usuniecia}")
            st.rerun()

# --- 5: BAZA JEDNOSTEK ---
elif wybrana_sekcja == "🚒 Baza jednostek":
    st.markdown('<div class="kafelek">🚒 BAZA SIŁ I ŚRODKÓW (JEDNOSTKI I SŁUŻBY)</div>', unsafe_allow_html=True)

    with st.form("form_jednostka", clear_on_submit=True):
        nowa_jed = st.text_input("Nazwa nowej jednostki / służby", placeholder="np. OSP Czarna Białostocka")
        if st.form_submit_button("Dodaj jednostkę do bazy", type="primary", use_container_width=True):
            nj = nowa_jed.strip()
            if not nj:
                st.warning("Wpisz nazwę jednostki.")
            elif nj in lista_jednostek:
                st.warning("Ta jednostka jest już w bazie.")
            else:
                updated_j = pd.concat(
                    [df_jednostki, pd.DataFrame([{"nazwa_jednostki": nj}])],
                    ignore_index=True
                )
                save_sheet("Jednostki", updated_j)
                st.success(f"Dodano: {nj}")
                st.rerun()

    st.divider()
    st.write(f"**Liczba jednostek w bazie:** {len(lista_jednostek)}")
    st.dataframe(df_jednostki, use_container_width=True, hide_index=True)

    if lista_jednostek:
        jed_do_usuniecia = st.selectbox("Usuń jednostkę z bazy:", ["-- wybierz --"] + lista_jednostek)
        if st.button("Usuń wybraną jednostkę", use_container_width=True) and jed_do_usuniecia != "-- wybierz --":
            updated_j = df_jednostki[df_jednostki["nazwa_jednostki"] != jed_do_usuniecia]
            save_sheet("Jednostki", updated_j)
            st.success(f"Usunięto: {jed_do_usuniecia}")
            st.rerun()

    with st.expander("⚠️ Opcje awaryjne (przywrócenie listy domyślnej)"):
        st.caption("Ten przycisk usuwa ręcznie dopisane jednostki i wgrywa od nowa czystą listę KP PSP Sokółka + służby.")
        if st.button("🔄 Przywróć oficjalną listę (KP PSP Sokółka + służby)"):
            df_reset = pd.DataFrame({"nazwa_jednostki": sorted(list(set(DOMYSLNE_JEDNOSTKI)))})
            save_sheet("Jednostki", df_reset)
            st.success("Zaktualizowano bazę jednostek!")
            st.rerun()

# --- 6: WYJAZDY, EDYCJA, USUWANIE I EKSPORT ---
elif wybrana_sekcja == "📊 Wyjazdy i Eksport":
    st.markdown('<div class="kafelek">📊 ZESTAWIENIE WYJAZDÓW</div>', unsafe_allow_html=True)
    if df_wyjazdy.empty:
        st.info("Brak zapisanych wyjazdów.")
    else:
        if st.session_state["edit_idx"] is not None and st.session_state["edit_idx"] in df_wyjazdy.index:
            e_idx = st.session_state["edit_idx"]
            e_row = df_wyjazdy.loc[e_idx]
            st.markdown(f'<div class="kafelek">✏️ EDYCJA WYJAZDU: {e_row["nr_wyjazdu"]}</div>', unsafe_allow_html=True)

            ec1, ec2, ec3 = st.columns(3)
            with ec1:
                e_nr = st.text_input("Numer wyjazdu", value=str(e_row["nr_wyjazdu"]), key="e_nr")
                e_data = st.date_input("Data", value=parse_date_safe(e_row["data"]), key="e_data")
            with ec2:
                e_miejsc = st.text_input("Miejscowość", value=str(e_row["miejscowosc"]), key="e_miejsc")
                e_uwagi = st.text_input("Uwagi", value=str(e_row["uwagi"]), key="e_uwagi")
            with ec3:
                e_rodzaj_tekst = st.text_input("Rodzaj zdarzenia (pełny opis)", value=str(e_row["rodzaj_zdarzenia"]), key="e_rodzaj")

            akt_obsada = [o.strip() for o in str(e_row["obsada"] or "").split(",") if o.strip()]
            wszystkie_opcje = sorted(list(set(lista_strazakow + akt_obsada)))
            e_obsada = st.multiselect("Obsada wozu", options=wszystkie_opcje, default=akt_obsada, key=f"e_obs_{e_idx}")

            akt_sily_dict = parse_sily_srodki(e_row["sily_srodki"])
            wszystkie_jed_opcje = posortuj_jednostki(lista_jednostek + list(akt_sily_dict.keys()))
            e_jed_wybrane = st.multiselect(
                "Siły i środki na miejscu:",
                options=wszystkie_jed_opcje,
                default=list(akt_sily_dict.keys()),
                key=f"e_jed_{e_idx}"
            )
            e_sily_lista = []
            if e_jed_wybrane:
                ecols_j = st.columns(min(len(e_jed_wybrane), 3))
                for i, jed in enumerate(e_jed_wybrane):
                    with ecols_j[i % 3]:
                        e_ilosc = st.number_input(
                            f"Liczba wozów: {jed}",
                            min_value=1,
                            max_value=20,
                            value=akt_sily_dict.get(jed, 1),
                            step=1,
                            key=f"e_ilosc_{e_idx}_{jed}"
                        )
                        e_sily_lista.append(f"{jed} ({e_ilosc})")

            ec4, ec5, ec6 = st.columns(3)
            with ec4:
                e_alarm = st.text_input("Godzina zaalarmowania", value=str(e_row["godz_alarmu"]), placeholder="np. 0905 lub 09:05", key="e_alarm")
            with ec5:
                e_wyj = st.text_input("Godzina wyjazdu", value=str(e_row["godz_wyjazdu"]), placeholder="np. 0918 lub 09:18", key="e_wyj")
            with ec6:
                e_pow = st.text_input("Godzina powrotu", value=str(e_row["godz_powrotu"]), placeholder="np. 1022 lub 10:22", key="e_pow")

            b1, b2 = st.columns(2)
            with b1:
                if st.button("💾 Zapisz zmiany", type="primary", use_container_width=True):
                    e_al_n = normalizuj_godzine(e_alarm)
                    e_wy_n = normalizuj_godzine(e_wyj)
                    e_po_n = normalizuj_godzine(e_pow)

                    czas_min = ""
                    if e_wy_n and e_po_n:
                        w = oblicz_czas_min(e_wy_n, e_po_n)
                        if w is not None:
                            czas_min = w
                    df_wyjazdy.at[e_idx, "nr_wyjazdu"] = e_nr.strip()
                    df_wyjazdy.at[e_idx, "data"] = e_data.strftime("%Y-%m-%d")
                    df_wyjazdy.at[e_idx, "godz_alarmu"] = e_al_n
                    df_wyjazdy.at[e_idx, "miejscowosc"] = e_miejsc.strip()
                    df_wyjazdy.at[e_idx, "sily_srodki"] = ", ".join(e_sily_lista)
                    df_wyjazdy.at[e_idx, "rodzaj_zdarzenia"] = e_rodzaj_tekst.strip()
                    df_wyjazdy.at[e_idx, "godz_wyjazdu"] = e_wy_n
                    df_wyjazdy.at[e_idx, "godz_powrotu"] = e_po_n
                    df_wyjazdy.at[e_idx, "czas_min"] = czas_min
                    df_wyjazdy.at[e_idx, "kwartal"] = oblicz_kwartal(e_data)
                    df_wyjazdy.at[e_idx, "uwagi"] = e_uwagi.strip()
                    df_wyjazdy.at[e_idx, "obsada"] = ", ".join(e_obsada)
                    save_sheet("Wyjazdy", df_wyjazdy)
                    st.session_state["edit_idx"] = None
                    st.success("Zaktualizowano wyjazd!")
                    st.rerun()
            with b2:
                if st.button("Anuluj", use_container_width=True):
                    st.session_state["edit_idx"] = None
                    st.rerun()

            st.divider()

        kwartaly = ["Wszystkie"] + sorted(df_wyjazdy["kwartal"].dropna().astype(str).unique().tolist())
        wybrany_q = st.selectbox("Filtruj po kwartale:", kwartaly)

        widok = df_wyjazdy.copy()
        if wybrany_q != "Wszystkie":
            widok = widok[widok["kwartal"] == wybrany_q]

        widok["czas_wyjazdu_min"] = widok.apply(
            lambda r: oblicz_czas_min(r["godz_alarmu"], r["godz_wyjazdu"]), axis=1
        )
        widok["czas_wyjazdu_min"] = widok["czas_wyjazdu_min"].apply(
            lambda x: f"{int(x)} min" if pd.notna(x) else ""
        )
        widok["czas_akcji"] = widok["czas_min"].apply(format_czas)

        st.metric("Liczba wyjazdów", len(widok))

        for idx, row in widok.iloc[::-1].iterrows():
            with st.container(border=True):
                c_info, c_edit, c_del = st.columns([5, 1.2, 1])
                with c_info:
                    wyjazd_info = f"  |  <span style='color:#ffab40;'>Wyjazd po alarmie:</span> <b>{row['czas_wyjazdu_min']}</b>" if row['czas_wyjazdu_min'] else ""
                    akcja_info = f"  |  <span style='color:#69f0ae;'>Czas akcji:</span> <b>{row['czas_akcji']}</b>" if row['czas_akcji'] else ""
                    st.markdown(f"""
                    <div style="font-size:1.1rem; font-weight:800; color:#ffffff; margin-bottom:6px; border-bottom:1px solid #333; padding-bottom:4px;">
                        <span style="color:#ff5252;">{row['nr_wyjazdu']}</span>  |  {row['data']}  |  {row['miejscowosc']}
                    </div>
                    <div style="line-height:1.65; font-size:0.95rem;">
                        <span style="color:#ffb74d; font-weight:700;">Rodzaj zdarzenia:</span> <b>{row['rodzaj_zdarzenia']}</b><br>
                        <span style="color:#64b5f6; font-weight:700;">Obsada:</span> {row['obsada'] or '—'}<br>
                        <span style="color:#e57373; font-weight:700;">Siły i środki:</span> {row['sily_srodki'] or '—'}<br>
                        <span style="color:#b0bec5; font-weight:700;">Czasy:</span>
                        Alarm: <b>{row['godz_alarmu'] or '—'}</b>  | 
                        Wyjazd: <b>{row['godz_wyjazdu'] or '—'}</b>  | 
                        Powrót: <b>{row['godz_powrotu'] or '—'}</b>{wyjazd_info}{akcja_info}
                    </div>
                    """, unsafe_allow_html=True)
                with c_edit:
                    if st.button("✏️ Edytuj", key=f"edit_{idx}", use_container_width=True):
                        st.session_state["edit_idx"] = idx
                        st.session_state["delete_idx"] = None
                        st.rerun()
                with c_del:
                    if st.button("🗑️", key=f"del_{idx}", help="Usuń wyjazd", use_container_width=True):
                        st.session_state["delete_idx"] = idx
                        st.rerun()

                # Drugie potwierdzenie przed usunięciem
                if st.session_state["delete_idx"] == idx:
                    st.warning(f"Czy na pewno chcesz usunąć wyjazd **{row['nr_wyjazdu']}** ({row['miejscowosc']})?")
                    cd_tak, cd_nie = st.columns(2)
                    with cd_tak:
                        if st.button("✅ Tak, usuń", key=f"confirm_del_{idx}", type="primary", use_container_width=True):
                            updated_df = df_wyjazdy.drop(index=idx).reset_index(drop=True)
                            save_sheet("Wyjazdy", updated_df)
                            st.session_state["delete_idx"] = None
                            st.success(f"Usunięto wyjazd {row['nr_wyjazdu']}.")
                            st.rerun()
                    with cd_nie:
                        if st.button("❌ Nie, anuluj", key=f"cancel_del_{idx}", use_container_width=True):
                            st.session_state["delete_idx"] = None
                            st.rerun()

        st.divider()
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            csv = widok.to_csv(index=False, sep=";").encode("utf-8-sig")
            st.download_button(
                "📥 Pobierz jako CSV (otwiera się w Excelu)",
                data=csv,
                file_name=f"wyjazdy_osp_{wybrany_q.replace(' ', '_')}.csv",
                mime="text/csv",
                use_container_width=True
            )
        with col_d2:
            excel_ok = False
            for silnik in ("xlsxwriter", "openpyxl"):
                try:
                    buf = BytesIO()
                    with pd.ExcelWriter(buf, engine=silnik) as writer:
                        widok.to_excel(writer, index=False, sheet_name="Wyjazdy")
                    st.download_button(
                        "📥 Pobierz jako Excel (.xlsx)",
                        data=buf.getvalue(),
                        file_name=f"wyjazdy_osp_{wybrany_q.replace(' ', '_')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True
                    )
                    excel_ok = True
                    break
                except ModuleNotFoundError:
                    continue
            if not excel_ok:
                st.info("Użyj przycisku obok (CSV z separatorem `;` — otwiera się od razu w polskim Excelu w kolumnach).")
