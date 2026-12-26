import streamlit as st
import pandas as pd
import requests
from datetime import datetime, date, timedelta
from io import BytesIO

st.set_page_config(page_title="Dziennik Wyjazdów OSP", page_icon="🚒", layout="wide")

# --- LOGOWANIE NA HASŁO Z st.secrets ---
def check_password():
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    if st.session_state["authenticated"]:
        return True

    st.title("🚒 Dziennik Wyjazdów OSP")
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

def read_sheet(sheet_name: str, expected_cols: list) -> pd.DataFrame:
    resp = requests.get(SCRIPT_URL, params={"sheet": sheet_name}, timeout=20)
    resp.raise_for_status()
    rows = resp.json()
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
        t1 = datetime.strptime(godz_start.strip(), "%H:%M")
        t2 = datetime.strptime(godz_koniec.strip(), "%H:%M")
        diff = t2 - t1
        if diff.total_seconds() < 0:
            diff += timedelta(days=1)  # akcja przez północ
        return int(diff.total_seconds() // 60)
    except Exception:
        return None

def format_czas(minuty) -> str:
    try:
        m = int(float(minuty))
        return f"{m // 60} godz. {m % 60:02d} min"
    except Exception:
        return ""

df_strazacy = read_sheet("Strazacy", ["imie_nazwisko"])
df_strazacy = df_strazacy[df_strazacy["imie_nazwisko"].astype(str).str.strip() != ""]
lista_strazakow = sorted(df_strazacy["imie_nazwisko"].astype(str).unique().tolist())

df_wyjazdy = read_sheet("Wyjazdy", COLS_WYJAZDY)

st.title("🚒 Dziennik Wyjazdów OSP (BIP)")

tab1, tab2, tab3, tab4 = st.tabs([
    "➕ Nowy wyjazd",
    "🕒 Uzupełnij po kwartale",
    "👨‍🚒 Baza strażaków",
    "📊 Podsumowanie i Eksport"
])

# --- ZAKŁADKA 1: NOWY WYJAZD ---
with tab1:
    st.subheader("Karta wyjazdowa")
    with st.form("form_wyjazd", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            nr_wyjazdu = st.text_input("Numer wyjazdu", placeholder="np. 65/2026")
            data_wyjazdu = st.date_input("Data", value=date.today())
            rodzaj = st.selectbox("Rodzaj zdarzenia", options=RODZAJE_ZDARZEN)
        with col2:
            godz_alarmu = st.text_input("Godzina zaalarmowania (GG:MM)", placeholder="np. 14:25")
            miejscowosc = st.text_input("Miejscowość")
        with col3:
            sily_srodki = st.text_input("Siły i środki na miejscu", placeholder="np. GBA, PSP, Policja")
            uwagi = st.text_input("Uwagi (opcjonalnie)")

        obsada = st.multiselect("Obsada wozu", options=lista_strazakow)

        st.caption("Jeśli masz już potwierdzenie z gminy, możesz wpisać od razu:")
        c4, c5 = st.columns(2)
        with c4:
            godz_wyjazdu = st.text_input("Godzina wyjazdu (GG:MM)", value="")
        with c5:
            godz_powrotu = st.text_input("Godzina powrotu (GG:MM)", value="")

        if st.form_submit_button("Zapisz wyjazd", type="primary"):
            if not nr_wyjazdu or not miejscowosc:
                st.warning("Wpisz przynajmniej numer wyjazdu i miejscowość.")
            else:
                czas_min = ""
                if godz_wyjazdu and godz_powrotu:
                    wynik = oblicz_czas_min(godz_wyjazdu, godz_powrotu)
                    if wynik is not None:
                        czas_min = wynik

                nowy = pd.DataFrame([{
                    "nr_wyjazdu": nr_wyjazdu,
                    "data": data_wyjazdu.strftime("%Y-%m-%d"),
                    "godz_alarmu": godz_alarmu,
                    "miejscowosc": miejscowosc,
                    "sily_srodki": sily_srodki,
                    "rodzaj_zdarzenia": rodzaj,
                    "godz_wyjazdu": godz_wyjazdu,
                    "godz_powrotu": godz_powrotu,
                    "czas_min": czas_min,
                    "kwartal": oblicz_kwartal(data_wyjazdu),
                    "uwagi": uwagi,
                    "obsada": ", ".join(obsada)
                }])
                updated = pd.concat([df_wyjazdy, nowy], ignore_index=True)
                save_sheet("Wyjazdy", updated)
                st.success(f"Zapisano wyjazd nr {nr_wyjazdu}!")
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

        st.write(f"Zaalarmowanie: {wiersz['godz_alarmu']} | Obsada: {wiersz['obsada']}")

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
                    df_wyjazdy.at[idx, "godz_wyjazdu"] = g_wyj
                    df_wyjazdy.at[idx, "godz_powrotu"] = g_pow
                    df_wyjazdy.at[idx, "czas_min"] = minuty
                    save_sheet("Wyjazdy", df_wyjazdy)
                    st.success(f"Zapisano! Czas trwania akcji: {format_czas(minuty)}")
                    st.rerun()

# --- ZAKŁADKA 3: BAZA STRAŻAKÓW ---
with tab3:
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
    st.write(f"Liczba strażaków w bazie: {len(lista_strazakow)}")
    st.dataframe(df_strazacy, use_container_width=True, hide_index=True)

    if lista_strazakow:
        do_usuniecia = st.selectbox("Usuń strażaka z bazy:", ["-- wybierz --"] + lista_strazakow)
        if st.button("Usuń wybraną osobę") and do_usuniecia != "-- wybierz --":
            updated_s = df_strazacy[df_strazacy["imie_nazwisko"] != do_usuniecia]
            save_sheet("Strazacy", updated_s)
            st.success(f"Usunięto: {do_usuniecia}")
            st.rerun()

# --- ZAKŁADKA 4: PODSUMOWANIE I EKSPORT ---
with tab4:
    st.subheader("Zestawienie wyjazdów")
    if df_wyjazdy.empty:
        st.info("Brak zapisanych wyjazdów.")
    else:
        kwartaly = ["Wszystkie"] + sorted(df_wyjazdy["kwartal"].dropna().astype(str).unique().tolist())
        wybrany_q = st.selectbox("Filtruj po kwartale:", kwartaly)

        widok = df_wyjazdy.copy()
        if wybrany_q != "Wszystkie":
            widok = widok[widok["kwartal"] == wybrany_q]

        widok["czas_czytelny"] = widok["czas_min"].apply(format_czas)
        st.metric("Liczba wyjazdów", len(widok))
        st.dataframe(widok, use_container_width=True, hide_index=True)

        st.subheader("Suma czasu akcji na strażaka")
        suma_strazak = {}
        for _, r in widok.iterrows():
            try:
                mins = int(float(r["czas_min"]))
            except Exception:
                continue
            obs = str(r["obsada"] or "")
            for osoba in [o.strip() for o in obs.split(",") if o.strip()]:
                suma_strazak[osoba] = suma_strazak.get(osoba, 0) + mins

        if suma_strazak:
            df_suma = pd.DataFrame([
                {"Strażak": k, "Minuty": v, "Czas": format_czas(v)}
                for k, v in sorted(suma_strazak.items(), key=lambda x: x[1], reverse=True)
            ])
            st.dataframe(df_suma, use_container_width=True, hide_index=True)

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
            buf = BytesIO()
            with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                widok.to_excel(writer, index=False, sheet_name="Wyjazdy")
            st.download_button(
                "📥 Pobierz jako Excel (.xlsx)",
                data=buf.getvalue(),
                file_name=f"wyjazdy_osp_{wybrany_q.replace(' ', '_')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
