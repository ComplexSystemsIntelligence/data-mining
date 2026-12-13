"""Pannon Plant – the book's engineering running case.

Three product grades (A, B, C) are produced in campaigns in a continuously operated
stirred tank reactor (CSTR). The simulator is simplified but physically consistent:

* first-order exothermic reaction with Arrhenius kinetics, steady-state CSTR conversion
  :math:`X = k\\tau/(1+k\\tau)`;
* a cooling jacket whose heat transfer coefficient (UA) gradually deteriorates between two
  cleanings because of fouling – in summer, with warmer cooling water, this can lead to
  saturation of the cooling;
* 10-minute sampling, measurement noise, dropped measurements, a laboratory sample every 4 hours;
* faults planted at known times (sensor drift, feed disturbance, valve stiction,
  cooling-water failure) and cleaning shutdowns.

Since the faults and the operating states are known, the results of anomaly detection,
classification and regression methods can be evaluated exactly.

Main function: :func:`generate_plant`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

R_GAS = 8.314          # J/(mol K)
EA = 60_000.0          # activation energy, J/mol
K0 = 1.7e9             # pre-exponential factor, 1/h
DH = 80_000.0          # heat of reaction (exothermic), J/mol
V_REACTOR = 10.0       # m3
RHO_CP = 1161.0        # water: W/(K · m3/h)
UA0 = 7.0              # clean heat exchanger, kW/K
FC_MAX = 9.0           # maximum of the cooling-water valve, m3/h

GRADES = {  # grade: (T setpoint °C, feed m3/h, feed concentration mol/L, mixer kW)
    "A": (82.0, 11.0, 2.0, 15.0),
    "B": (86.0, 10.0, 2.2, 18.0),
    "C": (90.0, 12.0, 1.8, 13.0),
}


@dataclass
class PlantData:
    """The generated plant data and the ground truth."""
    measurements: pd.DataFrame      # 10-minute process data
    hourly: pd.DataFrame            # hourly aggregates (data warehouse, time series)
    alarms: pd.DataFrame            # alarm log (event sequence)
    lab: pd.DataFrame               # laboratory samples
    truth: dict = field(default_factory=dict)


def _ar1(rng, n, phi, sigma):
    e = rng.normal(0, sigma * np.sqrt(1 - phi ** 2), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sigma)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return x


def _lag(x, alpha):
    """First-order lag (discrete filter): y_k = y_{k-1} + alpha (x_k - y_{k-1})."""
    y = np.empty_like(x)
    y[0] = x[0]
    for i in range(1, len(x)):
        y[i] = y[i - 1] + alpha * (x[i] - y[i - 1])
    return y


def conversion(T_celsius, F):
    """Steady-state CSTR conversion for a first-order reaction."""
    k = K0 * np.exp(-EA / (R_GAS * (np.asarray(T_celsius) + 273.15)))
    tau = V_REACTOR / np.maximum(F, 1e-6)
    return k * tau / (1 + k * tau)


def generate_plant(seed: int = 2026, start: str = "2025-01-01", days: int = 365,
                   freq_min: int = 10) -> PlantData:
    """Generating one year of process data for the Pannon Plant.

    Returns
    -------
    PlantData
        ``measurements`` (10-minute measurements), ``hourly`` (hourly aggregates),
        ``alarms`` (alarm log), ``lab`` (lab samples) and ``truth`` (faults, cleanings).
    """
    rng = np.random.default_rng(seed)
    t = pd.date_range(start, periods=days * 24 * 60 // freq_min, freq=f"{freq_min}min")
    n = len(t)
    hours = (t - t[0]) / pd.Timedelta(hours=1)
    doy = t.dayofyear.values
    hod = t.hour.values + t.minute.values / 60

    # ---------------- ambient ----------------
    T_amb = (11.5 + 11.0 * np.sin(2 * np.pi * (doy - 110) / 365.25)
             + 4.0 * np.sin(2 * np.pi * (hod - 9) / 24) + _ar1(rng, n, 0.995, 1.8))

    # ---------------- product campaigns ----------------
    grade = np.empty(n, dtype=object)
    i = 0
    seq = []
    while i < n:
        g = rng.choice(list(GRADES), p=[0.45, 0.35, 0.20])
        if seq and g == seq[-1]:
            g = rng.choice([x for x in GRADES if x != g])
        length = int(rng.integers(3, 11) * 24 * 60 / freq_min)
        grade[i:i + length] = g
        seq.append(g)
        i += length
    T_sp = np.array([GRADES[g][0] for g in grade])
    F_nom = np.array([GRADES[g][1] for g in grade])
    c_nom = np.array([GRADES[g][2] for g in grade])
    P_mix_nom = np.array([GRADES[g][3] for g in grade])

    # ---------------- cleanings and fouling ----------------
    clean_days = np.cumsum(rng.integers(42, 58, size=12))
    clean_days = clean_days[clean_days < days - 5]
    clean_idx = [int(d * 24 * 60 / freq_min) for d in clean_days]
    fouling = np.zeros(n)
    last = 0
    for k in range(n):
        if clean_idx and k in clean_idx:
            last = k
        fouling[k] = min(1.0, (k - last) * freq_min / (60 * 24) / 60.0)  # saturates within 60 days
    UA = UA0 * (1 - 0.40 * fouling)
    stop = np.zeros(n, dtype=bool)  # 8-hour cleaning shutdown
    for k in clean_idx:
        stop[k:k + 8 * 60 // freq_min] = True

    # ---------------- planted faults ----------------
    fault = np.array(["normal"] * n, dtype=object)
    faults = []

    def window(day, dur_h):
        a = int(day * 24 * 60 / freq_min) + int(rng.integers(0, 24 * 60 // freq_min))
        return a, min(n, a + int(dur_h * 60 / freq_min))

    plan = [("sensor_drift", [40, 190, 300], 120), ("feed_disturbance", [75, 230], 48),
            ("valve_stiction", [120, 265], 72), ("coolant_failure", [150, 163, 178, 191, 204, 216, 229, 243], 5)]
    for name, day_list, dur in plan:
        for d in day_list:
            a, b = window(d, dur)
            fault[a:b] = name
            faults.append({"fault": name, "start": t[a], "end": t[b - 1]})
    fault[stop] = "cleaning"

    # ---------------- feed ----------------
    F = F_nom * (1 + _ar1(rng, n, 0.98, 0.03))
    c_in = c_nom * (1 + _ar1(rng, n, 0.99, 0.025))
    c_in[fault == "feed_disturbance"] *= 0.85
    T_in = T_sp - 10 + 0.15 * (T_amb - 12) + _ar1(rng, n, 0.95, 0.4)   # preheated feed
    F[stop] = 0.0

    # ---------------- cooling water ----------------
    T_cw = 18 + 0.45 * (T_amb - 12) + _ar1(rng, n, 0.97, 0.5)
    T_cw[fault == "coolant_failure"] += 12.0

    # ---------------- sensor drift: the measured temperature is higher than the true one ----------------
    drift = np.zeros(n)
    for f in faults:
        if f["fault"] == "sensor_drift":
            m = (t >= f["start"]) & (t <= f["end"])
            drift[m] = np.linspace(0, 4.0, m.sum())
    # the controller keeps the measured value at the setpoint -> the true temperature is lower
    T_true_target = T_sp - drift + _ar1(rng, n, 0.9, 0.25)

    # ---------------- heat balance and cooling ----------------
    X0 = conversion(T_true_target, F)
    Q_rx = DH * (F / 3600) * (c_in * 1000) * X0 / 1000        # kW
    Q_sens = RHO_CP * F * (T_true_target - T_in) / 1000         # kW
    Q_c = np.maximum(Q_rx - Q_sens, 1.0)
    denom = 2 * RHO_CP / 1000 * (T_true_target - T_cw - Q_c / UA)
    Fc_req = np.where(denom > 0.05, Q_c / np.maximum(denom, 0.05), FC_MAX * 2)
    Fc = np.minimum(Fc_req, FC_MAX)
    # saturated cooling -> overheating
    sat = Fc_req > FC_MAX
    Q_max = UA * (T_true_target - T_cw - Q_c / (2 * RHO_CP / 1000 * FC_MAX))
    dT = np.where(sat, np.clip((Q_c - np.maximum(Q_max, 0)) / (UA + RHO_CP * F / 1000), 0, 15), 0)
    T_true = _lag(T_true_target + dT, 0.35)
    # valve stiction: sawtooth-like oscillation in the cooling-water flow and the temperature
    osc = np.where(fault == "valve_stiction",
                   np.sign(np.sin(2 * np.pi * hours / 0.75)) * 1.1, 0.0)
    Fc = _lag(Fc, 0.5) + osc + rng.normal(0, 0.05, n)
    T_true = T_true + 0.6 * np.where(fault == "valve_stiction", np.sin(2 * np.pi * hours / 0.75 - 1.0), 0.0)
    Fc[stop] = 0.0

    X = conversion(T_true, F)
    c_out = c_in * X                                             # product concentration, mol/L
    impurity = 0.45 + 0.25 * np.exp(0.45 * np.clip(T_true - T_sp, -10, 12)) + _ar1(rng, n, 0.9, 0.04)
    T_meas = T_true + drift + rng.normal(0, 0.15, n)
    P = 2.0 + 0.025 * (T_true - 80) + 0.04 * F + _ar1(rng, n, 0.9, 0.03)
    P_mix = P_mix_nom * (1 + 0.01 * (c_in - c_nom)) + rng.normal(0, 0.4, n)
    P_mix[stop] = 0.0
    E = 35 + P_mix + 2.4 * Fc + 0.09 * Q_sens + rng.normal(0, 1.2, n)

    # specification: the concentration belonging to the nominal conversion of each grade ±5%
    c_target = np.array([GRADES[g][2] for g in grade]) * conversion(T_sp, F_nom)
    in_spec = (np.abs(c_out - c_target) <= 0.05 * c_target) & (impurity <= 1.5)

    df = pd.DataFrame({
        "time": t,
        "grade": grade,
        "T_ambient": T_amb.round(2),
        "F_feed": F.round(3),
        "c_feed": c_in.round(4),
        "T_feed": T_in.round(2),
        "T_reactor": T_meas.round(2),
        "T_setpoint": T_sp,
        "F_coolant": np.maximum(Fc, 0).round(3),
        "T_coolant": T_cw.round(2),
        "P_reactor": P.round(3),
        "P_mixer": P_mix.round(2),
        "E_power": E.round(1),
    })
    # lab samples every 4 hours: product concentration and impurity content
    lab_mask = (t.hour % 4 == 2) & (t.minute == 0) & ~stop
    lab = pd.DataFrame({"time": t[lab_mask], "grade": grade[lab_mask],
                        "c_product": (c_out[lab_mask] + rng.normal(0, 0.015, lab_mask.sum())).round(4),
                        "impurity": (impurity[lab_mask] + rng.normal(0, 0.03, lab_mask.sum())).round(3)})
    lab["in_spec"] = in_spec[lab_mask]
    df["c_product_lab"] = np.nan
    df.loc[lab_mask, "c_product_lab"] = lab.c_product.values

    # ---------------- measurement errors: dropouts and spikes ----------------
    for col in ["T_reactor", "F_coolant", "P_reactor", "T_coolant"]:
        miss = rng.random(n) < 0.003
        df.loc[miss, col] = np.nan
        spike = rng.random(n) < 0.0007
        df.loc[spike, col] = df.loc[spike, col] * rng.choice([0.0, 1.6], spike.sum())
    df.loc[stop, ["T_reactor", "P_reactor"]] = np.nan

    # ---------------- hourly aggregation ----------------
    num = df.drop(columns=["grade"]).set_index("time")
    hourly = num.resample("1h").mean()
    hourly["grade"] = df.set_index("time")["grade"].resample("1h").agg(lambda s: s.mode().iat[0])
    hourly["shift"] = pd.cut(hourly.index.hour, [-1, 5, 13, 21, 23],
                             labels=["night", "morning", "afternoon", "night"], ordered=False)
    hourly = hourly.reset_index()

    alarms = _alarm_log(df, fault, lab)

    truth = {
        "fault": pd.Series(fault, index=t, name="fault"),
        "faults": pd.DataFrame(faults).sort_values("start").reset_index(drop=True),
        "cleanings": pd.Series(t[clean_idx], name="cleaning"),
        "fouling": pd.Series(fouling, index=t, name="fouling"),
        "T_true": pd.Series(T_true, index=t, name="T_true"),
        "c_product": pd.Series(c_out, index=t, name="c_product"),
        "impurity": pd.Series(impurity, index=t, name="impurity"),
        "in_spec": pd.Series(in_spec, index=t, name="in_spec"),
    }
    return PlantData(measurements=df, hourly=hourly, alarms=alarms, lab=lab, truth=truth)


def _alarm_log(df: pd.DataFrame, fault: np.ndarray, lab: pd.DataFrame) -> pd.DataFrame:
    """Alarm log: an alarm is raised when its condition switches from false to true."""
    x = df.ffill()
    osc = x.F_coolant.rolling(6, min_periods=3).std() > 0.6
    cond = {
        "T_HIGH": x.T_reactor > x.T_setpoint + 1.5,
        "COOLING_SATURATED": x.F_coolant > 0.95 * FC_MAX,
        "COOLANT_HOT": x.T_coolant > 25.0,
        "PRESSURE_HIGH": x.P_reactor > 2.85,
        "FEED_CONC_LOW": x.c_feed < 0.9 * x.c_feed.rolling(144, min_periods=10).median(),
        "COOLANT_OSCILLATION": osc,
        "FEED_STOPPED": x.F_feed < 1.0,
    }
    rows = []
    for name, c in cond.items():
        c = c.fillna(False).to_numpy()
        onset = np.flatnonzero(c[1:] & ~c[:-1]) + 1
        # 30-minute "deadband": an alarm should not repeat continuously
        last = -10 ** 9
        for k in onset:
            if k - last >= 3:
                rows.append((df.time.iat[k], name))
                last = k
    for _, r in lab[~lab.in_spec].iterrows():
        rows.append((r.time + pd.Timedelta(minutes=50), "QUALITY_DEVIATION"))
    out = pd.DataFrame(rows, columns=["time", "alarm"]).sort_values("time").reset_index(drop=True)
    return out


# ---------------------------------------------------------------------------
# Shift log: short free-text entries written by the operators (Chapter 13).
# It uses its own random number generator, so it does not change the measurement data.
# The style of the entries follows real logs: abbreviations, typos, sloppy spelling.
# ---------------------------------------------------------------------------
_LOG = {
    "coolant_failure": [
        "cooling water temp high, cooling at max", "CW temperature rising, call utilities",
        "coolin water warm, reactor T going up", "cooling water supply warm, cooling tower?",
        "cooling saturated, T high alarm", "CW temp above 30 deg, reduced the load",
        "cooling water supply problem, utilities notified", "reactor heating up, cooling water not cooling properly",
    ],
    "valve_stiction": [
        "cooling water valve sticking, flow fluctuating", "valve stuck, switched to manual",
        "CW control valve jerking, maintenance notified", "cooling water flow oscillating, valve?",
        "valve not following setpoint, jumping", "contrl valve sticking, position fluctuating",
        "cooling water flow swinging, get valve checked", "valve positioner may be faulty, T swinging",
    ],
    "feed_disturbance": [
        "feed conc. low, lab notified", "feed diluted, check raw material batch",
        "feed concentraton dropped, new tank?", "raw material more dilute than usual",
        "feed sample weak, warehouse notified", "conc. low in feed, product will be weak",
        "feed conc low alarm, wrote down batch number", "raw material quality suspicious, lab checking",
    ],
    "sensor_drift": [
        "T reading suspicious, does not match pressure", "thermometer drifted? differs from manual reading",
        "reactor T signal odd, pressure lower than usual", "request thermocouple calibration",
        "T transmitter deviates from handheld meter", "thermometr suspicious, instrument shop notified",
        "temperature signal creeping slowly, check", "pressure and T dont match, need instrument tech",
    ],
    "routine": [
        "shift handover ok", "sampling done", "all parameters ok",
        "grade change completed ok", "no unusual events", "filter replaced",
        "mixer ok, no noise", "ok, lab sample sent", "production as planned",
        "daily walkround done, ok", "shift handovr ok", "mixer lubricated",
    ],
    "cleaning": [
        "shutdown for cleaning", "cooling jacket cleaning, shut down", "CIP cleaning in progress",
        "restart after cleaning", "shutdown for cleanin, restart tomorrow",
    ],
}

# sloppy typing: a few common letter drops (the English counterpart of missing accents)
_SLOPPY = str.maketrans({"'": None, "-": " "})


def generate_shift_log(plant: PlantData, seed: int = 2026) -> pd.DataFrame:
    """Shift log entries for the fault events, cleanings and routine shifts.

    Returns ``time``, ``shift``, ``text`` and – for evaluation only – ``event``
    (the type of event behind the entry).
    """
    rng = np.random.default_rng(seed + 13)
    rows = []

    def add(t, kind):
        txt = rng.choice(_LOG[kind])
        if rng.random() < 0.25:                      # a second, short addition
            txt += ", " + rng.choice(["under observation", "reported to shift supervisor", "to be contd.",
                                      "next shift to watch", "entered in fault ticket"])
        if rng.random() < 0.15:                      # sloppy typing: lower case, no punctuation
            txt = txt.lower().translate(_SLOPPY).replace(".", "")
        rows.append({"time": t, "text": txt, "event": kind})

    for _, f in plant.truth["faults"].iterrows():
        n = 1 + int((f.end - f.start) / pd.Timedelta(hours=12))
        for k in range(min(n, 6)):
            add(f.start + pd.Timedelta(minutes=int(rng.integers(20, 90))) + k * pd.Timedelta(hours=12), f.fault)
    for d in plant.truth["cleanings"]:
        add(pd.Timestamp(d) + pd.Timedelta(hours=int(rng.integers(1, 6))), "cleaning")
    days = pd.date_range(plant.measurements.time.min().normalize(), plant.measurements.time.max().normalize(), freq="D")
    for d in days:
        for start in (6, 14, 22):                    # three-shift pattern
            if rng.random() < 0.35:
                add(d + pd.Timedelta(hours=start + 7, minutes=int(rng.integers(0, 50))), "routine")
    out = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    h = out.time.dt.hour
    out.insert(1, "shift", np.select([(h >= 6) & (h < 14), (h >= 14) & (h < 22)], ["morning", "afternoon"], "night"))
    return out
