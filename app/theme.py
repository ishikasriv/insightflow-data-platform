"""The app's look: logo, and the glass styling the Streamlit theme (.streamlit/config.toml) can't express.

Colours, fonts and radii come from config.toml. This file adds the depth: glowing orange light behind
the canvas, frosted-glass panels that blur that light, glass tiles for the menu icons, a glowing
orange accent on the active page, and the page header.
"""
from pathlib import Path

import streamlit as st

STATIC = Path(__file__).resolve().parent / "static"
LOGO = str(STATIC / "logo.svg")
MARK = str(STATIC / "logo-mark.svg")

_CSS = """
<style>
:root {
  --if-accent: #FF5F1F;
  --if-accent-light: #FF8A57;
  --if-accent-soft: rgba(255, 95, 31, 0.16);
  --if-accent-glow: rgba(255, 95, 31, 0.45);
  --if-glass: rgba(255, 255, 255, 0.045);
  --if-glass-strong: rgba(255, 255, 255, 0.085);
  --if-glass-line: rgba(255, 255, 255, 0.14);
  --if-glass-line-soft: rgba(255, 255, 255, 0.08);
  --if-glass-shine: inset 0 1px 0 rgba(255, 255, 255, 0.14), inset 0 -1px 0 rgba(0, 0, 0, 0.25);
  --if-blur: blur(22px) saturate(170%);
  --if-shadow: 0 18px 40px -18px rgba(0, 0, 0, 0.85);
}

/* ---------- Canvas: near black, with orange light the glass can blur ---------- */
[data-testid="stAppViewContainer"] { background: #08080A; }
[data-testid="stAppViewContainer"]::before {
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background:
    radial-gradient(520px 380px at 88% 6%, rgba(255, 95, 31, 0.30), transparent 70%),
    radial-gradient(420px 320px at 62% 58%, rgba(255, 120, 60, 0.10), transparent 70%),
    radial-gradient(600px 420px at 18% 100%, rgba(255, 95, 31, 0.14), transparent 70%),
    radial-gradient(500px 400px at 30% 20%, rgba(140, 160, 190, 0.07), transparent 70%);
  filter: blur(10px);
}
[data-testid="stMain"] { position: relative; z-index: 1; }
[data-testid="stHeader"] {
  background: rgba(8, 8, 10, 0.45);
  backdrop-filter: var(--if-blur);
  -webkit-backdrop-filter: var(--if-blur);
  border-bottom: 1px solid var(--if-glass-line-soft);
}

/* Tighter, working-app spacing. */
[data-testid="stMainBlockContainer"] { padding-top: 4.4rem; padding-bottom: 3rem; }
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] { gap: 0.85rem; }

/* ---------- Sidebar: frosted panel ---------- */
[data-testid="stSidebar"] > div:first-child {
  background: linear-gradient(180deg, rgba(26, 27, 31, 0.78), rgba(12, 12, 14, 0.88));
  backdrop-filter: var(--if-blur);
  -webkit-backdrop-filter: var(--if-blur);
  border-right: 1px solid var(--if-glass-line-soft);
}
[data-testid="stSidebarHeader"] { padding-bottom: 0.5rem; }
[data-testid="stSidebarLogo"] { height: 2.4rem; max-width: 100%; }
[data-testid="stSidebarNavItems"] { padding-top: 0; }

/* Navigation: section labels, glass pills, icons in glass tiles. */
[data-testid="stNavSectionHeader"] {
  text-transform: uppercase;
  letter-spacing: 0.14em;
  font-size: 0.66rem !important;
  font-weight: 650;
  color: rgba(236, 232, 227, 0.40) !important;
  margin-top: 0.7rem;
}
[data-testid="stSidebarNavLink"] {
  margin: 1px 0;
  padding: 3px 8px;
  gap: 10px;
  border: 1px solid transparent;
  border-radius: 12px;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}
[data-testid="stSidebarNavLink"] span[data-testid="stIconMaterial"] {
  display: inline-flex; align-items: center; justify-content: center;
  width: 28px; height: 28px; min-width: 28px; border-radius: 8px;
  font-size: 17px !important;
  color: rgba(236, 232, 227, 0.70);
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.10), rgba(255, 255, 255, 0.03));
  border: 1px solid var(--if-glass-line-soft);
  box-shadow: var(--if-glass-shine);
  transition: all 0.18s ease;
}
[data-testid="stSidebarNavLink"]:hover {
  background: var(--if-glass);
  border-color: var(--if-glass-line-soft);
  transform: translateX(2px);
}
[data-testid="stSidebarNavLink"]:hover span[data-testid="stIconMaterial"] {
  color: var(--if-accent-light);
  border-color: rgba(255, 95, 31, 0.45);
}
[data-testid="stSidebarNavLink"][aria-current="page"] {
  background: linear-gradient(90deg, rgba(255, 95, 31, 0.22), rgba(255, 95, 31, 0.03));
  border-color: rgba(255, 95, 31, 0.40);
  box-shadow: var(--if-glass-shine), 0 6px 22px -10px var(--if-accent-glow);
}
[data-testid="stSidebarNavLink"][aria-current="page"] span[data-testid="stIconMaterial"] {
  color: #FFFFFF;
  background: linear-gradient(160deg, #FF7A45, #E5480F);
  border-color: rgba(255, 190, 160, 0.55);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 4px 14px -2px var(--if-accent-glow);
}
[data-testid="stSidebarNavLink"][aria-current="page"] span { color: #FFFFFF; font-weight: 600; }

/* ---------- Glass panels: bordered containers, forms, expanders ---------- */
[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior],
[data-testid="stForm"],
[data-testid="stExpander"] details {
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0.025) 55%,
                                      rgba(255, 95, 31, 0.035));
  border: 1px solid var(--if-glass-line) !important;
  border-radius: 16px !important;
  box-shadow: var(--if-glass-shine), var(--if-shadow);
  backdrop-filter: var(--if-blur);
  -webkit-backdrop-filter: var(--if-blur);
}
[data-testid="stForm"] [data-testid="stForm"],
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior] [data-testid="stForm"] {
  background: rgba(0, 0, 0, 0.18);
}

/* KPI cards (a bordered container holding a metric): accent line, glow, big number. */
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior]:has([data-testid="stMetric"]) {
  position: relative; overflow: hidden; padding-top: 1.15rem;
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior]:has([data-testid="stMetric"])::before {
  content: ""; position: absolute; left: 0; right: 0; top: 0; height: 3px;
  background: linear-gradient(90deg, var(--if-accent), rgba(255, 138, 87, 0.6) 45%, transparent);
}
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior]:has([data-testid="stMetric"])::after {
  content: ""; position: absolute; width: 180px; height: 180px; right: -70px; top: -90px; pointer-events: none;
  background: radial-gradient(circle, rgba(255, 95, 31, 0.22), transparent 70%);
}
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior]:has([data-testid="stMetric"]):hover {
  transform: translateY(-2px);
  border-color: rgba(255, 95, 31, 0.40) !important;
  box-shadow: var(--if-glass-shine), 0 22px 44px -20px var(--if-accent-glow);
}
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior] [data-testid="stMetric"] {
  container-type: inline-size; width: 100%;
}
/* The value scales with its own card, so "100.0%" is never cut to "100..." when cards sit side by side. */
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior] [data-testid="stMetricValue"] {
  font-size: clamp(1.1rem, 23cqi, 2.6rem); letter-spacing: -0.02em;
}
[data-testid="stMetricLabel"] p {
  text-transform: uppercase;
  letter-spacing: 0.09em;
  font-size: 0.72rem;
  font-weight: 600;
  color: rgba(236, 232, 227, 0.62);
}
[data-testid="stMetricLabel"] [data-testid="stIconMaterial"] { color: var(--if-accent); font-size: 1.05rem; }

/* ---------- Buttons: glass by default, glowing orange for the main action ---------- */
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.10), rgba(255, 255, 255, 0.03));
  border: 1px solid var(--if-glass-line);
  box-shadow: var(--if-glass-shine);
  backdrop-filter: var(--if-blur);
  -webkit-backdrop-filter: var(--if-blur);
}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  border-color: rgba(255, 95, 31, 0.6);
  color: var(--if-accent-light);
  box-shadow: var(--if-glass-shine), 0 6px 20px -8px var(--if-accent-glow);
}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(180deg, #FF7A45, #E5480F);
  border: 1px solid rgba(255, 190, 160, 0.45);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 10px 28px -8px var(--if-accent-glow);
  font-weight: 650;
}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: linear-gradient(180deg, #FF8B5C, #F0531A);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.4), 0 12px 34px -6px rgba(255, 95, 31, 0.6);
}

/* Inputs: glass fields. */
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"] {
  background: rgba(255, 255, 255, 0.045) !important;
  backdrop-filter: blur(10px);
}

/* ---------- Tabs: a glass segmented control ---------- */
[data-testid="stTabs"] [role="tablist"] {
  gap: 4px;
  padding: 4px;
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0.025));
  border: 1px solid var(--if-glass-line);
  border-radius: 14px;
  box-shadow: var(--if-glass-shine);
  backdrop-filter: var(--if-blur);
  -webkit-backdrop-filter: var(--if-blur);
  width: fit-content;
  max-width: 100%;
}
[data-testid="stTab"] { border-radius: 10px; padding: 6px 14px; height: auto; }
[data-testid="stTab"][aria-selected="true"] {
  background: linear-gradient(160deg, rgba(255, 95, 31, 0.30), rgba(255, 95, 31, 0.12));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 4px 16px -6px var(--if-accent-glow);
}
[data-testid="stTab"][aria-selected="true"] p { color: #FFFFFF; }
[data-testid="stTabs"] [role="tablist"] > :not([role="tab"]) { display: none; }

/* Tables: a glass frame with an orange top edge; header colours come from config.toml. */
[data-testid="stDataFrame"] {
  position: relative;
  box-sizing: border-box;
  max-width: 100%;
  border-radius: 14px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0.02));
  border: 1px solid var(--if-glass-line);
  box-shadow: var(--if-glass-shine), var(--if-shadow);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
[data-testid="stDataFrame"]::before {
  content: ""; position: absolute; left: 14px; right: 14px; top: -1px; height: 2px; border-radius: 2px; z-index: 2;
  background: linear-gradient(90deg, transparent, var(--if-accent) 20%, rgba(255, 138, 87, 0.5) 60%, transparent);
}
[data-testid="stDataFrame"]:hover {
  border-color: rgba(255, 95, 31, 0.35);
  box-shadow: var(--if-glass-shine), 0 18px 40px -20px var(--if-accent-glow);
}
[data-testid="stDataFrame"] > div { border-radius: 11px; overflow: hidden; }
[data-testid="stCode"] { border-radius: 12px; box-shadow: var(--if-shadow); }

/* SQL colours in the theme: orange keywords, sand strings, steel numbers. */
[data-testid="stCode"] .token.keyword { color: #FF8A57; font-weight: 500; }
[data-testid="stCode"] .token.function { color: #FFB38A; }
[data-testid="stCode"] .token.string { color: #E9C98F; }
[data-testid="stCode"] .token.number, [data-testid="stCode"] .token.boolean { color: #9FB6CC; }
[data-testid="stCode"] .token.operator { color: #FF5F1F; }
[data-testid="stCode"] .token.punctuation { color: rgba(236, 232, 227, 0.45); }
[data-testid="stCode"] .token.comment { color: rgba(236, 232, 227, 0.38); font-style: italic; }
[data-testid="stCode"] code { color: #ECE8E3; }

/* ---------- Page header: section label, title, caption, orange rule ---------- */
h1 { letter-spacing: -0.025em; }
.if-eyebrow {
  display: inline-flex; align-items: center; gap: 8px;
  font-size: 0.7rem; font-weight: 650; letter-spacing: 0.16em; text-transform: uppercase;
  color: var(--if-accent-light); margin-bottom: -0.9rem;
}
.if-eyebrow::before {
  content: ""; width: 7px; height: 7px; border-radius: 50%;
  background: var(--if-accent); box-shadow: 0 0 10px 2px var(--if-accent-glow);
}
.if-rule {
  height: 2px; border-radius: 2px; margin: -0.2rem 0 0.4rem;
  background: linear-gradient(90deg, var(--if-accent) 0, var(--if-accent) 64px, rgba(255, 95, 31, 0.35) 64px,
                                     rgba(255, 255, 255, 0.07) 45%, transparent);
  box-shadow: 0 0 12px rgba(255, 95, 31, 0.25);
}

/* ---------- Sign-in screen ---------- */
[data-testid="stImage"] img { filter: drop-shadow(0 12px 32px rgba(255, 95, 31, 0.45)); }
.if-hero-points { display: flex; flex-wrap: wrap; gap: 8px; margin: 0.2rem 0 1rem; }
.if-chip {
  padding: 6px 12px; border-radius: 999px; font-size: 0.8rem; color: rgba(236, 232, 227, 0.85);
  background: linear-gradient(160deg, rgba(255, 255, 255, 0.10), rgba(255, 255, 255, 0.03));
  border: 1px solid var(--if-glass-line); box-shadow: var(--if-glass-shine);
}
/* ---------- Sidebar profile card ---------- */
.if-profile {
  margin-top: 0.2rem; padding: 12px; border-radius: 14px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.10), rgba(255, 255, 255, 0.03) 60%, rgba(255, 95, 31, 0.06));
  border: 1px solid var(--if-glass-line); box-shadow: var(--if-glass-shine), var(--if-shadow);
  backdrop-filter: var(--if-blur); -webkit-backdrop-filter: var(--if-blur);
}
.if-profile-top { display: flex; align-items: center; gap: 10px; }
.if-avatar {
  flex: none; width: 38px; height: 38px; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: 0.85rem; color: #FFFFFF; letter-spacing: 0.02em;
  background: linear-gradient(150deg, #FF8A57, #E5480F);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 0 0 2px rgba(255, 95, 31, 0.25), 0 6px 16px -6px var(--if-accent-glow);
}
.if-profile-who { min-width: 0; flex: 1; }
.if-profile-name { font-weight: 650; font-size: 0.92rem; color: #F4F0EB; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.if-profile-email { font-size: 0.74rem; color: rgba(236, 232, 227, 0.55); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.if-role {
  flex: none; padding: 2px 8px; border-radius: 999px; font-size: 0.66rem; font-weight: 700;
  letter-spacing: 0.08em; text-transform: uppercase; border: 1px solid;
}
.if-role-owner { color: #FF8A57; background: rgba(255, 95, 31, 0.14); border-color: rgba(255, 95, 31, 0.5); }
.if-role-preparer { color: #E9B872; background: rgba(233, 184, 114, 0.12); border-color: rgba(233, 184, 114, 0.45); }
.if-role-reviewer { color: #B9C4CF; background: rgba(185, 196, 207, 0.10); border-color: rgba(185, 196, 207, 0.35); }
.if-profile-note {
  margin-top: 10px; padding-top: 9px; border-top: 1px solid var(--if-glass-line-soft);
  font-size: 0.74rem; line-height: 1.35; color: rgba(236, 232, 227, 0.6);
  display: flex; gap: 6px; align-items: flex-start;
}
.if-profile-note::before { content: ""; flex: none; width: 7px; height: 7px; margin-top: 4px; border-radius: 50%; background: #4CC38A; box-shadow: 0 0 8px rgba(76, 195, 138, 0.6); }
.if-mode-guest::before { background: #8FA3B8; box-shadow: 0 0 8px rgba(143, 163, 184, 0.6); }
.if-mode-local::before { background: #E9B872; box-shadow: 0 0 8px rgba(233, 184, 114, 0.6); }
/* ---------- Receipt ---------- */
.if-receipt {
  padding: 16px 18px; border-radius: 16px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0.025) 55%, rgba(255, 95, 31, 0.04));
  border: 1px solid var(--if-glass-line); box-shadow: var(--if-glass-shine), var(--if-shadow);
  backdrop-filter: var(--if-blur); -webkit-backdrop-filter: var(--if-blur);
  font-size: 0.86rem;
}
.if-r-head { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 0.95rem; margin-bottom: 8px; }
.if-r-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--if-accent); box-shadow: 0 0 10px 2px var(--if-accent-glow); }
.if-r-row { display: grid; grid-template-columns: 92px 1fr; gap: 10px; padding: 7px 0; border-top: 1px solid var(--if-glass-line-soft); }
.if-r-k { font-size: 0.68rem; font-weight: 650; letter-spacing: 0.1em; text-transform: uppercase; color: rgba(236, 232, 227, 0.5); padding-top: 2px; }
.if-r-v { color: #ECE8E3; line-height: 1.45; overflow-wrap: anywhere; }
.if-r-v code, .if-r-comp code {
  font-family: "JetBrains Mono", monospace; font-size: 0.78rem; color: #F2B38F;
  background: rgba(0, 0, 0, 0.35); border: 1px solid var(--if-glass-line-soft); border-radius: 6px; padding: 1px 5px;
}
.if-r-comp { margin-top: 4px; font-size: 0.8rem; color: rgba(236, 232, 227, 0.7); }
.if-r-arrow { color: var(--if-accent-light); }
.if-r-foot { margin-top: 8px; padding-top: 8px; border-top: 1px solid var(--if-glass-line-soft); font-size: 0.72rem; color: rgba(236, 232, 227, 0.45); }

/* ---------- Code blocks: dark glass ---------- */
[data-testid="stCode"] pre {
  background: rgba(0, 0, 0, 0.45) !important;
  border: 1px solid var(--if-glass-line);
  border-radius: 12px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05);
}

/* KPI labels wrap instead of being cut off. */
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] div, [data-testid="stMetricLabel"] p {
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important; height: auto !important;
}

/* ---------- Ask page: how it works ---------- */
.if-steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 4px; }
.if-step {
  display: flex; gap: 12px; padding: 14px; border-radius: 14px;
  background: linear-gradient(150deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.02));
  border: 1px solid var(--if-glass-line-soft); box-shadow: var(--if-glass-shine);
}
.if-step-n {
  flex: none; width: 28px; height: 28px; border-radius: 8px; display: flex; align-items: center; justify-content: center;
  font-weight: 700; font-size: 0.85rem; color: #FFFFFF; background: linear-gradient(160deg, #FF7A45, #E5480F);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 4px 14px -4px var(--if-accent-glow);
}
.if-step b { display: block; font-size: 0.9rem; margin-bottom: 2px; }
.if-step span { display: block; font-size: 0.8rem; color: rgba(236, 232, 227, 0.62); line-height: 1.4; }
/* ---------- Motion: cards rise in, the background light drifts, panels lift on hover ---------- */
@keyframes if-rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes if-drift {
  0%   { transform: translate3d(0, 0, 0) scale(1); }
  50%  { transform: translate3d(-3%, 2%, 0) scale(1.06); }
  100% { transform: translate3d(2%, -2%, 0) scale(1.02); }
}
[data-testid="stAppViewContainer"]::before { animation: if-drift 24s ease-in-out infinite alternate; }
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"][data-test-scroll-behavior],
[data-testid="stDataFrame"], [data-testid="stCode"], [data-testid="stForm"], [data-testid="stTabs"],
.if-receipt, .if-step, .if-profile {
  animation: if-rise 0.55s cubic-bezier(0.2, 0.7, 0.2, 1) both;
}
[data-testid="stColumn"]:nth-child(2) [data-test-scroll-behavior], .if-step:nth-child(2) { animation-delay: 0.06s; }
[data-testid="stColumn"]:nth-child(3) [data-test-scroll-behavior], .if-step:nth-child(3) { animation-delay: 0.12s; }
[data-testid="stColumn"]:nth-child(4) [data-test-scroll-behavior] { animation-delay: 0.18s; }
.if-step, .if-receipt, .if-profile { transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease; }
.if-step:hover, .if-receipt:hover, .if-profile:hover {
  transform: translateY(-2px);
  border-color: rgba(255, 95, 31, 0.35);
  box-shadow: var(--if-glass-shine), 0 18px 40px -20px var(--if-accent-glow);
}
[data-testid="stExpander"] details { transition: border-color 0.2s ease; }
[data-testid="stExpander"] details:hover { border-color: rgba(255, 95, 31, 0.35) !important; }
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"],
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
  transition: transform 0.15s ease, box-shadow 0.2s ease, border-color 0.2s ease, background 0.2s ease;
}
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover,
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover { transform: translateY(-1px); }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
</style>
"""


def apply() -> None:
    """Logo plus the glass CSS. Call once, right after st.set_page_config."""
    st.logo(LOGO, icon_image=MARK, size="large")
    st.html(_CSS)


def page_header(title: str, caption: str, section: str = "") -> None:
    """Section label, title, caption and a thin orange rule."""
    if section:
        st.html(f'<div class="if-eyebrow">{section}</div>')
    st.title(title)
    st.caption(caption)
    st.html('<div class="if-rule"></div>')
