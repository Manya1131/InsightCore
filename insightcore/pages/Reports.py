import streamlit as st
import importlib, traceback
from agents.report_generator import ReportGeneratorAgent

st.set_page_config(layout="wide")
st.header("📄 Market Report")

if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query

if st.button("📥 Generate PDF Report"):
    try:
        path = ReportGeneratorAgent().generate_report(q)
        with open(path, "rb") as f:
            st.download_button(
                "⬇️ Download Report",
                f,
                file_name=f"{q}_Market_Report.pdf",
                mime="application/pdf"
            )
    except Exception as e:
        st.error(str(e))
        st.text(traceback.format_exc())
