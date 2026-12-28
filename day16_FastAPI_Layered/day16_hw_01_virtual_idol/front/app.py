import api_client
import streamlit as st

st.set_page_config(
    page_title="괴도 아이돌", page_icon=":material/diamond:", layout="centered"
)
st.session_state.setdefault("token", None)
st.session_state.setdefault("user", None)

if st.session_state.token:
    st.session_state.user = api_client.fetch("/auth/me")
    with st.sidebar:
        st.markdown("### 괴도 아이돌")
        st.write(st.session_state.user["nickname"] + " 님")
        if st.button(
            "로그아웃",
            icon=":material/logout:",
            key="logout",
            on_click=api_client.reset_session,
        ):
            st.rerun()
    pages = [
        st.Page(
            "fan.py",
            title="팬 페이지",
            icon=":material/chat:",
            default=True,
            help="아이돌과 대화하고 일정과 메모를 확인해요.",
        )
    ]
    if st.session_state.user["role"] == "manager":
        pages.append(
            st.Page(
                "manager.py",
                title="매니저 페이지",
                icon=":material/calendar_month:",
                help="아이돌 일정을 등록하고 목록을 확인해요.",
            )
        )
else:
    pages = [
        st.Page(
            "login.py",
            title="로그인",
            icon=":material/login:",
            default=True,
            help="팬 가입 또는 기존 계정으로 로그인해요.",
        )
    ]

page = st.navigation(pages)
page.run()
