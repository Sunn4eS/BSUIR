import json
import math
import warnings
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import shap
import statsmodels.api as sm
from scipy import stats
from scipy.cluster.hierarchy import linkage, fcluster
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LassoCV, RidgeCV
from sklearn.metrics import (
    calinski_harabasz_score,
    mean_absolute_error,
    mean_absolute_percentage_error,
    r2_score,
    root_mean_squared_error,
    silhouette_score,
)
from sklearn.model_selection import KFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, acorr_ljungbox, het_breuschpagan, het_white
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson
from statsmodels.tsa.holtwinters import Holt, SimpleExpSmoothing
from statsmodels.tsa.stattools import acf, adfuller, pacf

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
DATA_CSV = BASE_DIR / "minsk_flats_realt.csv"
METRO_JSON = BASE_DIR / "minsk_metro_coords.json"
PLOTS_DIR = BASE_DIR / "plots"
RESULTS_JSON = BASE_DIR / "results_summary.json"
CLEAN_CSV = BASE_DIR / "minsk_flats_cleaned.csv"

PLOTS_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 300
sns.set_style("whitegrid")

MINSK_CENTER_LON, MINSK_CENTER_LAT = 27.5615, 53.9023  # Октябрьская площадь

MINSK_WORLD_STREETS = {
    "Игоря Лученка ул.",
    "Старый Аэропорт пл.",
    "Брилевская ул.",
    "Савицкого ул.",
    "Братская ул.",
    "Николы Теслы ул.",
    "Левина ул.",
    "Леонида Щемелёва ул.",
    "Белградская ул.",
    "Мира просп.",
    "Жореса Алфёрова ул.",
}


def haversine_m(lon1, lat1, lon2, lat2):
    r = 6371000.0
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlambda = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0) ** 2
    return 2.0 * r * np.arcsin(np.sqrt(a))


def bootstrap_ci(arr, stat_fn, n_boot=3000, alpha=0.05, seed=42):
    arr = np.asarray(arr, dtype=float)
    arr = arr[~np.isnan(arr)]
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    boots = stat_fn(arr[idx], axis=1)
    lo, hi = np.percentile(boots, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def t_ci_mean(arr, alpha=0.05):
    arr = np.asarray(arr, dtype=float)
    arr = arr[~np.isnan(arr)]
    n = len(arr)
    m = float(np.mean(arr))
    se = float(np.std(arr, ddof=1) / np.sqrt(n))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df=n - 1))
    return m - t_crit * se, m + t_crit * se


def desc_stats_dict(s: pd.Series) -> dict:
    arr = s.dropna().to_numpy(dtype=float)
    n = len(arr)
    mean_v = float(np.mean(arr))
    trim5 = float(stats.trim_mean(arr, 0.05))
    med_v = float(np.median(arr))
    q1, q3 = float(np.percentile(arr, 25)), float(np.percentile(arr, 75))
    iqr = q3 - q1
    mad = float(np.median(np.abs(arr - med_v)))
    std_v = float(np.std(arr, ddof=1))
    var_v = float(np.var(arr, ddof=1))
    cv = (std_v / mean_v * 100.0) if mean_v != 0 else np.nan
    skew = float(stats.skew(arr, bias=False))
    kurt = float(stats.kurtosis(arr, bias=False))
    t_lo, t_hi = t_ci_mean(arr)
    bm_lo, bm_hi = bootstrap_ci(arr, np.mean)
    bmed_lo, bmed_hi = bootstrap_ci(arr, np.median)
    # Histogram modal interval using Sturges rule
    k_bins = 1 + int(math.floor(math.log2(n)))
    counts, edges = np.histogram(arr, bins=k_bins)
    max_i = int(np.argmax(counts))
    return {
        "n": n,
        "mean": round(mean_v, 3),
        "trimmed_mean_5pct": round(trim5, 3),
        "median": round(med_v, 3),
        "modal_interval": [round(float(edges[max_i]), 2), round(float(edges[max_i + 1]), 2)],
        "variance": round(var_v, 3),
        "std": round(std_v, 3),
        "cv_pct": round(cv, 2),
        "min": round(float(np.min(arr)), 3),
        "q25": round(q1, 3),
        "q75": round(q3, 3),
        "max": round(float(np.max(arr)), 3),
        "iqr": round(iqr, 3),
        "mad": round(mad, 3),
        "skewness": round(skew, 3),
        "kurtosis_excess": round(kurt, 3),
        "ci95_t_mean": [round(t_lo, 3), round(t_hi, 3)],
        "ci95_boot_mean": [round(bm_lo, 3), round(bm_hi, 3)],
        "ci95_boot_median": [round(bmed_lo, 3), round(bmed_hi, 3)],
    }


def kmo_and_bartlett(X_std: np.ndarray) -> dict:
    n, p = X_std.shape
    R = np.corrcoef(X_std, rowvar=False)
    det_R = max(float(np.linalg.det(R)), 1e-15)
    chi2_b = -(n - 1 - (2 * p + 5) / 6.0) * math.log(det_R)
    df_b = p * (p - 1) // 2
    p_b = float(stats.chi2.sf(chi2_b, df=df_b))

    R_inv = np.linalg.pinv(R)
    d = np.sqrt(np.diag(R_inv))
    partial = -R_inv / np.outer(d, d)
    np.fill_diagonal(partial, 0.0)
    R_off = R.copy()
    np.fill_diagonal(R_off, 0.0)
    r2_sum = float(np.sum(R_off ** 2))
    p2_sum = float(np.sum(partial ** 2))
    kmo = r2_sum / (r2_sum + p2_sum)
    return {
        "kmo": round(kmo, 4),
        "bartlett_chi2": round(chi2_b, 2),
        "bartlett_df": df_b,
        "bartlett_p": p_b,
    }


def rank_biserial_from_u(u_stat: float, n1: int, n2: int) -> float:
    return float(1.0 - (2.0 * u_stat) / (n1 * n2))


def kw_epsilon_sq(h_stat: float, n: int, k: int) -> float:
    return float((h_stat - k + 1) / (n - k))


def main():
    results = {}

    # =========================================================================
    # 1. LOAD RAW DATA & EDA / CLEANING (Task 2)
    # =========================================================================
    df_raw = pd.read_csv(DATA_CSV)
    with open(METRO_JSON, encoding="utf-8") as f:
        metro_coords = json.load(f)
    metro_names = list(metro_coords.keys())
    metro_lons = np.array([metro_coords[m][0] for m in metro_names])
    metro_lats = np.array([metro_coords[m][1] for m in metro_names])

    # Missingness report on raw
    miss_tbl = []
    for col in df_raw.columns:
        na_cnt = int(df_raw[col].isna().sum())
        miss_tbl.append({
            "column": col,
            "dtype": str(df_raw[col].dtype),
            "missing_count": na_cnt,
            "missing_pct": round(na_cnt / len(df_raw) * 100.0, 2),
            "nunique": int(df_raw[col].nunique(dropna=True)),
        })

    # Duplicates check
    dup_exact = int(df_raw.duplicated().sum())
    dup_uuid = int(df_raw["uuid"].duplicated().sum())
    dup_flat_key = int(df_raw.duplicated(subset=["address", "rooms", "area_total", "storey"], keep="first").sum())
    dup_flat_exact_price = int(df_raw.duplicated(subset=["address", "rooms", "area_total", "storey", "price_usd"], keep="first").sum())

    # Anomaly check on raw
    anom_storey_gt = int((df_raw["storey"] > df_raw["storeys"]).sum())
    anom_living_gt = int((df_raw["area_living"] > df_raw["area_total"]).sum())
    anom_kitchen_gt = int((df_raw["area_kitchen"] > df_raw["area_total"]).sum())
    n_future_build = int((df_raw["building_year"] > 2026).sum())

    # Clean dataframe (keep first listing per physical flat unit, fix storey > storeys)
    df = df_raw.drop_duplicates(subset=["address", "rooms", "area_total", "storey"], keep="first").copy()
    df.loc[df["storey"] > df["storeys"], "storeys"] = np.nan

    # Feature Engineering (used across EDA spatial, hypotheses, regressions, ML)
    df["created_dt"] = pd.to_datetime(df["created_at"]).dt.tz_localize(None)
    df["updated_dt"] = pd.to_datetime(df["updated_at"]).dt.tz_localize(None)
    df["house_age"] = 2026 - df["building_year"]
    df["is_under_construction"] = (df["building_year"] > 2026).astype(int)
    df["is_new_build"] = (df["building_year"] >= 2020).astype(int)
    df["dist_center_km"] = haversine_m(
        df["lon"].to_numpy(), df["lat"].to_numpy(), MINSK_CENTER_LON, MINSK_CENTER_LAT
    ) / 1000.0

    # Nearest metro station distance using exact 36 station coords
    d_mat = haversine_m(
        df["lon"].to_numpy()[:, None],
        df["lat"].to_numpy()[:, None],
        metro_lons[None, :],
        metro_lats[None, :],
    )
    nearest_idx = np.argmin(d_mat, axis=1)
    df["dist_metro_m"] = d_mat[np.arange(len(df)), nearest_idx]
    df["nearest_metro"] = [metro_names[i] for i in nearest_idx]
    df["near_metro_1km"] = (df["dist_metro_m"] <= 1000.0).astype(int)

    df["floor_ratio"] = df["storey"] / df["storeys"]
    df["is_first_floor"] = (df["storey"] == 1).astype(int)
    df["is_last_floor"] = ((df["storeys"].notna()) & (df["storey"] == df["storeys"])).astype(int)
    df["area_per_room"] = df["area_total"] / df["rooms"]
    df["living_share"] = df["area_living"] / df["area_total"]
    df["is_agency"] = df["agency_name"].notna().astype(int)
    df["is_minsk_world"] = (
        (df["district"] == "Октябрьский")
        & (df["street_name"].isin(MINSK_WORLD_STREETS))
        & (df["building_year"] >= 2018)
    ).astype(int)
    df["log_price_usd"] = np.log(df["price_usd"])
    df["log_price_m2"] = np.log(df["price_per_m2_usd"])
    df["log_area"] = np.log(df["area_total"])

    df.to_csv(CLEAN_CSV, index=False, encoding="utf-8-sig")

    # Outliers diagnostics (Tukey IQR & Z-score & 3x Median rule like Lab 1)
    outlier_summary = {}
    for col in ["price_usd", "price_per_m2_usd", "area_total"]:
        arr = df[col].dropna().to_numpy(dtype=float)
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = q3 - q1
        med = np.median(arr)
        z = np.abs(stats.zscore(arr))
        outlier_summary[col] = {
            "iqr_lower_1_5": round(float(q1 - 1.5 * iqr), 2),
            "iqr_upper_1_5": round(float(q3 + 1.5 * iqr), 2),
            "n_iqr_1_5": int(((arr < q1 - 1.5 * iqr) | (arr > q3 + 1.5 * iqr)).sum()),
            "iqr_upper_3_0": round(float(q3 + 3.0 * iqr), 2),
            "n_extreme_iqr_3_0": int((arr > q3 + 3.0 * iqr).sum()),
            "n_z_gt_3": int((z > 3.0).sum()),
            "n_gt_3x_median": int((arr > 3.0 * med).sum()),
        }

    # Sensitivity raw N=700 vs clean N=658
    results["eda"] = {
        "n_raw": int(len(df_raw)),
        "n_cols_raw": int(df_raw.shape[1]),
        "n_clean": int(len(df)),
        "sensitivity_raw_vs_clean": {
            "raw_price_usd_median": round(float(df_raw["price_usd"].median()), 1),
            "raw_price_usd_mean": round(float(df_raw["price_usd"].mean()), 1),
            "clean_price_usd_median": round(float(df["price_usd"].median()), 1),
            "clean_price_usd_mean": round(float(df["price_usd"].mean()), 1),
            "raw_price_m2_median": round(float(df_raw["price_per_m2_usd"].median()), 1),
            "raw_price_m2_mean": round(float(df_raw["price_per_m2_usd"].mean()), 1),
            "clean_price_m2_median": round(float(df["price_per_m2_usd"].median()), 1),
            "clean_price_m2_mean": round(float(df["price_per_m2_usd"].mean()), 1),
        },
        "duplicates": {
            "exact_row": dup_exact,
            "uuid": dup_uuid,
            "flat_key_address_rooms_area_storey": dup_flat_key,
            "flat_key_with_exact_price": dup_flat_exact_price,
        },
        "anomalies": {
            "storey_gt_storeys": anom_storey_gt,
            "area_living_gt_total": anom_living_gt,
            "area_kitchen_gt_total": anom_kitchen_gt,
            "building_year_gt_2026_under_construction": n_future_build,
            "is_minsk_world_count": int(df["is_minsk_world"].sum()),
        },
        "missingness": miss_tbl,
        "outliers": outlier_summary,
    }

    # =========================================================================
    # 2. DESCRIPTIVE STATISTICS & CONFIDENCE INTERVALS (Task 4)
    # =========================================================================
    desc_cols = [
        "price_usd",
        "price_per_m2_usd",
        "area_total",
        "area_living",
        "building_year",
        "dist_center_km",
        "dist_metro_m",
        "log_price_usd",
        "log_price_m2",
    ]
    desc_overall = {c: desc_stats_dict(df[c]) for c in desc_cols}
    # Geometric mean back-transformed CI from log_price_m2 and log_price_usd
    for lcol, orig_name in [("log_price_usd", "price_usd_geom"), ("log_price_m2", "price_per_m2_geom")]:
        lo, hi = t_ci_mean(df[lcol])
        desc_overall[orig_name] = {
            "geom_mean": round(float(np.exp(df[lcol].mean())), 2),
            "ci95_geom_mean": [round(float(np.exp(lo)), 2), round(float(np.exp(hi)), 2)],
        }

    desc_by_district = {}
    for dname, grp in df.groupby("district"):
        st = desc_stats_dict(grp["price_per_m2_usd"])
        st["mean_price_usd"] = round(float(grp["price_usd"].mean()), 1)
        st["median_price_usd"] = round(float(grp["price_usd"].median()), 1)
        st["median_area"] = round(float(grp["area_total"].median()), 1)
        st["share_new_build_pct"] = round(float(grp["is_new_build"].mean() * 100), 1)
        desc_by_district[dname] = st

    desc_by_rooms = {}
    for rnum, grp in df.groupby("rooms"):
        st = desc_stats_dict(grp["price_per_m2_usd"])
        st["mean_price_usd"] = round(float(grp["price_usd"].mean()), 1)
        st["median_price_usd"] = round(float(grp["price_usd"].median()), 1)
        st["median_area"] = round(float(grp["area_total"].median()), 1)
        desc_by_rooms[int(rnum)] = st

    results["descriptive"] = {
        "overall": desc_overall,
        "by_district_price_m2": desc_by_district,
        "by_rooms_price_m2": desc_by_rooms,
    }

    # --- Plot 01: EDA Distributions & Outliers ---
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    sns.histplot(df["price_usd"] / 1000.0, bins=32, kde=True, color="#2563eb", ax=axes[0, 0])
    axes[0, 0].axvline(df["price_usd"].median() / 1000.0, color="#dc2626", ls="--", lw=1.8, label=f"Медиана: ${df['price_usd'].median():,.0f}")
    axes[0, 0].axvline(df["price_usd"].mean() / 1000.0, color="#059669", ls=":", lw=1.8, label=f"Среднее: ${df['price_usd'].mean():,.0f}")
    axes[0, 0].set_title("Распределение общей цены квартир (тыс. USD)")
    axes[0, 0].set_xlabel("Цена, тыс. USD")
    axes[0, 0].set_ylabel("Число объявлений")
    axes[0, 0].legend(fontsize=9)

    lp = df["log_price_usd"].to_numpy()
    sns.histplot(lp, bins=28, stat="density", color="#7c3aed", alpha=0.55, ax=axes[0, 1], label="Эмпирическое")
    xs = np.linspace(lp.min(), lp.max(), 200)
    axes[0, 1].plot(xs, stats.norm.pdf(xs, lp.mean(), lp.std(ddof=1)), "r-", lw=2, label="Нормальная кривая")
    sw_lp = stats.shapiro(lp)
    axes[0, 1].set_title(f"Логарифм цены ln(Price USD) (Shapiro p={sw_lp.pvalue:.4f})")
    axes[0, 1].set_xlabel("ln(Цена, USD)")
    axes[0, 1].set_ylabel("Плотность")
    axes[0, 1].legend(fontsize=9)

    df["Сегмент_ММ"] = np.where(df["is_minsk_world"] == 1, "ЖК «Минск-Мир»", "Остальной Минск")
    sns.histplot(
        data=df, x="price_per_m2_usd", hue="Сегмент_ММ",
        bins=30, kde=True, palette={"Остальной Минск": "#0284c7", "ЖК «Минск-Мир»": "#f59e0b"}, ax=axes[1, 0]
    )
    axes[1, 0].set_title("Цена за 1 м²: ЖК «Минск-Мир» vs остальной Минск")
    axes[1, 0].set_xlabel("Цена за м², USD")
    axes[1, 0].set_ylabel("Число объявлений")
    df.drop(columns=["Сегмент_ММ"], inplace=True)

    sns.boxplot(data=df, x="rooms", y="price_per_m2_usd", hue="rooms", palette="Blues", legend=False, ax=axes[1, 1])
    axes[1, 1].set_title("Цена за 1 м² по числу комнат (выбросы и медианы)")
    axes[1, 1].set_xlabel("Число комнат")
    axes[1, 1].set_ylabel("Цена за м², USD")
    fig.suptitle(f"EDA: распределения цен и структурные особенности выборки (N={len(df)})", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "01_eda_distributions_outliers.png")
    plt.close(fig)

    # --- Plot 02: Spatial Map & District Boxplot ---
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), gridspec_kw={"width_ratios": [1.1, 1.0]})
    sc = axes[0].scatter(
        df["lon"], df["lat"], c=df["price_per_m2_usd"],
        cmap="Spectral_r", vmin=1100, vmax=3800, s=26, alpha=0.82, edgecolors="k", linewidths=0.25
    )
    axes[0].scatter(metro_lons, metro_lats, marker="^", s=38, color="#111827", alpha=0.75, label="Станции метро (36)")
    axes[0].scatter([MINSK_CENTER_LON], [MINSK_CENTER_LAT], marker="*", s=190, color="#dc2626", edgecolors="white", zorder=5, label="Центр (Октябрьская пл.)")
    cbar = fig.colorbar(sc, ax=axes[0], shrink=0.85)
    cbar.set_label("Цена за 1 м², USD")
    axes[0].set_title("Пространственное распределение цен за 1 м² в г. Минске")
    axes[0].set_xlabel("Долгота (lon)")
    axes[0].set_ylabel("Широта (lat)")
    axes[0].legend(loc="lower right", fontsize=8.5)

    order_d = df.groupby("district")["price_per_m2_usd"].median().sort_values(ascending=False).index.tolist()
    sns.boxplot(data=df, y="district", x="price_per_m2_usd", order=order_d, hue="district", palette="coolwarm_r", legend=False, ax=axes[1])
    axes[1].axvline(df["price_per_m2_usd"].median(), color="#111827", ls="--", lw=1.4, label=f"Медиана г. Минск: ${df['price_per_m2_usd'].median():,.0f}/м²")
    axes[1].set_title("Цена за 1 м² по 9 административным районам г. Минска")
    axes[1].set_xlabel("Цена за м², USD")
    axes[1].set_ylabel("")
    axes[1].legend(loc="lower right", fontsize=8.5)
    fig.suptitle("Территориальная структура рынка недвижимости г. Минска (Realt.by, 2026)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "02_eda_spatial_and_districts.png")
    plt.close(fig)

    # =========================================================================
    # 3. STATISTICAL HYPOTHESES TESTING & ASSUMPTIONS (Task 5)
    # =========================================================================
    assumptions = {}
    for col in ["price_usd", "price_per_m2_usd", "log_price_usd", "log_price_m2", "area_total"]:
        arr = df[col].dropna().to_numpy(dtype=float)
        sw = stats.shapiro(arr)
        da = stats.normaltest(arr)
        assumptions[col] = {
            "shapiro_W": round(float(sw.statistic), 4),
            "shapiro_p": float(sw.pvalue),
            "dagostino_K2": round(float(da.statistic), 2),
            "dagostino_p": float(da.pvalue),
        }

    # Levene tests on price_per_m2_usd and log_price_m2
    levene_tests = {}
    for grp_col in ["district", "house_type", "repair_state", "rooms"]:
        sub = df.dropna(subset=[grp_col])
        groups_raw = [g["price_per_m2_usd"].to_numpy(dtype=float) for _, g in sub.groupby(grp_col) if len(g) >= 5]
        groups_log = [g["log_price_m2"].to_numpy(dtype=float) for _, g in sub.groupby(grp_col) if len(g) >= 5]
        lv_raw = stats.levene(*groups_raw, center="median")
        lv_log = stats.levene(*groups_log, center="median")
        levene_tests[grp_col] = {
            "raw_F": round(float(lv_raw.statistic), 3),
            "raw_p": float(lv_raw.pvalue),
            "log_F": round(float(lv_log.statistic), 3),
            "log_p": float(lv_log.pvalue),
        }

    hypotheses = {}

    # H1: District differences in price_per_m2_usd
    d_groups = {k: g["price_per_m2_usd"].to_numpy(dtype=float) for k, g in df.groupby("district")}
    kw_h1 = stats.kruskal(*d_groups.values())
    eps_h1 = kw_epsilon_sq(kw_h1.statistic, len(df), len(d_groups))
    # Parametric Welch/standard check on log scale
    d_groups_log = [g["log_price_m2"].to_numpy(dtype=float) for _, g in df.groupby("district")]
    anova_h1_log = stats.f_oneway(*d_groups_log)
    # Post-hoc pairwise Mann-Whitney with Holm correction (top notable pairs)
    pairs_h1 = []
    d_names = sorted(d_groups.keys())
    for a, b in combinations(d_names, 2):
        u, p = stats.mannwhitneyu(d_groups[a], d_groups[b], alternative="two-sided")
        pairs_h1.append({"pair": f"{a} vs {b}", "u": float(u), "p_raw": float(p), "diff_med": float(np.median(d_groups[a]) - np.median(d_groups[b]))})
    _, p_adj_h1, _, _ = multipletests([x["p_raw"] for x in pairs_h1], method="holm")
    for x, pa in zip(pairs_h1, p_adj_h1):
        x["p_holm"] = float(pa)
    sig_pairs_h1 = [x for x in sorted(pairs_h1, key=lambda z: z["p_holm"]) if x["p_holm"] < 0.05]
    hypotheses["H1_districts"] = {
        "kruskal_H": round(float(kw_h1.statistic), 3),
        "kruskal_p": float(kw_h1.pvalue),
        "epsilon_sq": round(eps_h1, 4),
        "anova_log_F": round(float(anova_h1_log.statistic), 3),
        "anova_log_p": float(anova_h1_log.pvalue),
        "n_sig_pairs_holm": len(sig_pairs_h1),
        "total_pairs": len(pairs_h1),
        "top_sig_pairs": sig_pairs_h1[:10],
    }

    # H2: House type / wall material differences (groups with n >= 10)
    sub_ht = df.dropna(subset=["house_type"]).copy()
    ht_counts = sub_ht["house_type"].value_counts()
    ht_valid = ht_counts[ht_counts >= 10].index.tolist()
    sub_ht = sub_ht[sub_ht["house_type"].isin(ht_valid)]
    ht_groups = {k: g["price_per_m2_usd"].to_numpy(dtype=float) for k, g in sub_ht.groupby("house_type")}
    kw_h2 = stats.kruskal(*ht_groups.values())
    eps_h2 = kw_epsilon_sq(kw_h2.statistic, len(sub_ht), len(ht_groups))
    pairs_h2 = []
    for a, b in combinations(sorted(ht_groups.keys()), 2):
        u, p = stats.mannwhitneyu(ht_groups[a], ht_groups[b], alternative="two-sided")
        pairs_h2.append({"pair": f"{a} vs {b}", "med_a": round(float(np.median(ht_groups[a])), 1), "med_b": round(float(np.median(ht_groups[b])), 1), "p_raw": float(p)})
    _, p_adj_h2, _, _ = multipletests([x["p_raw"] for x in pairs_h2], method="holm")
    for x, pa in zip(pairs_h2, p_adj_h2):
        x["p_holm"] = float(pa)
    hypotheses["H2_house_type"] = {
        "n": int(len(sub_ht)),
        "medians": {k: round(float(np.median(v)), 1) for k, v in ht_groups.items()},
        "counts": {k: int(len(v)) for k, v in ht_groups.items()},
        "kruskal_H": round(float(kw_h2.statistic), 3),
        "kruskal_p": float(kw_h2.pvalue),
        "epsilon_sq": round(eps_h2, 4),
        "pairwise_holm": sorted(pairs_h2, key=lambda z: z["p_holm"]),
    }

    # H3: Repair state & New vs Secondary build
    sub_rp = df.dropna(subset=["repair_state"]).copy()
    rp_valid = sub_rp["repair_state"].value_counts()
    rp_valid = rp_valid[rp_valid >= 10].index.tolist()
    sub_rp = sub_rp[sub_rp["repair_state"].isin(rp_valid)]
    rp_groups = {k: g["price_per_m2_usd"].to_numpy(dtype=float) for k, g in sub_rp.groupby("repair_state")}
    kw_h3_rp = stats.kruskal(*rp_groups.values())
    eps_h3_rp = kw_epsilon_sq(kw_h3_rp.statistic, len(sub_rp), len(rp_groups))
    pairs_h3_rp = []
    for a, b in combinations(sorted(rp_groups.keys()), 2):
        u, p = stats.mannwhitneyu(rp_groups[a], rp_groups[b], alternative="two-sided")
        pairs_h3_rp.append({"pair": f"{a} vs {b}", "med_a": round(float(np.median(rp_groups[a])), 1), "med_b": round(float(np.median(rp_groups[b])), 1), "p_raw": float(p)})
    _, p_adj_h3, _, _ = multipletests([x["p_raw"] for x in pairs_h3_rp], method="holm")
    for x, pa in zip(pairs_h3_rp, p_adj_h3):
        x["p_holm"] = float(pa)

    # New (>=2020) vs Old (<2020)
    new_m2 = df.loc[df["is_new_build"] == 1, "price_per_m2_usd"].to_numpy(dtype=float)
    old_m2 = df.loc[df["is_new_build"] == 0, "price_per_m2_usd"].to_numpy(dtype=float)
    mw_new_old = stats.mannwhitneyu(new_m2, old_m2, alternative="two-sided")
    wt_new_old = stats.ttest_ind(np.log(new_m2), np.log(old_m2), equal_var=False)
    # Also exclude Minsk World to check non-Minsk-World new vs old!
    df_nomw = df[df["is_minsk_world"] == 0]
    new_nomw = df_nomw.loc[df_nomw["is_new_build"] == 1, "price_per_m2_usd"].to_numpy(dtype=float)
    old_nomw = df_nomw.loc[df_nomw["is_new_build"] == 0, "price_per_m2_usd"].to_numpy(dtype=float)
    mw_nomw = stats.mannwhitneyu(new_nomw, old_nomw, alternative="two-sided")

    hypotheses["H3_repair_and_era"] = {
        "repair_n": int(len(sub_rp)),
        "repair_medians": {k: round(float(np.median(v)), 1) for k, v in rp_groups.items()},
        "repair_counts": {k: int(len(v)) for k, v in rp_groups.items()},
        "repair_kruskal_H": round(float(kw_h3_rp.statistic), 3),
        "repair_kruskal_p": float(kw_h3_rp.pvalue),
        "repair_epsilon_sq": round(eps_h3_rp, 4),
        "repair_pairwise_holm": sorted(pairs_h3_rp, key=lambda z: z["p_holm"]),
        "new_vs_old_all": {
            "n_new": int(len(new_m2)), "med_new": round(float(np.median(new_m2)), 1),
            "n_old": int(len(old_m2)), "med_old": round(float(np.median(old_m2)), 1),
            "mw_U": float(mw_new_old.statistic), "mw_p": float(mw_new_old.pvalue),
            "rank_biserial_r": round(rank_biserial_from_u(mw_new_old.statistic, len(new_m2), len(old_m2)), 4),
            "welch_log_t": round(float(wt_new_old.statistic), 3), "welch_log_p": float(wt_new_old.pvalue),
        },
        "new_vs_old_excl_minsk_world": {
            "n_new": int(len(new_nomw)), "med_new": round(float(np.median(new_nomw)), 1),
            "n_old": int(len(old_nomw)), "med_old": round(float(np.median(old_nomw)), 1),
            "mw_U": float(mw_nomw.statistic), "mw_p": float(mw_nomw.pvalue),
            "rank_biserial_r": round(rank_biserial_from_u(mw_nomw.statistic, len(new_nomw), len(old_nomw)), 4),
        },
    }

    # H4: Rooms vs price_per_m2_usd & area_total vs price_usd / price_per_m2_usd
    r_groups = {int(k): g["price_per_m2_usd"].to_numpy(dtype=float) for k, g in df.groupby("rooms")}
    kw_h4 = stats.kruskal(*r_groups.values())
    eps_h4 = kw_epsilon_sq(kw_h4.statistic, len(df), len(r_groups))
    sp_rooms_m2 = stats.spearmanr(df["rooms"], df["price_per_m2_usd"])
    sp_area_m2 = stats.spearmanr(df["area_total"], df["price_per_m2_usd"])
    sp_area_total = stats.spearmanr(df["area_total"], df["price_usd"])
    kd_area_m2 = stats.kendalltau(df["area_total"], df["price_per_m2_usd"])
    hypotheses["H4_rooms_and_area"] = {
        "rooms_kruskal_H": round(float(kw_h4.statistic), 3),
        "rooms_kruskal_p": float(kw_h4.pvalue),
        "rooms_epsilon_sq": round(eps_h4, 4),
        "spearman_rooms_vs_price_m2": {"rho": round(float(sp_rooms_m2.statistic), 4), "p": float(sp_rooms_m2.pvalue)},
        "spearman_area_vs_price_m2": {"rho": round(float(sp_area_m2.statistic), 4), "p": float(sp_area_m2.pvalue)},
        "kendall_area_vs_price_m2": {"tau": round(float(kd_area_m2.statistic), 4), "p": float(kd_area_m2.pvalue)},
        "spearman_area_vs_price_usd": {"rho": round(float(sp_area_total.statistic), 4), "p": float(sp_area_total.pvalue)},
    }

    # H5: Location gradients (dist_center_km, dist_metro_m, near_metro_1km) + Chi-square district x house_type
    sp_ctr = stats.spearmanr(df["dist_center_km"], df["price_per_m2_usd"])
    sp_met = stats.spearmanr(df["dist_metro_m"], df["price_per_m2_usd"])
    near_m = df.loc[df["near_metro_1km"] == 1, "price_per_m2_usd"].to_numpy(dtype=float)
    far_m = df.loc[df["near_metro_1km"] == 0, "price_per_m2_usd"].to_numpy(dtype=float)
    mw_met = stats.mannwhitneyu(near_m, far_m, alternative="two-sided")
    wt_met = stats.ttest_ind(np.log(near_m), np.log(far_m), equal_var=False)

    # Chi-square: district vs repair_state (non-null)
    ct = pd.crosstab(df["district"], df["repair_state"])
    chi2_res = stats.chi2_contingency(ct)
    n_ct = ct.to_numpy().sum()
    min_dim = min(ct.shape) - 1
    cramers_v = math.sqrt(chi2_res.statistic / (n_ct * min_dim))

    # Furniture & Agency checks
    furn_y = df.loc[df["furniture"] == "есть", "price_per_m2_usd"].to_numpy(dtype=float)
    furn_n = df.loc[df["furniture"] == "нет", "price_per_m2_usd"].to_numpy(dtype=float)
    mw_furn = stats.mannwhitneyu(furn_y, furn_n, alternative="two-sided")

    hypotheses["H5_location_and_categoricals"] = {
        "spearman_dist_center_vs_price_m2": {"rho": round(float(sp_ctr.statistic), 4), "p": float(sp_ctr.pvalue)},
        "spearman_dist_metro_vs_price_m2": {"rho": round(float(sp_met.statistic), 4), "p": float(sp_met.pvalue)},
        "metro_1km": {
            "n_near": int(len(near_m)), "med_near": round(float(np.median(near_m)), 1),
            "n_far": int(len(far_m)), "med_far": round(float(np.median(far_m)), 1),
            "mw_U": float(mw_met.statistic), "mw_p": float(mw_met.pvalue),
            "rank_biserial_r": round(rank_biserial_from_u(mw_met.statistic, len(near_m), len(far_m)), 4),
            "welch_log_t": round(float(wt_met.statistic), 3), "welch_log_p": float(wt_met.pvalue),
        },
        "furniture": {
            "n_yes": int(len(furn_y)), "med_yes": round(float(np.median(furn_y)), 1),
            "n_no": int(len(furn_n)), "med_no": round(float(np.median(furn_n)), 1),
            "mw_p": float(mw_furn.pvalue),
            "rank_biserial_r": round(rank_biserial_from_u(mw_furn.statistic, len(furn_y), len(furn_n)), 4),
        },
        "chi2_district_x_repair": {
            "chi2": round(float(chi2_res.statistic), 2),
            "dof": int(chi2_res.dof),
            "p": float(chi2_res.pvalue),
            "cramers_v": round(cramers_v, 4),
        },
    }

    # Stratified Simpson's Paradox check (non-Minsk-World segment, n=382)
    nomw = df[df["is_minsk_world"] == 0]
    nomw_strat = {}
    for xcol in ["dist_center_km", "dist_metro_m", "rooms", "area_total", "house_age"]:
        sp = stats.spearmanr(nomw[xcol], nomw["price_per_m2_usd"])
        nomw_strat[xcol] = {"rho": round(float(sp.statistic), 4), "p": float(sp.pvalue)}
    near_nomw = nomw.loc[nomw["near_metro_1km"] == 1, "price_per_m2_usd"].to_numpy(dtype=float)
    far_nomw = nomw.loc[nomw["near_metro_1km"] == 0, "price_per_m2_usd"].to_numpy(dtype=float)
    mw_met_nomw = stats.mannwhitneyu(near_nomw, far_nomw, alternative="two-sided")

    results["hypotheses"] = {
        "assumptions_normality": assumptions,
        "assumptions_levene": levene_tests,
        "tests": hypotheses,
        "simpsons_paradox_non_minsk_world": {
            "n": int(len(nomw)),
            "spearman_with_price_m2": nomw_strat,
            "metro_1km": {
                "n_near": int(len(near_nomw)), "med_near": round(float(np.median(near_nomw)), 1),
                "n_far": int(len(far_nomw)), "med_far": round(float(np.median(far_nomw)), 1),
                "mw_p": float(mw_met_nomw.pvalue),
                "rank_biserial_r": round(rank_biserial_from_u(mw_met_nomw.statistic, len(near_nomw), len(far_nomw)), 4),
            },
        },
    }

    # --- Plot 03: Hypotheses Visual Summary ---
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    ht_order = sub_ht.groupby("house_type")["price_per_m2_usd"].median().sort_values(ascending=False).index
    sns.boxplot(data=sub_ht, y="house_type", x="price_per_m2_usd", order=ht_order, hue="house_type", palette="viridis", legend=False, ax=axes[0, 0])
    axes[0, 0].set_title(f"H2: Материал стен (Kruskal H={kw_h2.statistic:.1f}, p={kw_h2.pvalue:.2e}, ε²={eps_h2:.3f})")
    axes[0, 0].set_xlabel("Цена за м², USD")
    axes[0, 0].set_ylabel("")

    rp_order = sub_rp.groupby("repair_state")["price_per_m2_usd"].median().sort_values(ascending=False).index
    sns.boxplot(data=sub_rp, y="repair_state", x="price_per_m2_usd", order=rp_order, hue="repair_state", palette="magma", legend=False, ax=axes[0, 1])
    axes[0, 1].set_title(f"H3: Состояние ремонта (Kruskal H={kw_h3_rp.statistic:.1f}, p={kw_h3_rp.pvalue:.2e})")
    axes[0, 1].set_xlabel("Цена за м², USD")
    axes[0, 1].set_ylabel("")

    df_plot = df.copy()
    df_plot["Фонд"] = np.where(df_plot["is_minsk_world"] == 1, "Минск-Мир (≥2018)", np.where(df_plot["is_new_build"] == 1, "Прочие новостройки (≥2020)", "Вторичный фонд (<2020)"))
    sns.boxplot(data=df_plot, x="Фонд", y="price_per_m2_usd", hue="Фонд", palette="Set2", legend=False, ax=axes[1, 0])
    axes[1, 0].set_title("H3: Цена за м² по сегментам застройки (новостройки vs вторичка)")
    axes[1, 0].set_xlabel("")
    axes[1, 0].set_ylabel("Цена за м², USD")
    axes[1, 0].tick_params(axis="x", labelsize=8.5)

    sns.regplot(
        data=df, x="dist_center_km", y="price_per_m2_usd",
        scatter_kws={"alpha": 0.4, "s": 20, "color": "#2563eb"},
        line_kws={"color": "#dc2626", "lw": 2}, lowess=True, ax=axes[1, 1]
    )
    axes[1, 1].set_title(f"H5: Градиент цены от центра (Spearman ρ={sp_ctr.statistic:.3f}, p={sp_ctr.pvalue:.2e})")
    axes[1, 1].set_xlabel("Расстояние до центра (Октябрьская пл.), км")
    axes[1, 1].set_ylabel("Цена за м², USD")
    fig.suptitle("Проверка статистических гипотез (непараметрические сравнения и тренды)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "03_hypotheses_groups.png")
    plt.close(fig)

    # =========================================================================
    # 4. CORRELATION & REGRESSION / ECONOMETRIC DIAGNOSTICS (Task 6)
    # =========================================================================
    corr_cols = [
        "price_usd", "price_per_m2_usd", "area_total", "rooms", "storey",
        "house_age", "dist_center_km", "dist_metro_m", "is_new_build", "is_minsk_world"
    ]
    corr_pearson = df[corr_cols].corr(method="pearson")
    corr_spearman = df[corr_cols].corr(method="spearman")

    # Pairwise OLS: price_usd ~ area_total (bridge to Lab 4!)
    X_pair = sm.add_constant(df["area_total"].to_numpy(dtype=float))
    y_usd = df["price_usd"].to_numpy(dtype=float)
    y_log = df["log_price_usd"].to_numpy(dtype=float)
    ols_pair = sm.OLS(y_usd, X_pair).fit()

    # Multiple OLS on price_usd AND log-linear hedonic OLS on ln(price_usd)
    # Use clean regression frame with core predictors + categorical dummies (avoid dropping 60% rows on area_kitchen)
    reg_df = df.copy()
    reg_df["storeys_imp"] = reg_df["storeys"].fillna(reg_df["storeys"].median())
    reg_df["floor_ratio_imp"] = reg_df["storey"] / reg_df["storeys_imp"]
    reg_df["house_type_grp"] = reg_df["house_type"].fillna("Не указано")
    reg_df["repair_grp"] = reg_df["repair_state"].fillna("Не указано")
    reg_df["furn_yes"] = (reg_df["furniture"] == "есть").astype(float)
    reg_df["balcony_yes"] = (reg_df["balcony_type"].isin(["Лоджия", "Есть"])).astype(float)
    # Group rare districts? No, all 9 districts have n >= 23, reference = Заводской (lowest price)
    # Wait: Oktyabrsky contains Minsk World; include is_minsk_world separately so Oktyabrsky coeff doesn't confound Minsk World!
    reg_cols_num = ["log_area", "rooms", "house_age", "dist_center_km", "dist_metro_m", "floor_ratio_imp", "is_first_floor", "is_minsk_world", "furn_yes", "balcony_yes"]
    d_dist = pd.get_dummies(reg_df["district"], prefix="dist", dtype=float).drop(columns=["dist_Заводской"])
    # House type: ref = Панельный
    ht_keep = pd.get_dummies(reg_df["house_type_grp"], prefix="ht", dtype=float)
    ht_keep = ht_keep.drop(columns=["ht_Панельный"]) if "ht_Панельный" in ht_keep else ht_keep
    # Repair: ref = без отделки
    rp_keep = pd.get_dummies(reg_df["repair_grp"], prefix="rep", dtype=float)
    rp_keep = rp_keep.drop(columns=["rep_без отделки"]) if "rep_без отделки" in rp_keep else rp_keep

    X_hed = pd.concat([reg_df[reg_cols_num].astype(float), d_dist, ht_keep, rp_keep], axis=1)
    X_hed_const = sm.add_constant(X_hed)

    ols_lin = sm.OLS(y_usd, sm.add_constant(pd.concat([reg_df[["area_total", "rooms", "house_age", "dist_center_km", "dist_metro_m", "floor_ratio_imp", "is_first_floor", "is_minsk_world", "furn_yes", "balcony_yes"]].astype(float), d_dist, ht_keep, rp_keep], axis=1))).fit()
    ols_log = sm.OLS(y_log, X_hed_const).fit()
    ols_log_hc3 = ols_log.get_robustcov_results(cov_type="HC3")

    # Diagnostics on log-hedonic OLS (like Lab 7!)
    bp_test = het_breuschpagan(ols_log.resid, ols_log.model.exog)
    # White test can have many terms, use simpler exog or catch
    try:
        wh_test = het_white(ols_log.resid, ols_log.model.exog)
        wh_stat, wh_p = float(wh_test[0]), float(wh_test[1])
    except Exception:
        wh_stat, wh_p = np.nan, np.nan
    dw_stat = float(durbin_watson(ols_log.resid))
    # Sort by created_dt for temporal autocorrelation test BG(1)
    order_t = np.argsort(reg_df["created_dt"].to_numpy())
    ols_log_time = sm.OLS(y_log[order_t], X_hed_const.iloc[order_t]).fit()
    bg_test = acorr_breusch_godfrey(ols_log_time, nlags=1)
    sw_resid = stats.shapiro(ols_log.resid)
    infl = ols_log.get_influence()
    cooks_d = infl.cooks_distance[0]
    n_cooks_gt_4n = int((cooks_d > 4.0 / len(df)).sum())

    # VIF for all features in X_hed_const
    X_mat = X_hed_const.to_numpy(dtype=float)
    vif_list = []
    for i, cname in enumerate(X_hed_const.columns):
        if cname == "const":
            continue
        vif_val = float(variance_inflation_factor(X_mat, i))
        vif_list.append({"feature": cname, "vif": round(vif_val, 3)})
    vif_list_sorted = sorted(vif_list, key=lambda x: x["vif"], reverse=True)

    # Back-transformed predictions in USD (with Duan smearing factor exp(sigma^2/2) or empirical smearing)
    smear = float(np.mean(np.exp(ols_log.resid)))
    pred_usd_from_log = np.exp(ols_log.fittedvalues) * smear

    # Coefficients table (with HC3 robust p-values!)
    hc3_table = []
    for name, coef, se_ols, se_hc3, t_hc3, p_hc3 in zip(
        X_hed_const.columns,
        ols_log.params,
        ols_log.bse,
        ols_log_hc3.bse,
        ols_log_hc3.tvalues,
        ols_log_hc3.pvalues,
    ):
        pct_eff = (math.exp(float(coef)) - 1.0) * 100.0 if name != "const" else np.nan
        hc3_table.append({
            "feature": name,
            "coef": round(float(coef), 4),
            "se_ols": round(float(se_ols), 4),
            "se_hc3": round(float(se_hc3), 4),
            "t_hc3": round(float(t_hc3), 3),
            "p_hc3": float(p_hc3),
            "pct_effect": round(pct_eff, 2) if not np.isnan(pct_eff) else None,
        })

    results["regression"] = {
        "pearson_with_price_usd": {k: round(float(v), 4) for k, v in corr_pearson["price_usd"].items()},
        "spearman_with_price_m2": {k: round(float(v), 4) for k, v in corr_spearman["price_per_m2_usd"].items()},
        "pairwise_ols_price_area": {
            "intercept": round(float(ols_pair.params[0]), 2),
            "slope_area": round(float(ols_pair.params[1]), 2),
            "r2": round(float(ols_pair.rsquared), 4),
            "rmse_usd": round(float(root_mean_squared_error(y_usd, ols_pair.fittedvalues)), 1),
            "f_p": float(ols_pair.f_pvalue),
        },
        "multiple_ols_linear": {
            "r2": round(float(ols_lin.rsquared), 4),
            "r2_adj": round(float(ols_lin.rsquared_adj), 4),
            "f_stat": round(float(ols_lin.fvalue), 2),
            "f_p": float(ols_lin.f_pvalue),
            "rmse_usd": round(float(root_mean_squared_error(y_usd, ols_lin.fittedvalues)), 1),
            "mae_usd": round(float(mean_absolute_error(y_usd, ols_lin.fittedvalues)), 1),
            "mape_pct": round(float(mean_absolute_percentage_error(y_usd, ols_lin.fittedvalues) * 100), 2),
        },
        "hedonic_ols_log": {
            "r2": round(float(ols_log.rsquared), 4),
            "r2_adj": round(float(ols_log.rsquared_adj), 4),
            "f_stat": round(float(ols_log.fvalue), 2),
            "f_p": float(ols_log.f_pvalue),
            "aic": round(float(ols_log.aic), 2),
            "bic": round(float(ols_log.bic), 2),
            "smearing_factor": round(smear, 4),
            "usd_r2_backtrans": round(float(r2_score(y_usd, pred_usd_from_log)), 4),
            "usd_rmse_backtrans": round(float(root_mean_squared_error(y_usd, pred_usd_from_log)), 1),
            "usd_mae_backtrans": round(float(mean_absolute_error(y_usd, pred_usd_from_log)), 1),
            "usd_mape_backtrans_pct": round(float(mean_absolute_percentage_error(y_usd, pred_usd_from_log) * 100), 2),
            "diagnostics": {
                "breusch_pagan_LM": round(float(bp_test[0]), 3),
                "breusch_pagan_p": float(bp_test[1]),
                "white_LM": round(wh_stat, 3) if not np.isnan(wh_stat) else None,
                "white_p": wh_p if not np.isnan(wh_p) else None,
                "durbin_watson": round(dw_stat, 4),
                "breusch_godfrey_lag1_LM": round(float(bg_test[0]), 3),
                "breusch_godfrey_lag1_p": float(bg_test[1]),
                "shapiro_resid_W": round(float(sw_resid.statistic), 4),
                "shapiro_resid_p": float(sw_resid.pvalue),
                "max_vif": vif_list_sorted[0]["vif"],
                "max_vif_feature": vif_list_sorted[0]["feature"],
                "n_cooks_gt_4_over_n": n_cooks_gt_4n,
            },
            "vif_top10": vif_list_sorted[:10],
            "coefficients_hc3": hc3_table,
        },
    }

    # --- Plot 04: Correlation Heatmap & OLS Diagnostics ---
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    labels_ru = {
        "price_usd": "Цена USD",
        "price_per_m2_usd": "Цена/м²",
        "area_total": "Площадь",
        "rooms": "Комнат",
        "storey": "Этаж",
        "house_age": "Возраст дома",
        "dist_center_km": "До центра, км",
        "dist_metro_m": "До метро, м",
        "is_new_build": "Новострой ≥2020",
        "is_minsk_world": "Минск-Мир",
    }
    cm = corr_spearman.rename(index=labels_ru, columns=labels_ru)
    mask = np.triu(np.ones_like(cm, dtype=bool))
    sns.heatmap(cm, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1, ax=axes[0, 0], annot_kws={"size": 8})
    axes[0, 0].set_title("Матрица ранговых корреляций Спирмена")
    axes[0, 0].tick_params(axis="both", labelsize=8)

    axes[0, 1].scatter(y_usd / 1000.0, pred_usd_from_log / 1000.0, alpha=0.45, s=22, color="#2563eb")
    lim_max = max(y_usd.max(), pred_usd_from_log.max()) / 1000.0 * 1.03
    axes[0, 1].plot([0, lim_max], [0, lim_max], "r--", lw=1.8, label="Идеал y = ŷ")
    axes[0, 1].set_title(f"Гедонистическая лог-OLS: факт vs прогноз (R²={r2_score(y_usd, pred_usd_from_log):.3f}, MAPE={mean_absolute_percentage_error(y_usd, pred_usd_from_log)*100:.1f}%)")
    axes[0, 1].set_xlabel("Фактическая цена, тыс. USD")
    axes[0, 1].set_ylabel("Прогноз модели, тыс. USD")
    axes[0, 1].legend()

    axes[1, 0].scatter(ols_log.fittedvalues, ols_log.resid, alpha=0.45, s=22, color="#059669")
    axes[1, 0].axhline(0, color="#dc2626", ls="--", lw=1.5)
    axes[1, 0].set_title(f"Остатки лог-OLS vs прогноз (Breusch-Pagan p={bp_test[1]:.3f}, DW={dw_stat:.2f})")
    axes[1, 0].set_xlabel("Прогноз ln(Цена USD)")
    axes[1, 0].set_ylabel("Остатки e")

    sm.qqplot(ols_log.resid, line="45", fit=True, ax=axes[1, 1], marker="o", markersize=3.5, alpha=0.55)
    axes[1, 1].set_title(f"Q-Q график остатков лог-OLS (Shapiro p={sw_resid.pvalue:.2e})")
    fig.suptitle("Корреляционный анализ и эконометрическая диагностика гедонистической регрессии", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "04_correlation_and_ols_diagnostics.png")
    plt.close(fig)

    # =========================================================================
    # 5. MULTIVARIATE ANALYSIS: PCA & CLUSTERING (Task 7)
    # =========================================================================
    pca_features = ["area_total", "rooms", "storey", "storeys_imp", "house_age", "dist_center_km", "dist_metro_m"]
    X_pca_raw = reg_df[pca_features].to_numpy(dtype=float)
    X_pca_std = StandardScaler().fit_transform(X_pca_raw)

    kmo_bart = kmo_and_bartlett(X_pca_std)
    pca = PCA()
    pca_scores = pca.fit_transform(X_pca_std)
    eigvals = pca.explained_variance_
    exp_var_ratio = pca.explained_variance_ratio_
    cum_var = np.cumsum(exp_var_ratio)
    loadings = pca.components_.T * np.sqrt(eigvals)  # correlation loadings

    pca_loadings_tbl = []
    for i, fname in enumerate(pca_features):
        pca_loadings_tbl.append({
            "feature": fname,
            "PC1": round(float(loadings[i, 0]), 4),
            "PC2": round(float(loadings[i, 1]), 4),
            "PC3": round(float(loadings[i, 2]), 4),
        })

    # Cluster analysis on standardized structural + location + price_m2?
    # Better: cluster on structural + location features (without target price_usd), or with price_per_m2_usd for market segments!
    # Let's include price_per_m2_usd + structural/location (8 features) for true market price-tier + physical segmentation!
    clust_features = ["area_total", "rooms", "house_age", "dist_center_km", "dist_metro_m", "storeys_imp", "price_per_m2_usd"]
    X_clust_std = StandardScaler().fit_transform(reg_df[clust_features].to_numpy(dtype=float))

    k_evals = []
    for k in range(2, 8):
        km = KMeans(n_clusters=k, random_state=42, n_init=20).fit(X_clust_std)
        k_evals.append({
            "k": k,
            "inertia": round(float(km.inertia_), 1),
            "silhouette": round(float(silhouette_score(X_clust_std, km.labels_)), 4),
            "calinski_harabasz": round(float(calinski_harabasz_score(X_clust_std, km.labels_)), 2),
        })

    # Choose optimal k by silhouette / interpretability (let's check k=3 and k=4, pick best k in {3,4} or best overall)
    best_k = max([x for x in k_evals if x["k"] >= 3], key=lambda x: x["silhouette"])["k"]
    km_final = KMeans(n_clusters=best_k, random_state=42, n_init=30).fit(X_clust_std)
    reg_df["cluster"] = km_final.labels_

    # Ward hierarchical clustering check for agreement
    Z_ward = linkage(X_clust_std, method="ward")
    ward_labels = fcluster(Z_ward, t=best_k, criterion="maxclust") - 1
    from sklearn.metrics import adjusted_rand_score
    ari_km_ward = float(adjusted_rand_score(km_final.labels_, ward_labels))

    cluster_profiles = {}
    for cid, grp in reg_df.groupby("cluster"):
        cluster_profiles[int(cid)] = {
            "n": int(len(grp)),
            "share_pct": round(len(grp) / len(reg_df) * 100, 1),
            "median_price_usd": round(float(grp["price_usd"].median()), 0),
            "median_price_m2": round(float(grp["price_per_m2_usd"].median()), 0),
            "median_area": round(float(grp["area_total"].median()), 1),
            "median_rooms": round(float(grp["rooms"].median()), 1),
            "median_building_year": int(grp["building_year"].median()),
            "median_storeys": round(float(grp["storeys_imp"].median()), 1),
            "median_dist_center_km": round(float(grp["dist_center_km"].median()), 2),
            "median_dist_metro_m": round(float(grp["dist_metro_m"].median()), 0),
            "share_minsk_world_pct": round(float(grp["is_minsk_world"].mean() * 100), 1),
            "top_district": str(grp["district"].mode().iloc[0]),
        }

    # Kruskal-Wallis of price_usd across clusters
    kw_cl = stats.kruskal(*[g["price_usd"].to_numpy() for _, g in reg_df.groupby("cluster")])

    results["multivariate"] = {
        "pca": {
            "features": pca_features,
            **kmo_bart,
            "eigenvalues": [round(float(x), 4) for x in eigvals],
            "explained_variance_pct": [round(float(x * 100), 2) for x in exp_var_ratio],
            "cumulative_variance_pct": [round(float(x * 100), 2) for x in cum_var],
            "n_kaiser_gt_1": int((eigvals > 1.0).sum()),
            "loadings_pc1_pc3": pca_loadings_tbl,
        },
        "clustering": {
            "features": clust_features,
            "k_search": k_evals,
            "chosen_k": int(best_k),
            "chosen_silhouette": [x["silhouette"] for x in k_evals if x["k"] == best_k][0],
            "ari_kmeans_vs_ward": round(ari_km_ward, 4),
            "kruskal_price_H": round(float(kw_cl.statistic), 2),
            "kruskal_price_p": float(kw_cl.pvalue),
            "profiles": cluster_profiles,
        },
    }

    # --- Plot 05: PCA & Clusters ---
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    ks = [x["k"] for x in k_evals]
    sils = [x["silhouette"] for x in k_evals]
    ax_twin = axes[0, 0].twinx()
    b1 = axes[0, 0].bar(range(1, len(eigvals) + 1), eigvals, color="#3b82f6", alpha=0.72, label="Собств. значения λ (PCA)")
    l1 = axes[0, 0].axhline(1.0, color="#dc2626", ls="--", lw=1.3, label="Порог Кайзера λ=1")
    l2, = ax_twin.plot(range(1, len(eigvals) + 1), cum_var * 100, "o-", color="#059669", lw=2, label="Накопленная дисперсия, %")
    axes[0, 0].set_title(f"PCA: собственные значения и объяснённая дисперсия (KMO={kmo_bart['kmo']:.3f})")
    axes[0, 0].set_xlabel("Номер главной компоненты")
    axes[0, 0].set_ylabel("Собственное значение λ")
    ax_twin.set_ylabel("Накопленная дисперсия, %")
    ax_twin.set_ylim(0, 112)
    h1_leg, lab1_leg = axes[0, 0].get_legend_handles_labels()
    h2_leg, lab2_leg = ax_twin.get_legend_handles_labels()
    axes[0, 0].legend(h1_leg + h2_leg, lab1_leg + lab2_leg, loc="center right", fontsize=8.5, framealpha=0.92)

    axes[0, 1].plot(ks, [x["inertia"] for x in k_evals], "o-", color="#2563eb", lw=2, label="Инерция (Elbow)")
    ax2_t = axes[0, 1].twinx()
    ax2_t.plot(ks, sils, "s--", color="#d97706", lw=2, label="Silhouette score")
    axes[0, 1].set_title(f"Выбор числа кластеров k (оптимум k={best_k}, Silhouette={results['multivariate']['clustering']['chosen_silhouette']:.3f})")
    axes[0, 1].set_xlabel("Число кластеров k")
    axes[0, 1].set_ylabel("Inertia")
    ax2_t.set_ylabel("Silhouette")
    h3_leg, lab3_leg = axes[0, 1].get_legend_handles_labels()
    h4_leg, lab4_leg = ax2_t.get_legend_handles_labels()
    axes[0, 1].legend(h3_leg + h4_leg, lab3_leg + lab4_leg, loc="upper center", fontsize=8.5, framealpha=0.92)

    pal = sns.color_palette("Set1", n_colors=best_k)
    for cid in sorted(cluster_profiles.keys()):
        mask_c = reg_df["cluster"] == cid
        axes[1, 0].scatter(pca_scores[mask_c, 0], pca_scores[mask_c, 1], s=24, alpha=0.68, color=pal[cid], label=f"Кластер {cid} (n={cluster_profiles[cid]['n']}, Me=${cluster_profiles[cid]['median_price_m2']:,.0f}/м²)")
    pca_ru_labels = {
        "area_total": ("Площадь", -0.35, 0.25),
        "rooms": ("Комнат", -0.55, -0.25),
        "storey": ("Этаж", -0.15, -0.32),
        "storeys_imp": ("Этажность", 0.10, 0.22),
        "house_age": ("Возраст", -0.35, -0.28),
        "dist_center_km": ("До центра", -0.15, 0.25),
        "dist_metro_m": ("До метро", -0.55, -0.25),
    }
    for i, fname in enumerate(pca_features):
        dx, dy = loadings[i, 0] * 3.0, loadings[i, 1] * 3.0
        axes[1, 0].arrow(0, 0, dx, dy, color="#111827", alpha=0.82, head_width=0.11, lw=1.2)
        lbl, ox, oy = pca_ru_labels[fname]
        axes[1, 0].text(dx + ox, dy + oy, lbl, fontsize=8.5, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.72))
    axes[1, 0].set_title("Сегменты (K-Means) в пространстве PC1–PC2 + биплот нагрузок")
    axes[1, 0].set_xlabel(f"PC1 ({exp_var_ratio[0]*100:.1f}% дисп.)")
    axes[1, 0].set_ylabel(f"PC2 ({exp_var_ratio[1]*100:.1f}% дисп.)")
    axes[1, 0].legend(fontsize=7.8, loc="upper right", framealpha=0.9)

    for cid in sorted(cluster_profiles.keys()):
        sub_c = reg_df[reg_df["cluster"] == cid]
        axes[1, 1].scatter(sub_c["lon"], sub_c["lat"], s=26, alpha=0.78, color=pal[cid], label=f"Кластер {cid} ({cluster_profiles[cid]['top_district']})")
    axes[1, 1].scatter([MINSK_CENTER_LON], [MINSK_CENTER_LAT], marker="*", s=180, color="black", zorder=5, label="Центр Минска")
    axes[1, 1].set_title("Географическое распределение кластеров по Минску")
    axes[1, 1].set_xlabel("Долгота")
    axes[1, 1].set_ylabel("Широта")
    axes[1, 1].legend(fontsize=8)

    fig.suptitle("Многомерный анализ: снижение размерности (PCA) и кластерная сегментация рынка", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "05_pca_and_clusters.png")
    plt.close(fig)

    # =========================================================================
    # 6. MACHINE LEARNING, FEATURE ENGINEERING, SELECTION & SHAP (Task 8)
    # =========================================================================
    ml_df = df.copy()
    ml_df["repair_ord"] = ml_df["repair_state"].map({
        "без отделки": 0.0,
        "строительная отделка": 1.0,
        "плохое состояние": 1.0,
        "нормальный": 2.0,
        "хороший": 3.0,
    })
    ml_df["repair_missing"] = ml_df["repair_state"].isna().astype(float)
    ml_df["house_type_cat"] = ml_df["house_type"].fillna("Не указано")
    ml_df["balcony_cat"] = ml_df["balcony_type"].fillna("Не указано")
    ml_df["metro_line_cat"] = ml_df["metro_line_id"].fillna(-1).astype(int).astype(str)
    ml_df["furniture_bin"] = (ml_df["furniture"] == "есть").astype(float)

    num_feats = [
        "area_total", "rooms", "area_per_room", "area_living", "living_share",
        "storey", "storeys", "floor_ratio", "is_first_floor", "is_last_floor",
        "house_age", "is_under_construction", "dist_center_km", "dist_metro_m",
        "near_metro_1km", "repair_ord", "repair_missing", "furniture_bin",
        "is_agency", "is_minsk_world", "has_video",
    ]
    cat_feats = ["district", "house_type_cat", "balcony_cat", "metro_line_cat"]

    X_ml = ml_df[num_feats + cat_feats].copy()
    for nf in num_feats:
        X_ml[nf] = X_ml[nf].astype(float)
    y_ml = ml_df["price_usd"].to_numpy(dtype=float)

    # Stratified split by price quartile
    price_bins = pd.qcut(y_ml, q=4, labels=False)
    X_train, X_test, y_train, y_test = train_test_split(
        X_ml, y_ml, test_size=0.20, random_state=42, stratify=price_bins
    )

    prep = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_feats),
        ("cat", OneHotEncoder(sparse_output=False, handle_unknown="ignore"), cat_feats),
    ])
    prep_tree = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), num_feats),
        ("cat", OneHotEncoder(sparse_output=False, handle_unknown="ignore"), cat_feats),
    ])

    from sklearn.compose import TransformedTargetRegressor
    models = {
        "Ridge (log-target)": (prep, TransformedTargetRegressor(regressor=RidgeCV(alphas=np.logspace(-2, 3, 40)), func=np.log, inverse_func=np.exp)),
        "Lasso (log-target)": (prep, TransformedTargetRegressor(regressor=LassoCV(cv=5, random_state=42, max_iter=10000), func=np.log, inverse_func=np.exp)),
        "RandomForest": (prep_tree, RandomForestRegressor(n_estimators=400, max_depth=14, min_samples_leaf=3, random_state=42, n_jobs=-1)),
        "GradientBoosting (log-target)": (prep_tree, TransformedTargetRegressor(regressor=GradientBoostingRegressor(n_estimators=260, learning_rate=0.04, max_depth=3, subsample=0.85, random_state=42), func=np.log, inverse_func=np.exp)),
        "GradientBoosting (linear)": (prep_tree, GradientBoostingRegressor(n_estimators=260, learning_rate=0.04, max_depth=3, subsample=0.85, random_state=42)),
    }

    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    ml_comparison = {}
    fitted_pipes = {}
    for mname, (trf, est) in models.items():
        pipe = Pipeline([("prep", trf), ("est", est)])
        cv_res = cross_validate(
            pipe, X_train, y_train, cv=cv,
            scoring={"r2": "r2", "rmse": "neg_root_mean_squared_error", "mae": "neg_mean_absolute_error"},
            n_jobs=-1,
        )
        pipe.fit(X_train, y_train)
        pred_te = pipe.predict(X_test)
        fitted_pipes[mname] = pipe
        ml_comparison[mname] = {
            "cv_r2_mean": round(float(cv_res["test_r2"].mean()), 4),
            "cv_r2_std": round(float(cv_res["test_r2"].std()), 4),
            "cv_rmse": round(float(-cv_res["test_rmse"].mean()), 1),
            "cv_mae": round(float(-cv_res["test_mae"].mean()), 1),
            "test_r2": round(float(r2_score(y_test, pred_te)), 4),
            "test_rmse": round(float(root_mean_squared_error(y_test, pred_te)), 1),
            "test_mae": round(float(mean_absolute_error(y_test, pred_te)), 1),
            "test_mape_pct": round(float(mean_absolute_percentage_error(y_test, pred_te) * 100), 2),
        }

    # Feature selection approach 1: Lasso (standardized log-target)
    lasso_pipe = fitted_pipes["Lasso (log-target)"]
    feat_names_scaled = lasso_pipe.named_steps["prep"].get_feature_names_out()
    feat_names_clean = [f.replace("num__", "").replace("cat__", "") for f in feat_names_scaled]
    lasso_coefs = lasso_pipe.named_steps["est"].regressor_.coef_
    lasso_tbl = [
        {"feature": f, "coef_log": round(float(c), 4), "abs_coef": round(abs(float(c)), 4)}
        for f, c in zip(feat_names_clean, lasso_coefs)
    ]
    lasso_nonzero = sorted([x for x in lasso_tbl if abs(x["coef_log"]) > 1e-6], key=lambda x: x["abs_coef"], reverse=True)
    lasso_zeroed = [x["feature"] for x in lasso_tbl if abs(x["coef_log"]) <= 1e-6]

    # Feature selection approach 2: Permutation Importance & Tree Gini on best tree model
    best_tree_name = "GradientBoosting (linear)" if ml_comparison["GradientBoosting (linear)"]["cv_r2_mean"] >= ml_comparison["RandomForest"]["cv_r2_mean"] else "RandomForest"
    # Also check permutation importance on the overall best ML model!
    best_overall_name = max(ml_comparison.keys(), key=lambda k: ml_comparison[k]["test_r2"])
    best_pipe = fitted_pipes[best_overall_name]
    perm_imp = permutation_importance(best_pipe, X_test, y_test, n_repeats=30, random_state=42, scoring="r2")
    perm_tbl = sorted([
        {"feature": f, "perm_r2_drop": round(float(m), 4), "perm_std": round(float(s), 4)}
        for f, m, s in zip(X_ml.columns, perm_imp.importances_mean, perm_imp.importances_std)
    ], key=lambda x: x["perm_r2_drop"], reverse=True)

    # Feature selection approach 3: SHAP on GradientBoosting (linear) (so SHAP values are directly in USD!)
    gbr_lin_pipe = fitted_pipes["GradientBoosting (linear)"]
    X_train_tr = gbr_lin_pipe.named_steps["prep"].transform(X_train)
    X_test_tr = gbr_lin_pipe.named_steps["prep"].transform(X_test)
    tree_fnames = [f.replace("num__", "").replace("cat__", "") for f in gbr_lin_pipe.named_steps["prep"].get_feature_names_out()]
    gbr_est = gbr_lin_pipe.named_steps["est"]
    explainer = shap.TreeExplainer(gbr_est)
    shap_values = explainer.shap_values(X_test_tr)
    mean_abs_shap = np.mean(np.abs(shap_values), axis=0)
    shap_tbl = sorted([
        {"feature": f, "mean_abs_shap_usd": round(float(v), 1)}
        for f, v in zip(tree_fnames, mean_abs_shap)
    ], key=lambda x: x["mean_abs_shap_usd"], reverse=True)

    tree_mdi = gbr_est.feature_importances_
    mdi_tbl = sorted([
        {"feature": f, "mdi_importance": round(float(v), 4)}
        for f, v in zip(tree_fnames, tree_mdi)
    ], key=lambda x: x["mdi_importance"], reverse=True)

    results["ml"] = {
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "n_raw_features": int(X_ml.shape[1]),
        "n_encoded_features": int(len(tree_fnames)),
        "models": ml_comparison,
        "best_overall_model": best_overall_name,
        "feature_selection": {
            "lasso_alpha": round(float(lasso_pipe.named_steps["est"].regressor_.alpha_), 5),
            "lasso_n_selected": len(lasso_nonzero),
            "lasso_n_zeroed": len(lasso_zeroed),
            "lasso_top15": lasso_nonzero[:15],
            "lasso_zeroed_sample": lasso_zeroed,
            "permutation_top15": perm_tbl[:15],
            "tree_mdi_top15": mdi_tbl[:15],
            "shap_top15_usd": shap_tbl[:15],
        },
    }

    # --- Plot 06: ML Comparison, Lasso, Permutation, SHAP ---
    fig = plt.figure(figsize=(15, 10))
    gs = fig.add_gridspec(2, 2, hspace=0.32, wspace=0.28)

    ax1 = fig.add_subplot(gs[0, 0])
    mnames = list(ml_comparison.keys())
    y_pos = np.arange(len(mnames))
    ax1.barh(y_pos - 0.18, [ml_comparison[m]["cv_r2_mean"] for m in mnames], height=0.34, color="#60a5fa", label="5-Fold CV R²")
    ax1.barh(y_pos + 0.18, [ml_comparison[m]["test_r2"] for m in mnames], height=0.34, color="#1d4ed8", label="Test R²")
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(mnames, fontsize=8.5)
    ax1.set_xlim(0.5, 1.0)
    ax1.set_xlabel("R² (чем выше, тем лучше)")
    ax1.set_title("Качество ML-моделей прогнозирования цены (USD)")
    ax1.legend(fontsize=8.5)
    for i, m in enumerate(mnames):
        ax1.text(ml_comparison[m]["test_r2"] + 0.006, i + 0.18, f"{ml_comparison[m]['test_r2']:.3f} (MAPE {ml_comparison[m]['test_mape_pct']:.1f}%)", va="center", fontsize=7.5)

    ax2 = fig.add_subplot(gs[0, 1])
    top_lasso = lasso_nonzero[:12][::-1]
    colors_l = ["#059669" if x["coef_log"] > 0 else "#dc2626" for x in top_lasso]
    ax2.barh([x["feature"] for x in top_lasso], [x["coef_log"] for x in top_lasso], color=colors_l)
    ax2.axvline(0, color="black", lw=0.9)
    ax2.set_title(f"Отбор №1: L1-регуляризация LassoCV (отобрано {len(lasso_nonzero)} из {len(feat_names_clean)})")
    ax2.set_xlabel("Стандартизированный коэффициент для ln(Цена)")
    ax2.tick_params(axis="y", labelsize=8)

    ax3 = fig.add_subplot(gs[1, 0])
    top_perm = perm_tbl[:12][::-1]
    ax3.barh([x["feature"] for x in top_perm], [x["perm_r2_drop"] for x in top_perm], xerr=[x["perm_std"] for x in top_perm], color="#7c3aed", alpha=0.85)
    ax3.set_title(f"Отбор №2: Permutation Importance ({best_overall_name})")
    ax3.set_xlabel("Падение R² при перестановке признака (Test)")
    ax3.tick_params(axis="y", labelsize=8)

    ax4 = fig.add_subplot(gs[1, 1])
    top_shap = shap_tbl[:12][::-1]
    ax4.barh([x["feature"] for x in top_shap], [x["mean_abs_shap_usd"] / 1000.0 for x in top_shap], color="#ea580c", alpha=0.88)
    ax4.set_title("Отбор №3: SHAP Importance (TreeExplainer на GBR)")
    ax4.set_xlabel("Средний |SHAP-вклад| в цену квартиры, тыс. USD")
    ax4.tick_params(axis="y", labelsize=8)

    fig.suptitle("Машинное обучение и отбор признаков (L1 Lasso, Permutation Importance, SHAP)", fontsize=13, fontweight="bold")
    fig.savefig(PLOTS_DIR / "06_ml_comparison_and_importance.png", bbox_inches="tight")
    plt.close(fig)

    # Extra dedicated SHAP beeswarm plot so direction of impact is crystal clear!
    plt.figure(figsize=(10, 6))
    shap.summary_plot(shap_values, X_test_tr, feature_names=tree_fnames, max_display=14, show=False)
    plt.title("SHAP Beeswarm: направление и сила влияния признаков на цену квартиры (USD)", fontsize=12, fontweight="bold")
    plt.xlabel("SHAP-значение (влияние на прогноз цены, USD)")
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "06b_shap_beeswarm.png", bbox_inches="tight")
    plt.close()

    # =========================================================================
    # 7. TIME SERIES ANALYSIS (Task 9)
    # =========================================================================
    # Weekly regular series over 15 weeks: 2026-08-31 .. 2026-12-13
    ts_df = df[df["created_dt"] >= "2026-08-31"].copy()
    ts_df["week"] = ts_df["created_dt"].dt.to_period("W")
    weekly = ts_df.groupby("week").agg(
        n=("code", "count"),
        med_all=("price_per_m2_usd", "median"),
        mean_all=("price_per_m2_usd", "mean"),
        med_non_okt=("price_per_m2_usd", lambda s: s[ts_df.loc[s.index, "district"] != "Октябрьский"].median()),
        share_okt=("district", lambda s: (s == "Октябрьский").mean()),
    ).sort_index()

    # Also monthly 2026 (12 months)
    ts_m_df = df[df["created_dt"] >= "2026-01-01"].copy()
    ts_m_df["month"] = ts_m_df["created_dt"].dt.to_period("M")
    monthly = ts_m_df.groupby("month").agg(
        n=("code", "count"),
        med_all=("price_per_m2_usd", "median"),
        mean_all=("price_per_m2_usd", "mean"),
        med_non_okt=("price_per_m2_usd", lambda s: s[ts_m_df.loc[s.index, "district"] != "Октябрьский"].median()),
        share_okt=("district", lambda s: (s == "Октябрьский").mean()),
    ).sort_index()

    def analyze_ts(series_vals: np.ndarray, label: str, holdout: int = 3):
        t = np.arange(1, len(series_vals) + 1, dtype=float)
        # Autocorrelation r1, r2, r3
        acf_vals = acf(series_vals, nlags=min(6, len(series_vals) // 2), fft=False)
        pacf_vals = pacf(series_vals, nlags=min(5, len(series_vals) // 2 - 1), method="ywm")
        lb = acorr_ljungbox(series_vals, lags=[1, 2, 3], return_df=True)
        adf_res = adfuller(series_vals, autolag="AIC")
        # Linear trend + Kendall tau (Mann-Kendall trend test!)
        ols_t = sm.OLS(series_vals, sm.add_constant(t)).fit()
        mk_tau = stats.kendalltau(t, series_vals)
        # Moving average MA(3)
        ma3 = pd.Series(series_vals).rolling(3).mean().to_numpy()
        # Train / holdout evaluation (last `holdout` points)
        train_s, test_s = series_vals[:-holdout], series_vals[-holdout:]
        t_tr, t_te = t[:-holdout], t[-holdout:]
        ols_tr = sm.OLS(train_s, sm.add_constant(t_tr)).fit()
        pred_lin_te = ols_tr.predict(sm.add_constant(t_te))
        ses_fit = SimpleExpSmoothing(train_s, initialization_method="estimated").fit()
        pred_ses_te = ses_fit.forecast(holdout)
        holt_fit = Holt(train_s, initialization_method="estimated").fit()
        pred_holt_te = holt_fit.forecast(holdout)

        # Full fit SES & Holt for 3-step ahead forecast
        ses_full = SimpleExpSmoothing(series_vals, initialization_method="estimated").fit()
        holt_full = Holt(series_vals, initialization_method="estimated").fit()
        fc_ses = ses_full.forecast(3)
        fc_holt = holt_full.forecast(3)
        resid_std = float(np.std(series_vals - holt_full.fittedvalues, ddof=2))
        fc_ci_lo = fc_holt - 1.96 * resid_std * np.sqrt(np.arange(1, 4))
        fc_ci_hi = fc_holt + 1.96 * resid_std * np.sqrt(np.arange(1, 4))

        return {
            "label": label,
            "n_periods": int(len(series_vals)),
            "values": [round(float(x), 1) for x in series_vals],
            "r1": round(float(acf_vals[1]), 4),
            "r2": round(float(acf_vals[2]), 4),
            "r3": round(float(acf_vals[3]), 4) if len(acf_vals) > 3 else None,
            "acf": [round(float(x), 4) for x in acf_vals],
            "pacf": [round(float(x), 4) for x in pacf_vals],
            "ljung_box_p_lag1_3": [round(float(p), 4) for p in lb["lb_pvalue"].tolist()],
            "adf_stat": round(float(adf_res[0]), 3),
            "adf_p": round(float(adf_res[1]), 4),
            "linear_trend": {
                "intercept": round(float(ols_t.params[0]), 2),
                "slope": round(float(ols_t.params[1]), 2),
                "slope_p": round(float(ols_t.pvalues[1]), 4),
                "r2": round(float(ols_t.rsquared), 4),
            },
            "mann_kendall": {"tau": round(float(mk_tau.statistic), 4), "p": round(float(mk_tau.pvalue), 4)},
            "holdout_mape_pct": {
                "linear_trend": round(float(mean_absolute_percentage_error(test_s, pred_lin_te) * 100), 2),
                "ses": round(float(mean_absolute_percentage_error(test_s, pred_ses_te) * 100), 2),
                "holt": round(float(mean_absolute_percentage_error(test_s, pred_holt_te) * 100), 2),
            },
            "ses_alpha": round(float(ses_full.params["smoothing_level"]), 3),
            "forecast_3_holt": [round(float(x), 1) for x in fc_holt],
            "forecast_3_ses": [round(float(x), 1) for x in fc_ses],
            "forecast_3_ci95_lo": [round(float(x), 1) for x in fc_ci_lo],
            "forecast_3_ci95_hi": [round(float(x), 1) for x in fc_ci_hi],
            "ma3": [round(float(x), 1) if not np.isnan(x) else None for x in ma3],
            "ses_fitted": [round(float(x), 1) for x in ses_full.fittedvalues],
            "holt_fitted": [round(float(x), 1) for x in holt_full.fittedvalues],
        }

    ts_weekly_all = analyze_ts(weekly["med_all"].to_numpy(dtype=float), "Недельная медиана $/м² (весь Минск, 15 нед.)")
    ts_weekly_non_okt = analyze_ts(weekly["med_non_okt"].to_numpy(dtype=float), "Недельная медиана $/м² (без Октябрьского р-на, 15 нед.)")
    ts_monthly_all = analyze_ts(monthly["med_all"].to_numpy(dtype=float), "Месячная медиана $/м² (весь Минск, 12 мес. 2026)", holdout=3)
    ts_monthly_non_okt = analyze_ts(monthly["med_non_okt"].to_numpy(dtype=float), "Месячная медиана $/м² (без Октябрьского р-на, 12 мес. 2026)", holdout=3)

    # Correlation between weekly share_okt and weekly med_all
    sp_okt_ts = stats.spearmanr(weekly["share_okt"], weekly["med_all"])

    results["time_series"] = {
        "weekly_dates": [str(p) for p in weekly.index],
        "weekly_counts": [int(x) for x in weekly["n"]],
        "weekly_share_okt_pct": [round(float(x * 100), 1) for x in weekly["share_okt"]],
        "corr_share_okt_vs_med_all": {"spearman_rho": round(float(sp_okt_ts.statistic), 4), "p": float(sp_okt_ts.pvalue)},
        "weekly_all": ts_weekly_all,
        "weekly_non_okt": ts_weekly_non_okt,
        "monthly_dates": [str(p) for p in monthly.index],
        "monthly_counts": [int(x) for x in monthly["n"]],
        "monthly_share_okt_pct": [round(float(x * 100), 1) for x in monthly["share_okt"]],
        "monthly_all": ts_monthly_all,
        "monthly_non_okt": ts_monthly_non_okt,
    }

    # --- Plot 07: Time Series Dynamics ---
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    w_idx = np.arange(1, len(weekly) + 1)
    w_lbls = [str(p).split("/")[0][5:] for p in weekly.index]

    axes[0, 0].plot(w_idx, weekly["med_all"], "o-", color="#2563eb", lw=2, label="Весь рынок (медиана $/м²)")
    axes[0, 0].plot(w_idx, weekly["med_non_okt"], "s-", color="#059669", lw=2, label="Без Октябрьского р-на (вторичка/прочие)")
    ax_s = axes[0, 0].twinx()
    ax_s.bar(w_idx, weekly["share_okt"] * 100, alpha=0.22, color="#f59e0b", label="Доля Октябрьского р-на, %")
    axes[0, 0].set_xticks(w_idx[::2])
    axes[0, 0].set_xticklabels(w_lbls[::2], rotation=25, fontsize=8.5)
    axes[0, 0].set_ylim(1600, 3250)
    axes[0, 0].set_title(f"Недельная динамика цены/м² и эффект структуры (ρ={sp_okt_ts.statistic:.2f}, p={sp_okt_ts.pvalue:.3f})")
    axes[0, 0].set_ylabel("Цена за м², USD")
    ax_s.set_ylim(0, 88)
    ax_s.set_ylabel("Доля Октябрьского р-на, %")
    axes[0, 0].legend(loc="upper left", fontsize=8)
    ax_s.legend(loc="upper right", fontsize=8)

    # Smoothing & Forecast on Non-Oktyabrsky 15-week series
    axes[0, 1].plot(w_idx, weekly["med_non_okt"], "o-", color="#111827", lw=1.6, label="Факт (вне Октябрьского)")
    axes[0, 1].plot(w_idx, ts_weekly_non_okt["ma3"], "--", color="#f59e0b", lw=1.8, label="MA(3)")
    axes[0, 1].plot(w_idx, ts_weekly_non_okt["holt_fitted"], ":", color="#2563eb", lw=2, label="Метод Хольта (fit)")
    fc_x = np.array([16, 17, 18])
    axes[0, 1].plot(fc_x, ts_weekly_non_okt["forecast_3_holt"], "D-", color="#dc2626", lw=2, label="Прогноз Хольта (3 нед.)")
    axes[0, 1].fill_between(fc_x, ts_weekly_non_okt["forecast_3_ci95_lo"], ts_weekly_non_okt["forecast_3_ci95_hi"], color="#dc2626", alpha=0.18, label="95% ДИ прогноза")
    axes[0, 1].set_title(f"Сглаживание и прогноз цены/м² (Holdout MAPE Holt={ts_weekly_non_okt['holdout_mape_pct']['holt']:.1f}%)")
    axes[0, 1].set_xlabel("Неделя (t = 1..15, прогноз 16..18)")
    axes[0, 1].set_ylabel("Цена за м², USD")
    axes[0, 1].legend(fontsize=8)

    # Monthly 2026 dynamics
    m_idx = np.arange(1, len(monthly) + 1)
    m_lbls = [str(p) for p in monthly.index]
    axes[1, 0].plot(m_idx, monthly["med_all"], "o-", color="#2563eb", lw=2, label="Весь рынок (медиана $/м²)")
    axes[1, 0].plot(m_idx, monthly["med_non_okt"], "s-", color="#059669", lw=2, label="Без Октябрьского р-на")
    axes[1, 0].set_xticks(m_idx)
    axes[1, 0].set_xticklabels(m_lbls, rotation=35, fontsize=8)
    axes[1, 0].set_title("Месячная динамика за 2026 год (по дате создания объявления)")
    axes[1, 0].set_ylabel("Цена за м², USD")
    axes[1, 0].legend(fontsize=8.5)

    # ACF plot for weekly non-okt vs all
    lags = np.arange(len(ts_weekly_non_okt["acf"]))
    axes[1, 1].bar(lags - 0.15, ts_weekly_all["acf"], width=0.3, color="#2563eb", alpha=0.8, label=f"Весь рынок (r1={ts_weekly_all['r1']:.2f})")
    axes[1, 1].bar(lags + 0.15, ts_weekly_non_okt["acf"], width=0.3, color="#059669", alpha=0.8, label=f"Без Октябрьского (r1={ts_weekly_non_okt['r1']:.2f})")
    conf_b = 1.96 / math.sqrt(len(weekly))
    axes[1, 1].axhline(conf_b, color="#dc2626", ls="--", lw=1)
    axes[1, 1].axhline(-conf_b, color="#dc2626", ls="--", lw=1)
    axes[1, 1].axhline(0, color="black", lw=0.8)
    axes[1, 1].set_title("Автокорреляционная функция (ACF) недельного ряда")
    axes[1, 1].set_xlabel("Лаг (недели)")
    axes[1, 1].set_ylabel("ACF")
    axes[1, 1].legend(fontsize=8.5)

    fig.suptitle("Анализ временных рядов: динамика цен предложения 1 м² в г. Минске (2026 г.)", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(PLOTS_DIR / "07_timeseries_dynamics.png")
    plt.close(fig)

    # Save complete summary JSON
    with open(RESULTS_JSON, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("Analysis complete! Summary written to:", RESULTS_JSON)


if __name__ == "__main__":
    main()
