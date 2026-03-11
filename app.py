import streamlit as st
import json
import re

# ── Position full name → abbreviation ─────────────────────────────────────────
POSITION_MAP = {
    "goalkeeper": "GK",
    "centre-back": "CB", "center-back": "CB",
    "right-back": "RB", "left-back": "LB",
    "right back": "RB", "left back": "LB",
    "sweeper": "SW",
    "defensive midfield": "DM", "defensive midfielder": "DM",
    "central midfield": "CM", "central midfielder": "CM",
    "centre midfield": "CM",
    "attacking midfield": "AM", "attacking midfielder": "AM",
    "right midfield": "RM", "left midfield": "LM",
    "right midfielder": "RM", "left midfielder": "LM",
    "right winger": "RW", "left winger": "LW",
    "right wing": "RW", "left wing": "LW",
    "centre-forward": "ST", "center-forward": "ST",
    "centre forward": "ST", "center forward": "ST",
    "striker": "ST",
    "forward": "FW", "midfielder": "MID", "defender": "DEF",
}

POSITION_ORDER = {
    "GK":  0,
    "RB":  1, "RWB": 2,
    "SW":  3, "CB":  4, "DEF": 5,
    "LWB": 6, "LB":  7,
    "DM":  8,
    "RM":  9,
    "CM": 10, "MID": 11,
    "AM": 12,
    "LM": 13,
    "RW": 14,
    "ST": 15, "CF": 16, "FW": 17,
    "LW": 18,
}

def position_sort_key(pos: str) -> int:
    return POSITION_ORDER.get(pos.upper(), 99)

def abbreviate_position(full: str) -> str:
    return POSITION_MAP.get(full.strip().lower(), full.strip().upper())

def parse_value(value_str: str):
    if not value_str:
        return None
    s = value_str.strip().replace("€", "").replace(",", ".")
    try:
        if s.endswith("m"):
            return round(float(s[:-1]) * 1_000_000)
        if s.endswith("k"):
            return round(float(s[:-1]) * 1_000)
    except ValueError:
        pass
    return None

def _is_noise_line(line: str) -> bool:
    if not line:
        return True
    if re.match(r"^Foreigners:", line):
        return True
    return False

def _parse_single_team(lines: list, power: int, formation: str) -> dict:
    coach = ""
    starters = []
    substitutes = []
    section = None
    i = 0
    SECTION_HEADERS = {"Starting Line-up", "Substitutes", "Manager"}

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()

        if _is_noise_line(line):
            i += 1
            continue

        if line == "Starting Line-up":
            section = "starting"; i += 1; continue
        if line == "Substitutes":
            section = "substitutes"; i += 1; continue
        if line == "Manager":
            section = "manager"; i += 1; continue

        if section == "manager":
            if not coach:
                name_part = line.split("\t")[0].strip()
                if name_part and not re.match(r"^\d+\s*years?\s*old$", name_part):
                    coach = name_part
            i += 1
            continue

        if section in ("starting", "substitutes"):
            num_match = re.match(r"^(\d+)\t?$", raw)
            if num_match:
                number = int(num_match.group(1))
                i += 1
                if i >= len(lines):
                    break

                name_line = lines[i].strip()
                if "\t" in name_line:
                    name_line = name_line.split("\t", 1)[1].strip()

                name_age = re.match(r"^(.+?)\s*\((\d+)\s*years?\s*old\)\s*$", name_line)
                if not name_age:
                    i += 1
                    continue

                name = name_age.group(1).strip()
                i += 1

                position_abbr = ""
                if i < len(lines):
                    pos_line = lines[i].strip()
                    if (pos_line
                            and not re.match(r"^\d+\t?$", lines[i])
                            and pos_line not in SECTION_HEADERS
                            and not re.search(r"\(\d+\s*years?\s*old\)", pos_line)):
                        raw_pos = pos_line.split(",")[0].strip()
                        position_abbr = abbreviate_position(raw_pos)
                        i += 1

                while i < len(lines):
                    peek = lines[i].strip()
                    if not peek:
                        i += 1; break
                    if re.match(r"^\d+\t?$", lines[i]): break
                    if peek in SECTION_HEADERS: break
                    if re.search(r"\(\d+\s*years?\s*old\)", peek): break
                    i += 1

                player = {"name": name, "number": number, "position": position_abbr}
                if section == "starting":
                    starters.append(player)
                else:
                    substitutes.append(player)
                continue

        i += 1

    starters_sorted = sorted(starters, key=lambda p: position_sort_key(p["position"]))
    all_players = []
    for idx, p in enumerate(starters_sorted, start=1):
        all_players.append({**p, "formation": idx})
    for p in substitutes:
        all_players.append({**p, "formation": 0})

    return {
        "power": power,
        "formation": formation,
        "coach": coach,
        "all_players": all_players,
    }


def split_two_teams(text: str) -> tuple:
    lines = [l.rstrip() for l in text.strip().splitlines()]
    strip = [l.strip() for l in lines]

    sl_idx = [i for i, l in enumerate(strip) if l == "Starting Line-up"]
    sb_idx = [i for i, l in enumerate(strip) if l == "Substitutes"]
    mg_idx = [i for i, l in enumerate(strip) if l == "Manager"]

    if len(sl_idx) < 2:
        return lines, []

    def _block(anchors, team_idx, next_anchors_list):
        if team_idx >= len(anchors):
            return []
        start = anchors[team_idx]
        candidates = []
        for other in next_anchors_list:
            for idx in other:
                if idx > start:
                    candidates.append(idx)
        end = min(candidates) if candidates else len(lines)
        return lines[start:end]

    all_anchors = [sl_idx, sb_idx, mg_idx]

    t1_start   = _block(sl_idx, 0, all_anchors)
    t2_start   = _block(sl_idx, 1, all_anchors)
    t1_subs    = _block(sb_idx, 0, all_anchors)
    t2_subs    = _block(sb_idx, 1, all_anchors)
    t1_manager = _block(mg_idx, 0, all_anchors)
    t2_manager = _block(mg_idx, 1, all_anchors)

    return (t1_start + t1_subs + t1_manager,
            t2_start + t2_subs + t2_manager)


def parse_lineup_text(text: str, power1: int, formation1: str,
                      power2: int = 0, formation2: str = "") -> list:
    t1_lines, t2_lines = split_two_teams(text)
    results = []
    if t1_lines:
        results.append(_parse_single_team(t1_lines, power1, formation1))
    if t2_lines:
        results.append(_parse_single_team(t2_lines, power2, formation2 or formation1))
    return results


# ── Streamlit UI ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="⚽ Lineup → JSON Converter",
    page_icon="⚽",
    layout="wide",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@700;800&display=swap');

html, body, [class*="css"] {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: 'Space Mono', monospace;
}
h1, h2, h3 { font-family: 'Syne', sans-serif; }

.stTextArea textarea {
    background-color: #161b22 !important;
    color: #e6edf3 !important;
    font-family: 'Space Mono', monospace !important;
    font-size: 13px !important;
    border: 1px solid #30363d !important;
    border-radius: 6px !important;
}
.stNumberInput input, .stTextInput input {
    background-color: #161b22 !important;
    color: #f2cc60 !important;
    font-family: 'Space Mono', monospace !important;
    border: 1px solid #30363d !important;
    border-radius: 6px !important;
}
.stButton > button {
    background-color: #238636 !important;
    color: white !important;
    font-family: 'Syne', sans-serif !important;
    font-weight: 700 !important;
    font-size: 16px !important;
    border: none !important;
    border-radius: 6px !important;
    padding: 0.5rem 2rem !important;
    width: 100%;
}
.stButton > button:hover {
    background-color: #3fb950 !important;
}
.json-box {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 16px;
    font-family: 'Space Mono', monospace;
    font-size: 12px;
    color: #79c0ff;
    white-space: pre-wrap;
    overflow-x: auto;
    max-height: 520px;
    overflow-y: auto;
}
.status-box {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 10px 16px;
    font-family: 'Space Mono', monospace;
    font-size: 12px;
    color: #8b949e;
    margin-top: 8px;
}
.label-team1 { color: #58a6ff; font-family: 'Space Mono', monospace; font-weight: 700; font-size: 13px; }
.label-team2 { color: #f78166; font-family: 'Space Mono', monospace; font-weight: 700; font-size: 13px; }
label { color: #8b949e !important; font-family: 'Space Mono', monospace !important; font-size: 12px !important; }
.block-container { padding-top: 1.5rem !important; }
</style>
""", unsafe_allow_html=True)

# Header
st.markdown("# ⚽ Lineup Text → JSON")
st.markdown("<span style='color:#8b949e; font-family:Space Mono,monospace; font-size:13px;'>Paste raw lineup text · fill metadata · Convert</span>", unsafe_allow_html=True)
st.markdown("<hr style='border-color:#30363d; margin: 0.5rem 0 1rem 0;'>", unsafe_allow_html=True)

# Metadata row
col1, col2, col3, col4, col5 = st.columns([1, 1, 0.1, 1, 1])
with col1:
    st.markdown("<div class='label-team1'>TEAM 1</div>", unsafe_allow_html=True)
    power1 = st.number_input("Power", value=80, min_value=0, max_value=100, key="p1", label_visibility="visible")
with col2:
    st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
    formation1 = st.text_input("Formation", value="4-3-3", key="f1")
with col3:
    st.markdown("<div style='color:#30363d; text-align:center; padding-top:40px; font-size:20px;'>│</div>", unsafe_allow_html=True)
with col4:
    st.markdown("<div class='label-team2'>TEAM 2</div>", unsafe_allow_html=True)
    power2 = st.number_input("Power", value=80, min_value=0, max_value=100, key="p2", label_visibility="visible")
with col5:
    st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
    formation2 = st.text_input("Formation", value="4-3-3", key="f2")

st.markdown("<span style='color:#8b949e; font-family:Space Mono,monospace; font-size:11px;'>(coach & team name read automatically)</span>", unsafe_allow_html=True)
st.markdown("<hr style='border-color:#30363d; margin: 0.8rem 0;'>", unsafe_allow_html=True)

# Main panels
left, mid, right = st.columns([2, 0.3, 2])

with left:
    st.markdown("<div class='label-team1' style='color:#8b949e; margin-bottom:6px;'>INPUT TEXT</div>", unsafe_allow_html=True)
    raw_input = st.text_area(
        "input",
        height=460,
        placeholder="Paste lineup text here...\n\nSupports single team or two-team (interleaved) format.\nCtrl+Enter or click Convert to process.",
        label_visibility="collapsed",
        key="raw_input"
    )

with mid:
    st.markdown("<div style='height: 30px'></div>", unsafe_allow_html=True)
    convert = st.button("→", key="convert_btn")

with right:
    out_col1, out_col2 = st.columns(2)
    with out_col1:
        st.markdown("<div class='label-team1' style='margin-bottom:6px;'>TEAM 1 JSON</div>", unsafe_allow_html=True)
        team1_placeholder = st.empty()
    with out_col2:
        st.markdown("<div class='label-team2' style='margin-bottom:6px;'>TEAM 2 JSON</div>", unsafe_allow_html=True)
        team2_placeholder = st.empty()

# Status bar
status_placeholder = st.empty()
status_placeholder.markdown("<div class='status-box'>Ready — paste lineup text and press Convert.</div>", unsafe_allow_html=True)

# ── Conversion logic ───────────────────────────────────────────────────────────
if convert:
    if not raw_input.strip():
        status_placeholder.markdown("<div class='status-box'>⚠ No input text.</div>", unsafe_allow_html=True)
    else:
        try:
            p1 = int(power1)
            f1 = formation1.strip() or "4-4-2"
            p2 = int(power2)
            f2 = formation2.strip() or "4-4-2"

            data = parse_lineup_text(raw_input, p1, f1, p2, f2)

            json1 = json.dumps(data[0], indent=4, ensure_ascii=False) if len(data) > 0 else ""
            json2 = json.dumps(data[1], indent=4, ensure_ascii=False) if len(data) > 1 else ""

            with out_col1:
                team1_placeholder.markdown(f"<div class='json-box'>{json1}</div>", unsafe_allow_html=True)
            with out_col2:
                team2_placeholder.markdown(f"<div class='json-box'>{json2 if json2 else '<span style=\"color:#8b949e\">No second team found.</span>'}</div>", unsafe_allow_html=True)

            # Download buttons
            with out_col1:
                if json1:
                    st.download_button("⬇ Download Team 1 JSON", json1, file_name="team1.json", mime="application/json")
            with out_col2:
                if json2:
                    st.download_button("⬇ Download Team 2 JSON", json2, file_name="team2.json", mime="application/json")

            # Status
            parts = []
            for idx, team in enumerate(data, start=1):
                starters = sum(1 for p in team["all_players"] if p["formation"] > 0)
                subs     = sum(1 for p in team["all_players"] if p["formation"] == 0)
                parts.append(
                    f"Team {idx}: {starters} starters · {subs} subs · "
                    f"Coach: {team['coach'] or '—'} · {team['formation']} · Power: {team['power']}"
                )
            status_placeholder.markdown(f"<div class='status-box'>✓ &nbsp; {'  ||  '.join(parts)}</div>", unsafe_allow_html=True)

        except Exception as exc:
            status_placeholder.markdown(f"<div class='status-box' style='color:#f85149;'>✗ Error: {exc}</div>", unsafe_allow_html=True)
