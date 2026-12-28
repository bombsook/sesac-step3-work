from datetime import datetime
from zoneinfo import ZoneInfo

import api_client
import streamlit as st
from styles import profile_header

if not st.session_state.get("token"):
    st.stop()
idols = api_client.fetch("/idols")
if not idols:
    st.info("등록된 아이돌이 없어요.")
    st.stop()
options = {item["idol_number"]: item["name"] for item in idols}
with st.sidebar:
    idol_number = st.selectbox(
        "아이돌 선택",
        list(options),
        format_func=lambda n: options[n],
        index=list(options).index(4) if 4 in options else 0,
        key="fan_idol",
        persist_state="session",
    )
profile = api_client.fetch(f"/idols/{idol_number}")
profile_header(profile)
chat_tab, schedule_tab, memo_tab = st.tabs(
    ["대화", "일정", "메모"], key="fan_tabs", on_change="rerun"
)

if chat_tab.open:
    with chat_tab:
        history = api_client.fetch(f"/idols/{idol_number}/messages")
        if not history:
            st.caption(
                "첫 인사를 건네 보세요. “다음 라이브 언제야?”라고 물어봐도 좋아요."
            )
        for item in history:
            with st.chat_message(item["role"]):
                st.write(item["content"])
                if item["photo_url"]:
                    st.image(
                        api_client.media_url(item["photo_url"]),
                        width=380,
                        alt=f"{profile['name']}에게 받은 사진",
                    )
        st.caption("사진은 하루 3장까지 받을 수 있어요.")
        prompt = st.chat_input(
            f"{profile['name']}에게 이야기하기",
            key=f"chat_{idol_number}",
            submit_mode="disable",
        )
        if prompt:
            if not prompt.strip():
                st.warning("메시지를 입력해 주세요.")
            else:
                with st.chat_message("user"):
                    st.write(prompt)
                with st.chat_message("assistant"):
                    try:
                        with st.spinner(
                            "답변을 준비 중입니다. 사진 생성은 1분 이상 걸릴 수 있어요.",
                            show_time=True,
                        ):
                            result = api_client.request(
                                "POST",
                                f"/idols/{idol_number}/messages",
                                token=st.session_state.token,
                                json={"message": prompt},
                                timeout=600,
                            )
                        st.write(result["reply"])
                        if result["photo_url"]:
                            st.image(
                                api_client.media_url(result["photo_url"]),
                                width=380,
                                alt=f"{profile['name']}에게 받은 사진",
                            )
                    except api_client.APIError as error:
                        api_client.show_error(error)

if schedule_tab.open:
    with schedule_tab:
        now = datetime.now(ZoneInfo("Asia/Seoul"))
        month = st.text_input(
            "조회할 월 (YYYY-MM)",
            value=now.strftime("%Y-%m"),
            key=f"fan_month_{idol_number}",
        )
        schedules = api_client.fetch(
            "/schedules", params={"idol_number": idol_number, "month": month}
        )
        st.caption("일정의 날짜와 시간은 한국 시각이에요.")
        if not schedules:
            st.info("이달에 등록된 일정이 없어요.")
        for item in schedules:
            with st.container(border=True):
                st.write(item["title"])
                st.caption(item["starts_at"].replace("T", " ") + " · " + item["kind"])

if memo_tab.open:
    with memo_tab:
        st.caption(
            "아이돌이 기억한 내 이야기예요. 삭제해도 최근 대화에 남은 내용은 답변에 사용될 수 있어요."
        )
        memos = api_client.fetch("/me/memos", params={"idol_number": idol_number})
        if not memos:
            st.info("아직 저장된 메모가 없어요.")
        for memo in memos:
            number = memo["memo_number"]
            with st.container(border=True):
                st.write(memo["content"])
                confirmed = st.checkbox(
                    "이 메모를 삭제할게요", key=f"confirm_memo_{number}"
                )
                if st.button(
                    "삭제",
                    key=f"delete_memo_{number}",
                    disabled=not confirmed,
                    icon=":material/delete:",
                ):
                    try:
                        api_client.request(
                            "DELETE",
                            f"/me/memos/{number}",
                            token=st.session_state.token,
                        )
                        st.rerun()
                    except api_client.APIError as error:
                        api_client.show_error(error)
