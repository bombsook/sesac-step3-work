import api_client
import streamlit as st

st.title("괴도 아이돌")
st.caption("오늘은 어떤 이야기를 나눌까요?")
if notice := st.session_state.pop("notice", None):
    st.info(notice)
login_tab, signup_tab = st.tabs(["로그인", "팬 가입"])
with login_tab:
    with st.form("login_form"):
        username = st.text_input("로그인 아이디", key="login_username")
        password = st.text_input("비밀번호", type="password", key="login_password")
        submitted = st.form_submit_button("로그인", type="primary", width="stretch")
    if submitted:
        if not username.strip() or not password.strip():
            st.error("아이디와 비밀번호를 입력해 주세요.")
        else:
            try:
                result = api_client.request(
                    "POST",
                    "/auth/login",
                    json={"username": username, "password": password},
                )
                user = api_client.request(
                    "GET", "/auth/me", token=result["access_token"]
                )
                api_client.reset_session()
                st.session_state["token"] = result["access_token"]
                st.session_state["user"] = user
                st.rerun()
            except api_client.APIError as error:
                api_client.show_error(error, authenticated=False)
with signup_tab:
    with st.form("signup_form", clear_on_submit=True):
        name = st.text_input("로그인 아이디", key="signup_username")
        secret = st.text_input("비밀번호", type="password", key="signup_password")
        nickname = st.text_input("닉네임", key="signup_nickname")
        joined = st.form_submit_button("팬 가입", width="stretch")
    if joined:
        if not all(value.strip() for value in [name, secret, nickname]):
            st.error("아이디·비밀번호·닉네임을 모두 입력해 주세요.")
        else:
            try:
                api_client.request(
                    "POST",
                    "/auth/signup",
                    json={"username": name, "password": secret, "nickname": nickname},
                )
                st.success("가입했어요. 로그인 탭에서 로그인해 주세요.")
            except api_client.APIError as error:
                api_client.show_error(error, authenticated=False)
