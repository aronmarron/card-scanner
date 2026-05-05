"""
Business Card Scanner -- Trade Show Prototype
Simulates: OCR extraction -> fuzzy attendee match -> HubSpot import
"""

import streamlit as st
import pandas as pd
from rapidfuzz import process, fuzz
from datetime import datetime
import os, glob

# -- Config ------------------------------------------------------------------
st.set_page_config(
    page_title="Card Scanner",
    page_icon="Card",
    layout="centered",
    initial_sidebar_state="collapsed",
)

BASE = os.path.dirname(__file__)
CSV_PATH  = os.path.join(BASE, "attendees.csv")
CARDS_DIR = os.path.join(BASE, "cards")

FUZZY_THRESHOLD = 72

# -- Nickname normalization --------------------------------------------------
NICKNAMES = {
    "bob": "robert", "rob": "robert", "bobby": "robert",
    "jon": "jonathan", "johnny": "jonathan",
    "mike": "michael", "mick": "michael",
    "pat": "patricia", "trish": "patricia",
    "jen": "jennifer", "jenny": "jennifer",
    "sam": "samuel",   "tom": "thomas",
    "dave": "david",   "kev": "kevin",
    "liz": "elizabeth","beth": "elizabeth",
    "nick": "nicholas","dan": "daniel",
    "jim": "james",    "jimmy": "james",
    "chris": "christopher", "kate": "katherine",
    "kat": "katherine", "andy": "andrew", "drew": "andrew",
}

def normalize_name(name):
    parts = name.strip().lower().split()
    if parts:
        parts[0] = NICKNAMES.get(parts[0], parts[0])
    return " ".join(parts).title()

# -- Mock OCR output (LLaVA replaces this in production) --------------------
MOCK_OCR = {
    "card_jon_reeves.png":     {"name": "Jon Reeves",     "company": "Apex Industrial",      "title": "VP of Operations",         "email": ""},
    "card_bob_callahan.png":   {"name": "Bob Callahan",   "company": "BlueLine Logistics",   "title": "Director of Supply Chain", "email": ""},
    "card_patricia_nguyen.png":{"name": "Patricia Nguyen","company": "NovaTech Solutions",   "title": "Account Executive",        "email": "pnguyen@novatechsolutions.com"},
    "card_mike_torres.png":    {"name": "Mike Torres",    "company": "Granite Peak Mfg.",    "title": "Plant Manager",            "email": ""},
    "card_angela_burnett.png": {"name": "Angela Burnett", "company": "SkyVault Systems",     "title": "Business Dev Manager",     "email": "aburnett@skyvaultsystems.com"},
    "card_kevin_park.png":     {"name": "Kevin Park",     "company": "Quantum Fluid Systems","title": "Technical Sales Mgr",      "email": "kpark@quantumfluids.com"},
}

# -- Session state -----------------------------------------------------------
if "contacts" not in st.session_state:
    st.session_state.contacts = []
if "added" not in st.session_state:
    st.session_state.added = False
if "last_contact" not in st.session_state:
    st.session_state.last_contact = None
if "match_result" not in st.session_state:
    st.session_state.match_result = None

# -- Helpers -----------------------------------------------------------------
@st.cache_data
def load_attendees():
    return pd.read_csv(CSV_PATH)

def fuzzy_match(name, df):
    normalized = normalize_name(name)
    choices = df["full_name"].tolist()
    result = process.extractOne(normalized, choices, scorer=fuzz.token_sort_ratio)
    if result and result[1] >= FUZZY_THRESHOLD:
        matched_row = df[df["full_name"] == result[0]].iloc[0]
        return matched_row, result[1]
    return None, 0

def contact_exists(email):
    return any(c.get("email","").lower() == email.lower()
               for c in st.session_state.contacts if email)

# -- CSS ---------------------------------------------------------------------
st.markdown("""
<style>
  .block-container { max-width: 480px; padding: 1rem 1rem 4rem; }
  img { border-radius: 10px; }
  .badge-green  { background:#1a7a4a; color:#fff; padding:3px 10px; border-radius:12px; font-size:.8rem; }
  .badge-yellow { background:#b07d00; color:#fff; padding:3px 10px; border-radius:12px; font-size:.8rem; }
  .badge-red    { background:#9b1c1c; color:#fff; padding:3px 10px; border-radius:12px; font-size:.8rem; }
  .section-title { font-size:1rem; font-weight:700; color:#666; text-transform:uppercase; letter-spacing:.08em; margin-bottom:.4rem; }
  .enriched { background:#e8f5e9; border-left:3px solid #2e7d32; padding:4px 8px; border-radius:4px; font-size:.9rem; margin-top:2px; }
  .hs-row { border:1px solid #e0e0e0; border-radius:8px; padding:10px 12px; margin-bottom:8px; font-size:.88rem; }
  .hs-name { font-weight:700; font-size:1rem; }
  .hs-meta { color:#555; margin-top:2px; }
  .hs-tag  { display:inline-block; background:#e3f2fd; color:#1565c0; padding:1px 8px; border-radius:10px; font-size:.76rem; margin-top:4px; }
</style>
""", unsafe_allow_html=True)

# -- Tabs --------------------------------------------------------------------
contact_count = str(len(st.session_state.contacts))
tab_scanner, tab_contacts = st.tabs(["Scanner", "Contacts (" + contact_count + ")"])

# ============================================================================
# TAB 1 - SCANNER
# ============================================================================
with tab_scanner:
    st.markdown("## Card Scanner")
    st.caption("Select a demo card or type in card details manually.")

    attendees = load_attendees()

    card_files = sorted(glob.glob(os.path.join(CARDS_DIR, "*.png")))
    card_labels = {os.path.basename(p): p for p in card_files}
    card_names = ["-- select a card --"] + list(card_labels.keys())

    selected = st.selectbox("Demo card", card_names, label_visibility="collapsed")

    if selected and selected != "-- select a card --":
        st.image(card_labels[selected], use_container_width=True)
        ocr = MOCK_OCR.get(selected, {})
    else:
        ocr = {}

    st.divider()

    # -- Success state -------------------------------------------------------
    if st.session_state.added and st.session_state.last_contact:
        c = st.session_state.last_contact
        st.balloons()
        st.success("Added **" + c["name"] + "** to HubSpot!")
        if st.button("Scan another card", use_container_width=True):
            st.session_state.added = False
            st.session_state.last_contact = None
            st.session_state.match_result = None
            st.rerun()

    else:
        # -- Step 1: Card input form -----------------------------------------
        st.markdown('<div class="section-title">Step 1 - Card Data (OCR Output)</div>', unsafe_allow_html=True)
        st.caption("In production, LLaVA fills these fields automatically.")

        with st.form("card_form"):
            name    = st.text_input("Name",    value=ocr.get("name",""))
            company = st.text_input("Company", value=ocr.get("company",""))
            title   = st.text_input("Title",   value=ocr.get("title",""))
            email   = st.text_input("Email (leave blank if not on card)", value=ocr.get("email",""))
            submitted = st.form_submit_button("Match & Enrich", use_container_width=True)

        if submitted and name.strip():
            match_row, score = fuzzy_match(name.strip(), attendees)
            enriched_email = email.strip() or (match_row["email"] if match_row is not None else "")
            enriched_name  = match_row["full_name"] if match_row is not None else name.strip()
            st.session_state.match_result = {
                "name": name, "company": company, "title": title, "email": email,
                "match_row": match_row.to_dict() if match_row is not None else None,
                "score": score,
                "enriched_email": enriched_email,
                "enriched_name": enriched_name,
            }
            st.rerun()

        # -- Step 2 & 3: show match results ----------------------------------
        if st.session_state.match_result:
            r = st.session_state.match_result
            match_row = pd.Series(r["match_row"]) if r["match_row"] else None
            score = r["score"]

            # Scroll page down to show match results
            st.components.v1.html(
                "<script>window.parent.document.querySelector('.main').scrollTo({top: 99999, behavior: 'smooth'});</script>",
                height=0,
            )

            st.divider()
            st.markdown('<div class="section-title">Step 2 - Attendee Match</div>', unsafe_allow_html=True)

            if match_row is not None:
                badge = '<span class="badge-green">Strong match</span>' if score >= 90 else '<span class="badge-yellow">Fuzzy match - review</span>'
                st.markdown(badge + " &nbsp; Score: **" + str(score) + "**", unsafe_allow_html=True)

                col1, col2 = st.columns(2)
                with col1:
                    st.caption("From card")
                    st.markdown("**" + r["name"] + "**")
                    st.markdown(r["company"])
                    st.markdown(r["title"])
                    st.markdown("_" + (r["email"] if r["email"] else "no email") + "_")
                with col2:
                    st.caption("From attendee list")
                    st.markdown("**" + match_row["full_name"] + "**")
                    st.markdown(match_row["company"])
                    st.markdown(match_row["title"])
                    if not r["email"].strip():
                        st.markdown('<div class="enriched">' + match_row["email"] + '<br><small>enriched from list</small></div>', unsafe_allow_html=True)
                    else:
                        st.markdown(match_row["email"])
            else:
                st.markdown('<span class="badge-red">No match found</span>', unsafe_allow_html=True)
                st.caption("Contact will be added as-is. Verify manually.")

            st.divider()
            st.markdown('<div class="section-title">Step 3 - HubSpot Sync</div>', unsafe_allow_html=True)

            if contact_exists(r["enriched_email"]):
                st.warning("Contact already in HubSpot. Skipping duplicate.")
            else:
                contact = {
                    "name":        r["enriched_name"],
                    "company":     match_row["company"] if match_row is not None else r["company"],
                    "title":       match_row["title"]   if match_row is not None else r["title"],
                    "email":       r["enriched_email"],
                    "tag":         "Trade Show 2026",
                    "added":       datetime.now().strftime("%b %d, %Y %I:%M %p"),
                    "match_score": score,
                }

                if st.button("Add to HubSpot", use_container_width=True, type="primary"):
                    st.session_state.contacts.append(contact)
                    st.session_state.added = True
                    st.session_state.last_contact = contact
                    st.session_state.match_result = None
                    st.rerun()

# ============================================================================
# TAB 2 - CONTACTS (simulated HubSpot)
# ============================================================================
with tab_contacts:
    st.markdown("## HubSpot Contacts")
    st.caption("Simulated contact list. In production this writes to the HubSpot API.")

    if not st.session_state.contacts:
        st.info("No contacts yet. Scan a card and add it.")
    else:
        st.markdown("**" + str(len(st.session_state.contacts)) + " contact(s) imported**")
        st.divider()
        for c in reversed(st.session_state.contacts):
            score_label = " - match " + str(c["match_score"]) if c["match_score"] > 0 else ""
            email_display = c["email"] if c["email"] else "<em>no email</em>"
            html = (
                '<div class="hs-row">'
                + '<div class="hs-name">' + c["name"] + "</div>"
                + '<div class="hs-meta">' + c["title"] + " - " + c["company"] + "</div>"
                + '<div class="hs-meta">' + email_display + "</div>"
                + '<div><span class="hs-tag">' + c["tag"] + "</span>"
                + '<span style="color:#aaa;font-size:.75rem;margin-left:8px">' + c["added"] + score_label + "</span></div>"
                + "</div>"
            )
            st.markdown(html, unsafe_allow_html=True)

        if st.button("Clear all contacts", use_container_width=True):
            st.session_state.contacts = []
            st.rerun()
