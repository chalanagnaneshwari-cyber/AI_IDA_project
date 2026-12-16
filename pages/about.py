"""About the project: a short, human introduction."""

from __future__ import annotations

import streamlit as st

from modules.ui_helpers import page_header


def render() -> None:
    page_header(
        "About Project",
        "A small idea, a working prototype, and a lot of curiosity.",
        "ℹ️",
    )

    st.markdown(
        """
        <div class="card" style="padding:26px 28px">
          <div class="tech-eyebrow">The idea in plain words</div>
          <h2 style="margin:12px 0 10px;font-size:1.65rem;color:#f2fbff">
            Cars usually tell us before they stop.
          </h2>
          <p style="color:#c3d7ea;line-height:1.9;font-size:1rem;margin:0">
            A temperature that creeps up, a battery that feels a little lazy, a vibration
            that wasn't there last week — we mostly notice these things too late. This
            project is our attempt to listen a bit earlier. We take sensor readings, let a
            trained model and a handful of simple rules look them over, and then explain the
            result in ordinary language: what seems wrong, why we think so, and what to
            check next. It's a student prototype built for learning, not a replacement for a
            mechanic — but if it helps you walk into a service centre with a better
            question, it's done its job.
          </p>
          <div class="small" style="margin-top:18px">Made with curiosity, a few sensors, and too much coffee. ☕🚗</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.caption("Academic prototype · Not a certified diagnostic device.")
