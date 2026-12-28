from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import api_client
import streamlit as st

if not st.session_state.get("user") or st.session_state.user["role"] != "manager":
    st.error("매니저만 사용할 수 있어요.")
    st.stop()
st.title("일정 관리")
idols = api_client.fetch("/idols")
if not idols:
    st.info("등록된 아이돌이 없어요.")
    st.stop()
options = {item["idol_number"]: item["name"] for item in idols}
idol_number = st.selectbox(
    "일정 관리할 아이돌",
    list(options),
    format_func=lambda n: options[n],
    key="manager_idol",
)
st.caption("날짜와 시간은 한국 시각으로 입력해 주세요.")
with st.form("schedule_form"):
    title = st.text_input("일정 제목", key="schedule_title")
    kind = st.text_input("일정 종류", value="라이브 방송", key="schedule_kind")
    date_col, time_col = st.columns(2)
    with date_col:
        date = st.date_input(
            "날짜",
            value=(datetime.now(ZoneInfo("Asia/Seoul")) + timedelta(days=1)).date(),
            key="schedule_date",
        )
    with time_col:
        time = st.time_input(
            "시간",
            value=datetime.strptime("20:00", "%H:%M").time(),
            key="schedule_time",
        )
    submitted = st.form_submit_button("일정 등록", type="primary")
if submitted:
    if not title.strip() or not kind.strip():
        st.error("일정 제목과 종류를 입력해 주세요.")
    else:
        try:
            api_client.request(
                "POST",
                "/manager/schedules",
                token=st.session_state.token,
                json={
                    "idol_number": idol_number,
                    "title": title,
                    "kind": kind,
                    "starts_at": datetime.combine(date, time).strftime(
                        "%Y-%m-%dT%H:%M"
                    ),
                },
            )
            st.success("일정을 등록했어요.")
        except api_client.APIError as error:
            api_client.show_error(error)
st.subheader("등록된 일정")
schedules = api_client.fetch("/schedules", params={"idol_number": idol_number})
if not schedules:
    st.info("등록된 일정이 없어요.")
for item in schedules:
    with st.container(border=True):
        st.write(item["title"])
        st.caption(item["starts_at"].replace("T", " ") + " · " + item["kind"])
