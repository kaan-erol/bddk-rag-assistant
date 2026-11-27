"""Streamlit UI for the BDDK RAG Assistant (rules: docs/serving_rules.md).

The user types a question; the app calls the API's POST /ask and shows the
answer, the 5 sources the model received (cited ones first, open) and the latency.

Run in Docker Compose (service "app", http://localhost:8501), or locally with the API running:
    streamlit run app/app.py
"""

import json
import os
import urllib.error
import urllib.request

import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")  # "http://api:8000" inside Docker Compose
TIMEOUT_S = 180  # retrieval on CPU plus generation; the first request can be slower


def ask(question):
    """POST the question to /ask and return the JSON response."""
    request = urllib.request.Request(f"{API_URL}/ask", data=json.dumps({"question": question}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


st.set_page_config(page_title="BDDK Mevzuat Asistanı", page_icon="⚖️")
st.title("BDDK Mevzuat Asistanı")
st.caption("Bireysel bankacılık mevzuatı (kredi kartları, tüketici kredileri) hakkında sorular. "
           "Kaynaklar 15.11.2026 itibarıyla günceldir. Cevaplar yalnızca bu kaynaklara dayanır; hukuki danışmanlık değildir.")

with st.form("question_form"):
    question = st.text_area("Sorunuz", placeholder="Örn. Kredi kartı borcunda bileşik faiz uygulanabilir mi?")
    submitted = st.form_submit_button("Sor")

if submitted:
    if len(question.strip()) < 3:
        st.warning("Lütfen bir soru yazın.")
        st.stop()
    try:
        with st.spinner("Kaynaklar aranıyor ve cevap yazılıyor..."):
            result = ask(question.strip())
    except urllib.error.HTTPError as error:
        st.error(f"API hatası ({error.code}): {error.read().decode('utf-8', errors='replace')}")
        st.stop()
    except (urllib.error.URLError, TimeoutError) as error:
        st.error(f"API'ye ulaşılamadı ({API_URL}): {error}")
        st.stop()

    st.subheader("Cevap")
    if result["answerable"]:
        st.markdown(result["answer"])
    else:
        st.info(result["answer"])  # refusal: the corpus does not answer the question

    latency = result["latency"]
    st.caption(f"Süre: {latency['total_ms'] / 1000:.1f} sn "
               f"(arama {latency['retrieval_ms'] / 1000:.1f} sn, cevap {latency['generation_ms'] / 1000:.1f} sn)")

    st.subheader("Kaynaklar")
    # cited sources first, then the others; each keeps its number [1]..[5] as the model saw it
    for source in sorted(result["sources"], key=lambda s: not s["cited"]):
        mark = "✅ atıf yapıldı" if source["cited"] else "atıf yapılmadı"
        with st.expander(f"[{source['number']}] {source['name']} — {mark}", expanded=source["cited"]):
            st.markdown(f"**{source['status']}**")
            st.text(source["text"])
