import streamlit as st
import pandas as pd
import requests
import re
from datetime import datetime, date, timedelta
from io import BytesIO

st.set_page_config(
    page_title="Dziennik wyjazdów OSP KSRG Stara Rozedranka",
    page_icon="🚒",
    layout="wide"
)

# --- LOGOWANIE NA HASŁO Z st.secrets ---
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    if st.session_state["authenticated"]:
        return True

    st.title("🚒 Dziennik wyjazdów OSP KSRG Stara Rozedranka")
    pwd = st.text_input("Podaj hasło dostępu:", type="password")
    if st.button("Zaloguj"):
        if pwd == st.secrets["app_password"]:
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Nieprawidłowe hasło.")
    return False

if not check_password():
    st.stop()

# --- POŁĄCZENIE Z GOOGLE SHEETS (APPS SCRIPT) ---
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

DOMYSLNE_JEDNOSTKI = [
    # Najczęściej używane / PSP i służby współdziałające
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
    # Jednostki OSP KSRG (wykaz KP PSP Sokółka)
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
    # Jednostki OSP niewłączone do KSRG (wykaz KP PSP Sokółka)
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

NAJCZESCIEJ_UZYWANE = [
    "OSP KSRG Rozedranka Stara",
    "JRG Sokółka",
    "Policja",
]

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
    return df[expected_cols].dropna(how="all")

def save_sheet(sheet_name: str, df: pd.DataFrame):
    df_clean = df.fillna("").astype(str)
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
        if not godz_start or not godz_koniec:
            return None
        t1 = datetime.strptime(str(godz_start).strip(), "%H:%M")
        t2 = datetime.strptime(str(godz_koniec).strip(), "%H:%M")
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
    for val in df["nr_wyjazdu"].dropna().astype(str):
        m = re.match(r"^\s*(\d+)\s*/\s*(\d{4})\s*$", val)
        if m:
            nr, rok = int(m.group(1)), int(m.group(2))
            if rok == biezacy_rok and nr > max_nr:
                max_nr = nr
    return f"{max_nr + 1}/{biezacy_rok}"

def parse_date_safe(val: str) -> date:
    try:
        return datetime.strptime(str(val).strip()[:10], "%Y-%m-%d").date()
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

# --- WCZYTANIE DANYCH ---
df_strazacy = read_sheet("Strazacy", ["imie_nazwisko"])
df_strazacy = df_strazacy[df_strazacy["imie_nazwisko"].astype(str).str.strip() != ""]
lista_strazakow = sorted(df_strazacy["imie_nazwisko"].astype(str).unique().tolist())

df_jednostki = read_sheet("Jednostki", ["nazwa_jednostki"])
df_jednostki = df_jednostki[df_jednostki["nazwa_jednostki"].astype(str).str.strip() != ""]
if df_jednostki.empty:
    lista_jednostek_init = sorted(list(set(DOMYSLNE_JEDNOSTKI)))
    df_jednostki = pd.DataFrame({"nazwa_jednostki": lista_jednostek_init})
    try:
        save_sheet("Jednostki", df_jednostki)
    except Exception:
        pass
lista_jednostek = sorted(df_jednostki["nazwa_jednostki"].astype(str).unique().tolist())

df_wyjazdy = read_sheet("Wyjazdy", COLS_WYJAZDY)

if "edit_idx" not in st.session_state:
    st.session_state["edit_idx"] = None
if "nowy_jednostki_wybor" not in st.session_state:
    st.session_state["nowy_jednostki_wybor"] = []

st.title("🚒 Dziennik wyjazdów OSP KSRG Stara Rozedranka")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "➕ Nowy wyjazd",
    "🕒 Uzupełnij po kwartale",
    "🏆 Rankingi",
    "👨‍🚒 Baza strażaków",
    "🚒 Baza jednostek",
    "📊 Wyjazdy i Eksport"
])

# --- ZAKŁADKA 1: NOWY WYJAZD ---
with tab1:
    st.subheader("Karta wyjazdowa")
    sugerowany_nr = podpowiedz_kolejny_numer(df_wyjazdy)

    with st.expander("➕ Nie ma jakiejś jednostki na liście? Dodaj ją tutaj (np. OSP spoza powiatu)"):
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

    col1, col2, col3 = st.columns(3)
    with col1:
        nr_wyjazdu = st.text_input("Numer wyjazdu", value=sugerowany_nr, key="nowy_nr")
        data_wyjazdu = st.date_input("Data", value=date.today(), key="nowy_data")
        rodzaj = st.selectbox("Rodzaj zdarzenia", options=RODZAJE_ZDARZEN, key="nowy_rodzaj")
    with col2:
        godz_alarmu = st.text_input("Godzina zaalarmowania (GG:MM)", placeholder="np. 14:25", key="nowy_alarm")
        miejscowosc = st.text_input("Miejscowość", key="nowy_miejsc")
    with col3:
        uwagi = st.text_input("Uwagi (opcjonalnie)", key="nowy_uwagi")

    # Wybór sił i środków + 3 szybkie przyciski + liczba wozów
    st.markdown("**Siły i środki na miejscu**")
    st.caption("Szybkie dodawanie najczęściej używanych:")
    q_cols = st.columns(len(NAJCZESCIEJ_UZYWANE))
    for i, nazwa_q in enumerate(NAJCZESCIEJ_UZYWANE):
        with q_cols[i]:
            if st.button(f"+ {nazwa_q}", key=f"quick_{i}", use_container_width=True):
                if nazwa_q in lista_jednostek and nazwa_q not in st.session_state["nowy_jednostki_wybor"]:
                    st.session_state["nowy_jednostki_wybor"].append(nazwa_q)
                    st.rerun()

    wybrane_jednostki = st.multiselect(
        "Wybierz lub zacznij wpisywać nazwę jednostki (podpowiada w trakcie pisania):",
        options=lista_jednostek,
        placeholder="Zacznij wpisywać np. JRG, OSP, Pol...",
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

    obsada = st.multiselect("Obsada wozu", options=lista_strazakow, key="nowy_obsada")

    st.caption("Jeśli wpiszesz godzinę zaalarmowania i wyjazdu, aplikacja policzy czas wyjazdu z remizy. Jeśli wpiszesz też powrót, policzy czas całej akcji.")
    c4, c5 = st.columns(2)
    with c4:
        godz_wyjazdu = st.text_input("Godzina wyjazdu (GG:MM)", value="", key="nowy_wyj")
    with c5:
        godz_powrotu = st.text_input("Godzina powrotu (GG:MM)", value="", key="nowy_pow")

    if st.button("Zapisz wyjazd", type="primary"):
        if not nr_wyjazdu or not miejscowosc:
            st.warning("Wpisz przynajmniej numer wyjazdu i miejscowość.")
        else:
            czas_min = ""
            if godz_wyjazdu and godz_powrotu:
                wynik = oblicz_czas_min(godz_wyjazdu, godz_powrotu)
                if wynik is not None:
                    czas_min = wynik

            czas_wyjazdu_min = oblicz_czas_min(godz_alarmu, godz_wyjazdu)
            sily_tekst = ", ".join(jednostki_z_liczba)

            nowy = pd.DataFrame([{
                "nr_wyjazdu": nr_wyjazdu.strip(),
                "data": data_wyjazdu.strftime("%Y-%m-%d"),
                "godz_alarmu": godz_alarmu.strip(),
                "miejscowosc": miejscowosc.strip(),
                "sily_srodki": sily_tekst,
                "rodzaj_zdarzenia": rodzaj,
                "godz_wyjazdu": godz_wyjazdu.strip(),
                "godz_powrotu": godz_powrotu.strip(),
                "czas_min": czas_min,
                "kwartal": oblicz_kwartal(data_wyjazdu),
                "uwagi": uwagi.strip(),
                "obsada": ", ".join(obsada)
            }])
            updated = pd.concat([df_wyjazdy, nowy], ignore_index=True)
            save_sheet("Wyjazdy", updated)

            st.session_state["nowy_jednostki_wybor"] = []
            msg = f"Zapisano wyjazd nr {nr_wyjazdu}!"
            if czas_wyjazdu_min is not None:
                msg += f" Czas wyjazdu od alarmu: {czas_wyjazdu_min} min."
            st.success(msg)
            st.rerun()

# --- ZAKŁADKA 2: UZUPEŁNIANIE PO KWARTALE ---
with tab2:
    st.subheader("Wyjazdy bez wpisanej godziny powrotu")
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
                g_wyj = st.text_input("Godzina wyjazdu (GG:MM)", value=str(wiersz["godz_wyjazdu"] or ""))
            with c2:
                g_pow = st.text_input("Godzina powrotu (GG:MM)", value=str(wiersz["godz_powrotu"] or ""))

            if st.form_submit_button("Zapisz godziny i policz czas", type="primary"):
                minuty = oblicz_czas_min(g_wyj, g_pow)
                if minuty is None:
                    st.error("Wpisz godziny w formacie GG:MM (np. 18:05).")
                else:
                    df_wyjazdy.at[idx, "godz_wyjazdu"] = g_wyj.strip()
                    df_wyjazdy.at[idx, "godz_powrotu"] = g_pow.strip()
                    df_wyjazdy.at[idx, "czas_min"] = minuty
                    save_sheet("Wyjazdy", df_wyjazdy)
                    czas_do_wyjazdu = oblicz_czas_min(wiersz["godz_alarmu"], g_wyj)
                    info_extra = f" | Czas wyjazdu od alarmu: {czas_do_wyjazdu} min" if czas_do_wyjazdu is not None else ""
                    st.success(f"Zapisano! Czas trwania akcji: {format_czas(minuty)}{info_extra}")
                    st.rerun()

# --- ZAKŁADKA 3: RANKINGI ---
with tab3:
    st.subheader("🏆 Statystyki i rankingi")
    if df_wyjazdy.empty:
        st.info("Brak zapisanych wyjazdów do wygenerowania rankingów.")
    else:
        kwartaly_r = ["Wszystkie"] + sorted(df_wyjazdy["kwartal"].dropna().astype(str).unique().tolist())
        wybrany_qr = st.selectbox("Filtruj rankingi po kwartale:", kwartaly_r, key="filtr_ranking")

        dane_r = df_wyjazdy.copy()
        if wybrany_qr != "Wszystkie":
            dane_r = dane_r[dane_r["kwartal"] == wybrany_qr]

        st.markdown("### 📊 Wyjazdy według kategorii")
        kategorie_count = dane_r["rodzaj_zdarzenia"].fillna("Brak").value_counts().reset_index()
        kategorie_count.columns = ["Kategoria zdarzenia", "Liczba wyjazdów"]
        st.dataframe(kategorie_count, use_container_width=True, hide_index=True)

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
                    {"Strażak": k, "Minuty": v, "Czas łączny": format_czas(v)}
                    for k, v in sorted(suma_minut_strazak.items(), key=lambda x: x[1], reverse=True)
                ])
                df_rank_czas.insert(0, "Miejsce", range(1, len(df_rank_czas) + 1))
                st.dataframe(df_rank_czas, use_container_width=True, hide_index=True)
            else:
                st.info("Brak policzonych minut.")

# --- ZAKŁADKA 4: BAZA STRAŻAKÓW ---
with tab4:
    st.subheader("Baza strażaków (imię i nazwisko)")
    with st.form("form_strazak", clear_on_submit=True):
        nowy_strazak = st.text_input("Imię i nazwisko")
        if st.form_submit_button("Dodaj do bazy"):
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
        if st.button("Usuń wybraną osobę") and do_usuniecia != "-- wybierz --":
            updated_s = df_strazacy[df_strazacy["imie_nazwisko"] != do_usuniecia]
            save_sheet("Strazacy", updated_s)
            st.success(f"Usunięto: {do_usuniecia}")
            st.rerun()

# --- ZAKŁADKA 5: BAZA JEDNOSTEK ---
with tab5:
    st.subheader("Baza sił i środków (jednostki i służby)")

    if st.button("🔄 Przywróć oficjalną listę (KP PSP Sokółka + służby)"):
        df_reset = pd.DataFrame({"nazwa_jednostki": sorted(list(set(DOMYSLNE_JEDNOSTKI)))})
        save_sheet("Jednostki", df_reset)
        st.success("Zaktualizowano bazę jednostek!")
        st.rerun()

    with st.form("form_jednostka", clear_on_submit=True):
        nowa_jed = st.text_input("Nazwa nowej jednostki / służby", placeholder="np. OSP Czarna Białostocka")
        if st.form_submit_button("Dodaj jednostkę do bazy"):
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
        if st.button("Usuń wybraną jednostkę") and jed_do_usuniecia != "-- wybierz --":
            updated_j = df_jednostki[df_jednostki["nazwa_jednostki"] != jed_do_usuniecia]
            save_sheet("Jednostki", updated_j)
            st.success(f"Usunięto: {jed_do_usuniecia}")
            st.rerun()

# --- ZAKŁADKA 6: WYJAZDY, EDYCJA, USUWANIE I EKSPORT ---
with tab6:
    st.subheader("Zestawienie wyjazdów")
    if df_wyjazdy.empty:
        st.info("Brak zapisanych wyjazdów.")
    else:
        if st.session_state["edit_idx"] is not None and st.session_state["edit_idx"] in df_wyjazdy.index:
            e_idx = st.session_state["edit_idx"]
            e_row = df_wyjazdy.loc[e_idx]
            st.markdown(f"### ✏️ Edycja wyjazdu: **{e_row['nr_wyjazdu']}**")

            ec1, ec2, ec3 = st.columns(3)
            with ec1:
                e_nr = st.text_input("Numer wyjazdu", value=str(e_row["nr_wyjazdu"]), key="e_nr")
                e_data = st.date_input("Data", value=parse_date_safe(e_row["data"]), key="e_data")
                akt_rodzaj = str(e_row["rodzaj_zdarzenia"])
                r_index = RODZAJE_ZDARZEN.index(akt_rodzaj) if akt_rodzaj in RODZAJE_ZDARZEN else 0
                e_rodzaj = st.selectbox("Rodzaj zdarzenia", options=RODZAJE_ZDARZEN, index=r_index, key="e_rodzaj")
            with ec2:
                e_alarm = st.text_input("Godzina zaalarmowania (GG:MM)", value=str(e_row["godz_alarmu"]), key="e_alarm")
                e_miejsc = st.text_input("Miejscowość", value=str(e_row["miejscowosc"]), key="e_miejsc")
            with ec3:
                e_uwagi = st.text_input("Uwagi", value=str(e_row["uwagi"]), key="e_uwagi")

            akt_sily_dict = parse_sily_srodki(e_row["sily_srodki"])
            wszystkie_jed_opcje = sorted(list(set(lista_jednostek + list(akt_sily_dict.keys()))))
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

            akt_obsada = [o.strip() for o in str(e_row["obsada"] or "").split(",") if o.strip()]
            wszystkie_opcje = sorted(list(set(lista_strazakow + akt_obsada)))
            e_obsada = st.multiselect("Obsada wozu", options=wszystkie_opcje, default=akt_obsada, key=f"e_obs_{e_idx}")

            ec4, ec5 = st.columns(2)
            with ec4:
                e_wyj = st.text_input("Godzina wyjazdu (GG:MM)", value=str(e_row["godz_wyjazdu"]), key="e_wyj")
            with ec5:
                e_pow = st.text_input("Godzina powrotu (GG:MM)", value=str(e_row["godz_powrotu"]), key="e_pow")

            b1, b2 = st.columns(2)
            with b1:
                if st.button("💾 Zapisz zmiany", type="primary"):
                    czas_min = ""
                    if e_wyj and e_pow:
                        w = oblicz_czas_min(e_wyj, e_pow)
                        if w is not None:
                            czas_min = w
                    df_wyjazdy.at[e_idx, "nr_wyjazdu"] = e_nr.strip()
                    df_wyjazdy.at[e_idx, "data"] = e_data.strftime("%Y-%m-%d")
                    df_wyjazdy.at[e_idx, "godz_alarmu"] = e_alarm.strip()
                    df_wyjazdy.at[e_idx, "miejscowosc"] = e_miejsc.strip()
                    df_wyjazdy.at[e_idx, "sily_srodki"] = ", ".join(e_sily_lista)
                    df_wyjazdy.at[e_idx, "rodzaj_zdarzenia"] = e_rodzaj
                    df_wyjazdy.at[e_idx, "godz_wyjazdu"] = e_wyj.strip()
                    df_wyjazdy.at[e_idx, "godz_powrotu"] = e_pow.strip()
                    df_wyjazdy.at[e_idx, "czas_min"] = czas_min
                    df_wyjazdy.at[e_idx, "kwartal"] = oblicz_kwartal(e_data)
                    df_wyjazdy.at[e_idx, "uwagi"] = e_uwagi.strip()
                    df_wyjazdy.at[e_idx, "obsada"] = ", ".join(e_obsada)
                    save_sheet("Wyjazdy", df_wyjazdy)
                    st.session_state["edit_idx"] = None
                    st.success("Zaktualizowano wyjazd!")
                    st.rerun()
            with b2:
                if st.button("Anuluj"):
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
                    wyjazd_info = f" | Wyjazd po alarmie: **{row['czas_wyjazdu_min']}**" if row['czas_wyjazdu_min'] else ""
                    akcja_info = f" | Czas akcji: **{row['czas_akcji']}**" if row['czas_akcji'] else ""
                    st.markdown(
                        f"**{row['nr_wyjazdu']}** | {row['data']} | **{row['miejscowosc']}** — {row['rodzaj_zdarzenia']}  \n"
                        f"Siły i środki: {row['sily_srodki'] or '—'}  \n"
                        f"Alarm: {row['godz_alarmu']} | Wyjazd: {row['godz_wyjazdu']} | Powrót: {row['godz_powrotu']}{wyjazd_info}{akcja_info}  \n"
                        f"Obsada: {row['obsada'] or '—'}"
                    )
                with c_edit:
                    if st.button("✏️ Edytuj", key=f"edit_{idx}", use_container_width=True):
                        st.session_state["edit_idx"] = idx
                        st.rerun()
                with c_del:
                    if st.button("🗑️", key=f"del_{idx}", help="Usuń wyjazd", use_container_width=True):
                        updated_df = df_wyjazdy.drop(index=idx).reset_index(drop=True)
                        save_sheet("Wyjazdy", updated_df)
                        st.success(f"Usunięto wyjazd {row['nr_wyjazdu']}.")
                        st.rerun()

        st.divider()
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            csv = widok.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "📥 Pobierz jako CSV",
                data=csv,
                file_name=f"wyjazdy_osp_{wybrany_q.replace(' ', '_')}.csv",
                mime="text/csv"
            )
        with col_d2:
            try:
                buf = BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                    widok.to_excel(writer, index=False, sheet_name="Wyjazdy")
                st.download_button(
                    "📥 Pobierz jako Excel (.xlsx)",
                    data=buf.getvalue(),
                    file_name=f"wyjazdy_osp_{wybrany_q.replace(' ', '_')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
            except ModuleNotFoundError:
                st.info("Eksport do Excela (.xlsx) wymaga biblioteki openpyxl. Na ten moment możesz pobierać dane jako CSV.")
