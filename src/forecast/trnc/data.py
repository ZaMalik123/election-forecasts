"""Static inputs for the TRNC 2026 model."""
from datetime import date

import pandas as pd

from forecast import config

ELECTION = date(2026, 12, 6)
PARTIES = ["CTP", "UBP", "YDP", "DP", "TDP", "HP", "OTH"]  # OTH = TAM, BY, independents
THRESHOLD = 0.05  # share of national valid votes

# 2022 result (YSK final, % of valid votes); OTH = Independence Path 1.94 + TKP-YG 1.56 + independents
RESULT_2022 = {"CTP": 31.91, "UBP": 39.61, "YDP": 6.44, "DP": 7.42, "TDP": 4.40, "HP": 6.69, "OTH": 3.52}
SEATS_2022 = {"UBP": 24, "CTP": 18, "DP": 3, "HP": 3, "YDP": 2}
DISTRICT_SEATS_2022 = {"Lefkoşa": 16, "Gazimağusa": 13, "Girne": 11, "İskele": 5, "Güzelyurt": 3, "Lefke": 2}

# 2026 apportionment (YSK): Girne +1, Gazimağusa -1
DISTRICT_SEATS = {"Lefkoşa": 16, "Gazimağusa": 12, "Girne": 12, "İskele": 5, "Güzelyurt": 3, "Lefke": 2}
# ballot boxes per district for 2026, used as turnout weights
DISTRICT_BOXES = {"Lefkoşa": 323, "Gazimağusa": 249, "Girne": 217, "İskele": 108, "Güzelyurt": 66, "Lefke": 35}
# Erhürman share by district, 2025 presidential (early count), national 62.76
ERHURMAN_2025 = {"Lefkoşa": 68.54, "Gazimağusa": 59.54, "Girne": 63.69, "İskele": 51.44, "Güzelyurt": 62.74, "Lefke": 61.60}

POLLS = config.DATA_MANUAL / "trnc_2026_polls.csv"


def polls(include_only=True) -> pd.DataFrame:
    df = pd.read_csv(POLLS, parse_dates=["start", "end"])
    if include_only:
        df = df[df.include == 1].copy()
    df["mid"] = df.start + (df.end - df.start) / 2
    return df.reset_index(drop=True)
