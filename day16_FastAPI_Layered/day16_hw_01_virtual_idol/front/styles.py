"""아이돌 프로필과 공통 화면 요소."""

import api_client
import streamlit as st


def profile_header(profile):
    picture, introduction = st.columns([1, 3], vertical_alignment="center")
    with picture:
        st.image(
            api_client.media_url(profile["image_url"]),
            width=160,
            alt=f"{profile['name']} 프로필",
        )
    with introduction:
        st.title(profile["name"])
        st.markdown(f":yellow[“{profile['catchphrase']}”]")
        with st.expander("프로필 더 보기"):
            st.write(profile["world"])
            st.write(profile["personality"])
            st.caption("좋아하는 것 · " + " / ".join(profile["likes"]))
