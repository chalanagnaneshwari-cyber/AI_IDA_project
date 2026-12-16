import pandas as pd
import os


# ==========================================
# HISTORY STORAGE
# ==========================================

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

HISTORY_FILE = os.path.join(
    BASE_DIR,
    "data",
    "live_car_history.csv"
)


def save_reading(reading):

    new_data = pd.DataFrame([reading])

    # If history doesn't exist, create it
    if not os.path.exists(HISTORY_FILE):

        new_data.to_csv(
            HISTORY_FILE,
            index=False
        )

    else:

        # Add new reading without deleting old history
        new_data.to_csv(
            HISTORY_FILE,
            mode="a",
            header=False,
            index=False
        )


def load_history():

    if os.path.exists(HISTORY_FILE):

        return pd.read_csv(HISTORY_FILE)

    # Empty history
    return pd.DataFrame()