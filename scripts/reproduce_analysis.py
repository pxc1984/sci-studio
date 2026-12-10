# %% [markdown]
# # Натуральный мёд (HS2017 040900): единый расчётный ноутбук итогового проекта
#
# **Тема:** анализ экспортного потенциала и факторов международной торговли на примере российского натурального мёда.
#
# Ноутбук собирает результаты всех этапов курса в один воспроизводимый расчёт:
# 1. Мировая торговля и позиция России (OEC/BACI, 2018–2024): динамика, топ-экспортёры, RCA, концентрация покупателей.
# 2. Сегментация импортных рынков (K-means, WCSS, силуэт, ARI) и гравитационная модель мировой торговли с проверкой на 2023–2024 годах.
# 3. Панель российского экспорта: pooled OLS, модели с фиксированными (FE) и случайными (RE) эффектами, тесты Хаусмана и Мундлака, рейтинг недоосвоенных рынков.
# 4. Сравнение условий доступа для двух рынков из рейтинга FE — Узбекистана и Польши: тарифы, формула полной стоимости доступа `C_access` и сроки подготовки поставки.
#
# Все ответы API кэшируются в `data/cache/` (папка не коммитится), таблицы сохраняются в `analysis/tables/`, графики — в `article/figures/`.
#
# Запуск из корня репозитория: `python scripts/reproduce_analysis.py` или по ячейкам в Jupyter.

# %%
from __future__ import annotations

import hashlib
import json
import math
import sys
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
import statsmodels.api as sm
from IPython.display import display
from linearmodels.panel import PanelOLS, RandomEffects
from matplotlib import font_manager
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (
    adjusted_rand_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    silhouette_score,
)
from sklearn.preprocessing import StandardScaler

# Путь к корню репозитория: работает и как скрипт, и из ноутбука в analysis/
if "__file__" in globals():
    ROOT = Path(__file__).resolve().parent.parent
else:
    ROOT = Path.cwd()
    if ROOT.name in {"analysis", "scripts"}:
        ROOT = ROOT.parent

CACHE_DIR = ROOT / "data" / "cache"
TABLES_DIR = ROOT / "analysis" / "tables"
FIGURES_DIR = ROOT / "article" / "figures"
for directory in (CACHE_DIR, TABLES_DIR, FIGURES_DIR):
    directory.mkdir(parents=True, exist_ok=True)

# Шрифт графиков совпадает со шрифтом статьи и слайдов (Computer Modern Sans)
for font_path in (ROOT / "article" / "fonts").glob("*.otf"):
    font_manager.fontManager.addfont(str(font_path))
plt.rcParams.update({
    "font.family": "CMU Sans Serif",
    "font.size": 13,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.titlesize": 14,
    "axes.labelsize": 13,
    "xtick.labelsize": 12,
    "ytick.labelsize": 12,
    "legend.fontsize": 11,
})

ACCENT = "#3332B2"   # стальной синий из презентации обзора GTAIC
MUTED = "#6B7280"
LIGHT = "#CBD5E1"
DANGER = "#B91C1C"
OK = "#15803D"

OEC_BASE_URL = "https://api.oec.world/tesseract"
TRADE_CUBE = "trade_i_baci_a_17"
PRODUCT_KEY = "1040900"  # внутренний идентификатор HS2017 040900 в OEC
WDI_BASE_URL = "https://api.worldbank.org/v2"
REFRESH_DATA = False  # True — принудительно перезагрузить ответы API

source_log: list[dict] = []


def fetch_json(base: str, params: dict | None = None) -> tuple[dict, str]:
    """GET с дисковым кэшем и контролем SHA256 сохранённого ответа."""
    params = params or {}
    public_url = requests.Request("GET", base, params=params).prepare().url or base
    cache_key = hashlib.sha256(public_url.encode()).hexdigest()[:24]
    path = CACHE_DIR / f"{cache_key}.json"
    meta_path = CACHE_DIR / f"{cache_key}.meta.json"
    if path.exists() and meta_path.exists() and not REFRESH_DATA:
        raw = path.read_bytes()
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if hashlib.sha256(raw).hexdigest() != meta["SHA256"]:
            raise ValueError("Сохранённый ответ изменён. Нужна повторная загрузка.")
        payload = json.loads(raw)
    else:
        response = requests.get(
            base, params=params, headers={"User-Agent": "Mozilla/5.0"}, timeout=180
        )
        response.raise_for_status()
        payload = response.json()
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        meta = {
            "URL": public_url,
            "Дата получения": datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds"),
            "SHA256": hashlib.sha256(raw).hexdigest(),
            "Файл": path.name,
        }
        path.write_bytes(raw)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    source_log.append(meta)
    return payload, public_url


def load_oec_data(drilldowns: list[str], include: list[str] | None = None) -> tuple[pd.DataFrame, str]:
    params = {
        "cube": TRADE_CUBE,
        "drilldowns": ",".join(drilldowns),
        "measures": "Trade Value,Quantity",
        "locale": "en",
        "parents": "false",
    }
    if include:
        params["include"] = ";".join(include)
    frames = []
    offset, limit = 0, 50000
    while True:
        payload, url = fetch_json(
            f"{OEC_BASE_URL}/data.jsonrecords", {**params, "limit": f"{limit},{offset}"}
        )
        frame = pd.DataFrame(payload.get("data", []))
        if frame.empty:
            break
        frames.append(frame)
        if len(frame) < limit:
            break
        offset += limit
    result = pd.concat(frames, ignore_index=True)
    if "Year" in result.columns:
        result["Year"] = result["Year"].astype(int)
    result["Trade Value"] = result["Trade Value"].astype(float)
    result["Quantity"] = pd.to_numeric(result["Quantity"], errors="coerce")
    return result, url


def load_wdi_panel(indicator: str, value_name: str, start_year: int, end_year: int) -> tuple[pd.DataFrame, str]:
    payload, url = fetch_json(
        f"{WDI_BASE_URL}/country/all/indicator/{indicator}",
        {"format": "json", "date": f"{start_year}:{end_year}", "per_page": 20000},
    )
    rows = [
        {"ISO3": item["countryiso3code"], "Year": int(item["date"]), value_name: item["value"]}
        for item in payload[1]
        if item["countryiso3code"] and item["value"] is not None
    ]
    return pd.DataFrame(rows), url


def load_country_coordinates() -> tuple[pd.DataFrame, str]:
    payload, url = fetch_json(f"{WDI_BASE_URL}/country", {"format": "json", "per_page": 400})
    rows = [
        {
            "ISO3": item["id"],
            "Регион": item["region"]["value"],
            "Широта": pd.to_numeric(item["latitude"], errors="coerce"),
            "Долгота": pd.to_numeric(item["longitude"], errors="coerce"),
        }
        for item in payload[1]
        if item["region"]["value"] != "Aggregates"
    ]
    return pd.DataFrame(rows), url


def save_table(df: pd.DataFrame, name: str, index: bool = False) -> None:
    df.to_csv(TABLES_DIR / f"{name}.csv", index=index, encoding="utf-8-sig")


# %% [markdown]
# ## 1. Мировая торговля и место России (2018–2024)
#
# Суммируем двусторонние потоки BACI по всему миру и по России. Мировой экспорт считаем один раз как сумму всех зарегистрированных двусторонних потоков, без двойного сложения экспорта и импорта.

# %%
YEARS = list(range(2018, 2025))
world, oec_url = load_oec_data(
    ["Year", "Exporter Country", "Importer Country", "HS6"],
    include=["HS6:1040900", "Year:" + ",".join(map(str, YEARS))],
)
world.columns = [c.strip() for c in world.columns]
world["ISO3 экспортера"] = world["Exporter Country ID"].astype(str).str[-3:].str.upper()
world["ISO3 импортера"] = world["Importer Country ID"].astype(str).str[-3:].str.upper()
world = world.rename(columns={
    "Exporter Country": "Экспортер",
    "Importer Country": "Импортер",
    "Trade Value": "Поток, долл.",
    "Quantity": "Объём, тонн",
})
print(f"Загружено потоков BACI: {len(world):,}; стран-экспортёров: {world['ISO3 экспортера'].nunique()}")

years_summary = (
    world.assign(Год=world["Year"])
    .groupby("Год")
    .agg(**{
        "Мировая торговля, млн долл.": ("Поток, долл.", lambda s: s.sum() / 1e6),
        "Россия, млн долл.": ("Поток, долл.", lambda s: s[world.loc[s.index, "ISO3 экспортера"] == "RUS"].sum() / 1e6),
        "Число потоков": ("Поток, долл.", "size"),
    })
    .reset_index()
)
years_summary["Доля России, %"] = 100 * years_summary["Россия, млн долл."] / years_summary["Мировая торговля, млн долл."]
save_table(years_summary, "01_world_years")
display(years_summary.round(3))

# Топ-8 экспортёров 2024 года
exp_2024 = (
    world.loc[world["Year"] == 2024]
    .groupby(["ISO3 экспортера", "Экспортер"], as_index=False)["Поток, долл."]
    .sum()
)
world_2024_total = exp_2024["Поток, долл."].sum()
exp_2024["Доля мира, %"] = 100 * exp_2024["Поток, долл."] / world_2024_total
exp_2024["Экспорт, млн долл."] = exp_2024["Поток, долл."] / 1e6
exp_2024 = exp_2024.sort_values("Экспорт, млн долл.", ascending=False)
save_table(exp_2024, "02_top_exporters_2024")

# Покупатели российского мёда в 2024 году
rus_2024 = (
    world.loc[(world["Year"] == 2024) & (world["ISO3 экспортера"] == "RUS")]
    .groupby(["ISO3 импортера", "Импортер"], as_index=False)["Поток, долл."]
    .sum()
    .sort_values("Поток, долл.", ascending=False)
)
rus_2024["Поставки, млн долл."] = rus_2024["Поток, долл."] / 1e6
rus_2024["Доля в экспорте РФ, %"] = 100 * rus_2024["Поток, долл."] / rus_2024["Поток, долл."].sum()
rus_2024["Накопленная доля, %"] = rus_2024["Доля в экспорте РФ, %"].cumsum()
cr3_rus = rus_2024["Доля в экспорте РФ, %"].iloc[:3].sum()
cr5_rus = rus_2024["Доля в экспорте РФ, %"].iloc[:5].sum()
hhi_rus = ((rus_2024["Доля в экспорте РФ, %"] / 100) ** 2).sum()
save_table(rus_2024, "03_russia_destinations_2024")
print(f"Концентрация покупателей РФ в 2024: CR3 = {cr3_rus:.2f}%, CR5 = {cr5_rus:.2f}%, HHI = {hhi_rus:.4f}")

# %% [markdown]
# ### Удельная экспортная стоимость ($/кг)
#
# Делим стоимость на массу в килограммах по потокам с положительным весом. Код HS 040900 объединяет сорта и виды упаковки. По этим данным нельзя выделить долю продаж наливом или оценить наценку за фасовку.

# %%
weighed_flows = world.loc[world["Объём, тонн"].gt(0)]
unit_world_year = weighed_flows.groupby("Year")[["Поток, долл.", "Объём, тонн"]].sum()
unit_world_year["Мир, $/кг"] = unit_world_year["Поток, долл."] / (unit_world_year["Объём, тонн"] * 1000)
unit_rus_year = weighed_flows.loc[weighed_flows["ISO3 экспортера"] == "RUS"].groupby("Year")[["Поток, долл.", "Объём, тонн"]].sum()
unit_rus_year["Россия, $/кг"] = unit_rus_year["Поток, долл."] / (unit_rus_year["Объём, тонн"] * 1000)
unit_by_year = unit_world_year[["Мир, $/кг"]].join(unit_rus_year[["Россия, $/кг", "Объём, тонн"]].rename(columns={"Объём, тонн": "Экспорт РФ, тонн"}))
unit_by_year.index.name = "Год"
save_table(unit_by_year.reset_index(), "03b_unit_values_by_year")

exp_uv_2024 = (
    world.loc[(world["Year"] == 2024) & (world["Объём, тонн"] > 0)]
    .groupby("Экспортер", as_index=False)[["Поток, долл.", "Объём, тонн"]]
    .sum()
)
exp_uv_2024["Цена, $/кг"] = exp_uv_2024["Поток, долл."] / (exp_uv_2024["Объём, тонн"] * 1000)
save_table(exp_uv_2024.sort_values("Поток, долл.", ascending=False), "03c_exporters_unit_values_2024")

world_uv_2024 = unit_world_year.loc[2024, "Мир, $/кг"]
rus_uv_2024 = unit_rus_year.loc[2024, "Россия, $/кг"]
print(f"Средняя цена 2024: мир ${world_uv_2024:.2f}/кг, Россия ${rus_uv_2024:.2f}/кг "
      f"(в 2018 году было ${unit_rus_year.loc[2018, 'Россия, $/кг']:.2f}/кг)")

# %% [markdown]
# ### Рисунки 1–2: динамика мирового рынка и география поставок России

# %%
fig, ax1 = plt.subplots(figsize=(6.4, 2.9))
ax2 = ax1.twinx()
ax2.spines["top"].set_visible(False)
bars = ax1.bar(years_summary["Год"], years_summary["Мировая торговля, млн долл."], color=LIGHT, width=0.62, label="Мир, млн долл.")
line = ax2.plot(years_summary["Год"], years_summary["Россия, млн долл."], color=ACCENT, marker="o", lw=2.2, label="Россия, млн долл.")
for x, y in zip(years_summary["Год"], years_summary["Россия, млн долл."]):
    ax2.annotate(f"{y:.2f}", (x, y), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=12, color=ACCENT, fontweight="bold")
ax1.set_ylabel("Мировая торговля, млн долл.")
ax2.set_ylabel("Экспорт России, млн долл.", color=ACCENT)
ax1.set_ylim(0, 3200)
ax2.set_ylim(0, 10.6)
ax1.set_xticks(years_summary["Год"])
ax1.set_title("Мировая торговля натуральным мёдом и экспорт России, 2018–2024", pad=16)
ax1.legend([bars, line[0]], ["Мир (левая шкала)", "Россия (правая шкала)"], loc="lower right", frameon=False, fontsize=12)
fig.savefig(FIGURES_DIR / "world_dynamics.png")
plt.close(fig)

top_dest = rus_2024.head(8).copy()
fig, ax = plt.subplots(figsize=(7.2, 3.5))
colors = [ACCENT if i < 3 else LIGHT for i in range(len(top_dest))]
ax.barh(top_dest["Импортер"][::-1], top_dest["Поставки, млн долл."][::-1], color=colors[::-1], height=0.62)
for i, (_, row) in enumerate(top_dest[::-1].iterrows()):
    ax.text(row["Поставки, млн долл."] + 0.03, i, f"{row['Поставки, млн долл.']:.3f} ({row['Доля в экспорте РФ, %']:.1f}%)", va="center", fontsize=12)
ax.set_xlim(0, 2.65)
ax.set_xlabel("Поставки из России, млн долл.")
ax.set_ylim(-0.6, 7.8)
ax.set_title(f"Крупнейшие покупатели российского мёда в 2024 году (CR3 = {cr3_rus:.2f}%)", pad=16)
fig.savefig(FIGURES_DIR / "russia_destinations_2024.png")
plt.close(fig)

# %% [markdown]
# ## 2. Специализация (RCA) и сегментация импортных рынков
#
# RCA страны равен отношению доли мёда в её экспорте ко всемирной доле мёда в мировом экспорте. Дополнительно сопоставляем 30 крупнейших импортёров по данным обучающего периода 2018–2022 годов: размер импорта, среднегодовой темп роста и ВВП на душу населения.

# %%
# Сопоставление RCA ведущих экспортёров по веб-выгрузке OEC из недели 4 (2024)
# (в веб-выгрузке OEC суммы немного отличаются от API BACI из-за ревизий; см. раздел 3.1 статьи)
rca_table = pd.DataFrame([
    ("Новая Зеландия", 249.79, 10.95, 55.09),
    ("Украина", 164.26, 7.20, 35.50),
    ("Аргентина", 206.25, 9.04, 25.73),
    ("Венгрия", 77.17, 3.38, 4.82),
    ("Индия", 187.11, 8.20, 4.10),
    ("Бразилия", 101.00, 4.43, 2.88),
    ("Испания", 102.68, 4.50, 2.56),
    ("Германия", 132.80, 5.82, 0.86),
    ("Китай", 239.01, 10.47, 0.66),
    ("Россия", 7.315, 0.320, 0.195),
], columns=["Страна", "Экспорт 2024, млн долл.", "Доля мира, %", "RCA 2024"])
save_table(rca_table, "04_rca_comparison_2024")
display(rca_table)

fig, ax = plt.subplots(figsize=(7.2, 3.4))
rca_sorted = rca_table.sort_values("RCA 2024", ascending=True)
bar_colors = [ACCENT if c == "Россия" else (DANGER if v >= 1 else MUTED) for c, v in zip(rca_sorted["Страна"], rca_sorted["RCA 2024"])]
ax.barh(rca_sorted["Страна"], rca_sorted["RCA 2024"], color=bar_colors, height=0.6)
ax.axvline(1.0, color="black", ls="--", lw=1, label="Порог выявленного преимущества (RCA = 1)")
ax.set_xscale("log")
ax.set_xlim(0.1, 120)
ax.set_xlabel("Индекс Балассы RCA")
ax.set_ylim(-0.6, 9.8)
ax.set_title("Выявленное сравнительное преимущество в торговле мёдом, 2024", pad=16)
ax.legend(frameon=False, fontsize=8.5, loc="lower right")
fig.savefig(FIGURES_DIR / "rca_comparison.png")
plt.close(fig)

# Удельная экспортная стоимость мёда по странам, 2024 год ($/кг)
uv_map = exp_uv_2024.set_index("Экспортер")["Цена, $/кг"]
uv_items = [
    ("Россия, 2018", float(unit_rus_year.loc[2018, "Россия, $/кг"]), MUTED),
    ("Россия, 2024", rus_uv_2024, ACCENT),
    ("Китай, 2024", float(uv_map["China"]), LIGHT),
    ("Мир, среднее 2024", world_uv_2024, "#94A3B8"),
    ("Украина, 2024", float(uv_map["Ukraine"]), LIGHT),
    ("Аргентина, 2024", float(uv_map["Argentina"]), LIGHT),
    ("Испания, 2024", float(uv_map["Spain"]), "#64748B"),
    ("Германия, 2024", float(uv_map["Germany"]), "#64748B"),
    ("Новая Зеландия, 2024", float(uv_map["New Zealand"]), OK),
][::-1]
fig, ax = plt.subplots(figsize=(6.4, 3.3))
ax.barh([x[0] for x in uv_items], [x[1] for x in uv_items], color=[x[2] for x in uv_items], height=0.62)
for i, (_, val, _) in enumerate(uv_items):
    ax.text(val + 0.35, i, f"${val:.2f}", va="center", fontsize=12, fontweight="bold")
ax.set_xlim(0, 26.5)
ax.set_xlabel("Удельная экспортная стоимость, долл./кг")
ax.set_ylim(-0.6, len(uv_items) - 0.1)
fig.savefig(FIGURES_DIR / "unit_values_2024.png")
plt.close(fig)

# Проверка ресурсной гипотезы: пашня на человека против нормированного чистого экспорта (NEX)
import sqlite3
db_path = ROOT / "db" / "case_honey.db"
if db_path.exists():
    with sqlite3.connect(db_path) as con:
        trade_balance = pd.read_sql("SELECT * FROM trade_balance_honey_2024 WHERE exports_usd + imports_usd > 100000", con)
    arable_wdi, _ = load_wdi_panel("AG.LND.ARBL.HA.PC", "Пашня на человека, га", 2022, 2024)
    arable_latest = arable_wdi.sort_values("Year").groupby("ISO3", as_index=False).last()
    tb = trade_balance.merge(arable_latest[["ISO3", "Пашня на человека, га"]], left_on="country_id", right_on="ISO3", how="inner")
    tb["NEX"] = (tb["exports_usd"] - tb["imports_usd"]) / (tb["exports_usd"] + tb["imports_usd"])
    tb["Чистый экспортёр"] = tb["NEX"] > 0
    save_table(tb, "04b_resource_vs_nex")
    median_arable = tb["Пашня на человека, га"].median()
    high_share = tb.loc[tb["Пашня на человека, га"] > median_arable, "Чистый экспортёр"].mean()
    low_share = tb.loc[tb["Пашня на человека, га"] <= median_arable, "Чистый экспортёр"].mean()
    print(f"Проверка ресурсов (N={len(tb)} стран с оборотом >$100 тыс.): медиана пашни {median_arable:.3f} га/чел.; "
          f"доля чистых экспортёров выше медианы {100*high_share:.0f}%, ниже медианы {100*low_share:.0f}%")

    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    ax.scatter(tb["Пашня на человека, га"], tb["NEX"], s=45, color=ACCENT, alpha=0.8)
    for _, row in tb.iterrows():
        if row["country_id"] in {"RUS", "NZL", "USA", "CHN", "JPN", "DEU", "UKR", "ARG", "KAZ", "POL", "UZB"}:
            ax.annotate(row["country"], (row["Пашня на человека, га"], row["NEX"]),
                        textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.axhline(0, color=MUTED, ls="--", lw=0.9)
    ax.set_yscale("symlog", linthresh=0.1)
    ax.set_xscale("log")
    ax.set_xlabel("Обеспеченность пашней, га на человека")
    ax.set_ylabel("NEX = (X - M) / (X + M)")
    ax.set_ylim(-1.15, 1.8)
    ax.set_title("Пашня на человека и торговая позиция по мёду в 2024 году", pad=16)
    fig.savefig(FIGURES_DIR / "resource_vs_nex.png")
    plt.close(fig)


# Признаки рынков для кластеризации: только обучающий период 2018–2022
train_trade = world.loc[world["Year"] < 2023].copy()
market_by_year = (
    train_trade.groupby(["Year", "ISO3 импортера", "Импортер"], as_index=False)["Поток, долл."]
    .sum()
)
first_imp = market_by_year.loc[market_by_year["Year"] == 2018, ["ISO3 импортера", "Поток, долл."]].rename(columns={"Поток, долл.": "Импорт 2018"})
last_imp = market_by_year.loc[market_by_year["Year"] == 2022, ["ISO3 импортера", "Импортер", "Поток, долл."]].rename(columns={"Поток, долл.": "Импорт 2022"})
markets = first_imp.merge(last_imp, on="ISO3 импортера").nlargest(30, "Импорт 2022").copy()
markets["Импорт 2022, млн долл."] = markets["Импорт 2022"] / 1e6
markets["Рост импорта, % в год"] = ((markets["Импорт 2022"] / markets["Импорт 2018"]) ** (1 / 4) - 1) * 100

CLUSTER_FEATURES = ["Импорт 2022, млн долл.", "Рост импорта, % в год", "Доход на душу, тыс. долл."]
gdp_pc_wdi, _ = load_wdi_panel("NY.GDP.PCAP.CD", "Доход на душу, долл.", 2022, 2022)
markets = markets.merge(gdp_pc_wdi, left_on="ISO3 импортера", right_on="ISO3", how="left")
# Тайвань не входит в базу Всемирного банка: подставляем официальную оценку DGBAS за 2022 г. ($32 900)
missing_gdp_pc = markets["Доход на душу, долл."].isna()
markets.loc[missing_gdp_pc & markets["ISO3 импортера"].eq("TWN"), "Доход на душу, долл."] = 32900.0
markets = markets.dropna(subset=["Доход на душу, долл."]).copy()
markets["Доход на душу, тыс. долл."] = markets["Доход на душу, долл."] / 1e3
X_cluster = StandardScaler().fit_transform(markets[CLUSTER_FEATURES])
wcss_scores, silhouette_scores = [], []
labels_by_k = {}
for k in range(2, 7):
    km = KMeans(n_clusters=k, n_init=30, random_state=42).fit(X_cluster)
    wcss_scores.append(km.inertia_)
    silhouette_scores.append(silhouette_score(X_cluster, km.labels_))
    labels_by_k[k] = km.labels_ + 1

k = 3
markets["Кластер"] = labels_by_k[k]
# Переупорядочим номера кластеров: 1 — крупные развитые рынки, 2 — аномалия малой базы, 3 — растущие средние рынки
ari_23 = adjusted_rand_score(labels_by_k[2], labels_by_k[3])
ari_34 = adjusted_rand_score(labels_by_k[3], labels_by_k[4])
save_table(pd.DataFrame({"k": range(2, 7), "WCSS": wcss_scores, "Силуэт": silhouette_scores}), "05_cluster_diagnostics")
save_table(markets, "06_market_clusters")

cluster_profile = (
    markets.groupby("Кластер")
    .agg(
        Стран=("Кластер", "size"),
        **{
            "Средний импорт 2022, млн долл.": ("Импорт 2022, млн долл.", "mean"),
            "Медианный рост, % в год": ("Рост импорта, % в год", "median"),
            "Средний доход на душу, тыс. долл.": ("Доход на душу, тыс. долл.", "mean"),
        },
    )
    .reset_index()
)
cluster_profile["Доля импорта группы, %"] = (
    100 * markets.groupby("Кластер")["Импорт 2022, млн долл."].sum().values / markets["Импорт 2022, млн долл."].sum()
)
save_table(cluster_profile, "07_cluster_profile")
print(f"Кластеризация: k=3, силуэт={silhouette_score(X_cluster, labels_by_k[3]):.4f}, ARI(k=2 vs k=3)={ari_23:.3f}, ARI(k=3 vs k=4)={ari_34:.3f}")
display(cluster_profile.round(2))

fig, ax = plt.subplots(figsize=(6.4, 3.1))
palette = {1: ACCENT, 2: DANGER, 3: "#64748B"}
for cl, group in markets.groupby("Кластер"):
    ax.scatter(group["Рост импорта, % в год"], group["Импорт 2022, млн долл."], s=55, color=palette.get(cl, MUTED), label=f"Кластер {cl} ({len(group)} стран)", alpha=0.9, edgecolor="white")
annotate_iso = {"USA", "DEU", "JPN", "NGA", "KOR", "POL", "IRL", "CHN"}
for _, row in markets.iterrows():
    if row["ISO3 импортера"] in annotate_iso:
        ax.annotate(row["Импортер"], (row["Рост импорта, % в год"], row["Импорт 2022, млн долл."]),
                    textcoords="offset points", xytext=(5, 4), fontsize=10)
ax.set_yscale("log")
ax.axvline(0, color=LIGHT, lw=0.8)
ax.set_xlabel("Рост импорта в 2018–2022, % в год")
ax.set_ylabel("Импорт в 2022 году, млн долл.")
ax.set_ylim(top=ax.get_ylim()[1] * 2.6)
ax.set_title("Импортные рынки по росту и объёму закупок", pad=16)
ax.legend(frameon=False, fontsize=12, loc="upper right")
fig.savefig(FIGURES_DIR / "clusters_scatter.png")
plt.close(fig)

# %% [markdown]
# ## 3. Гравитационная модель мировой торговли
#
# Оцениваем уравнение $\ln T_{ijt} = \alpha + \beta_1 \ln GDP_{it} + \beta_2 \ln GDP_{jt} + \beta_3 \ln d_{ij} + u_{ijt}$ на 2018–2022 годах и проверяем на 2023–2024 годах. Сравниваем базовую модель с постоянными прогнозами по среднему и медиане, а затем проверяем расширения с доходом на душу и индикаторами кластеров.

# %%
gdp_wdi, _ = load_wdi_panel("NY.GDP.MKTP.CD", "ВВП экспортера, долл.", 2018, 2024)
gdp_imp_wdi, _ = load_wdi_panel("NY.GDP.MKTP.CD", "ВВП импортера, долл.", 2018, 2024)
gdp_pc_all, _ = load_wdi_panel("NY.GDP.PCAP.CD", "Доход импортера, долл.", 2018, 2024)
coords, _ = load_country_coordinates()

panel = (
    world.loc[world["Поток, долл."] > 0]
    .merge(gdp_wdi, left_on=["ISO3 экспортера", "Year"], right_on=["ISO3", "Year"], how="inner")
    .drop(columns=["ISO3"])
    .merge(gdp_imp_wdi, left_on=["ISO3 импортера", "Year"], right_on=["ISO3", "Year"], how="inner")
    .drop(columns=["ISO3"])
    .merge(gdp_pc_all, left_on=["ISO3 импортера", "Year"], right_on=["ISO3", "Year"], how="left")
    .drop(columns=["ISO3"])
    .merge(coords[["ISO3", "Широта", "Долгота"]].rename(columns={"Широта": "Широта экспортера", "Долгота": "Долгота экспортера"}),
           left_on="ISO3 экспортера", right_on="ISO3", how="inner")
    .drop(columns=["ISO3"])
    .merge(coords[["ISO3", "Широта", "Долгота"]].rename(columns={"Широта": "Широта импортера", "Долгота": "Долгота импортера"}),
           left_on="ISO3 импортера", right_on="ISO3", how="inner")
    .drop(columns=["ISO3"])
)

R_EARTH = 6371.0088
lat1, lon1 = np.radians(panel["Широта экспортера"]), np.radians(panel["Долгота экспортера"])
lat2, lon2 = np.radians(panel["Широта импортера"]), np.radians(panel["Долгота импортера"])
dlat, dlon = lat2 - lat1, lon2 - lon1
a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
panel["Расстояние, км"] = 2 * R_EARTH * np.arcsin(np.sqrt(np.clip(a, 0, 1)))

n_before_clean = len(panel)
panel = panel.dropna(subset=["Поток, долл.", "ВВП экспортера, долл.", "ВВП импортера, долл.", "Расстояние, км"])
panel = panel.loc[panel["Расстояние, км"] > 0].copy()
print(f"Гравитационная панель: {n_before_clean:,} потоков до очистки координат/нулевых расстояний, {len(panel):,} после")

for src, dst in [("Поток, долл.", "ln_trade"), ("ВВП экспортера, долл.", "ln_gdp_exp"),
                 ("ВВП импортера, долл.", "ln_gdp_imp"), ("Расстояние, км", "ln_dist")]:
    panel[dst] = np.log(panel[src])

train = panel.loc[panel["Year"] < 2023].copy()
test = panel.loc[panel["Year"] >= 2023].copy()
BASE_X = ["ln_gdp_exp", "ln_gdp_imp", "ln_dist"]

gravity = LinearRegression().fit(train[BASE_X], train["ln_trade"])
X_train = np.column_stack([np.ones(len(train)), train[BASE_X].to_numpy()])
resid = train["ln_trade"].to_numpy() - gravity.predict(train[BASE_X])
s2 = float((resid @ resid) / (len(train) - X_train.shape[1]))
cov_gravity = s2 * np.linalg.inv(X_train.T @ X_train)
se_gravity = np.sqrt(np.diag(cov_gravity))
coef_gravity = pd.DataFrame({
    "Переменная": ["Константа"] + BASE_X,
    "Коэффициент": [gravity.intercept_] + list(gravity.coef_),
    "Стандартная ошибка": se_gravity,
})
save_table(coef_gravity, "08_gravity_coefficients")
print(f"Мировая панель: обучение N={len(train):,}, тест N={len(test):,}")
display(coef_gravity.round(4))

# Прогнозы на тесте: среднее и медиана уровней обучающей выборки, гравитационная модель
mean_pred = train["Поток, долл."].mean()
median_pred = train["Поток, долл."].median()
test = test.copy()
test["Прогноз: среднее"] = mean_pred
test["Прогноз: медиана"] = median_pred
test["Прогноз: гравитационная"] = np.exp(gravity.predict(test[BASE_X]))


def forecast_metrics(df: pd.DataFrame, actual_col: str, pred_cols: dict[str, str]) -> pd.DataFrame:
    rows = []
    for label, col in pred_cols.items():
        actual, pred = df[actual_col], df[col]
        rows.append({
            "Модель": label,
            "MAE, млн долл.": mean_absolute_error(actual, pred) / 1e6,
            "RMSE, млн долл.": math.sqrt(mean_squared_error(actual, pred)) / 1e6,
            "R2 в уровнях": r2_score(actual, pred),
            "R2 в логарифмах": r2_score(np.log(actual), np.log(pred)),
        })
    return pd.DataFrame(rows)


gravity_benchmark = forecast_metrics(test, "Поток, долл.", {
    "Среднее обучения": "Прогноз: среднее",
    "Медиана обучения": "Прогноз: медиана",
    "Гравитационная модель": "Прогноз: гравитационная",
})
save_table(gravity_benchmark, "09_gravity_test_metrics")
display(gravity_benchmark.round(4))

# Крупнейшие ошибки прогноза на тесте: показываем, почему R2 в уровнях около нуля
test["Ошибка, млн долл."] = (test["Поток, долл."] - test["Прогноз: гравитационная"]) / 1e6
largest_errors = (
    test.assign(abs_err=lambda d: d["Ошибка, млн долл."].abs())
    .nlargest(8, "abs_err")[["Year", "Экспортер", "Импортер", "Поток, долл.", "Прогноз: гравитационная", "Ошибка, млн долл."]]
    .rename(columns={"Поток, долл.": "Факт, млн долл.", "Прогноз: гравитационная": "Прогноз, млн долл."})
)
largest_errors["Факт, млн долл."] /= 1e6
largest_errors["Прогноз, млн долл."] /= 1e6
save_table(largest_errors, "10_gravity_largest_errors")
display(largest_errors.round(2))

# Расширения на общей подвыборке 30 кластеризованных импортёров (2018–2024)
top30_iso = markets["ISO3 импортера"].unique()
sub = panel.loc[panel["ISO3 импортера"].isin(top30_iso)].merge(markets[["ISO3 импортера", "Кластер"]], on="ISO3 импортера")
sub["ln_gdp_pc_imp"] = np.log(sub["Доход импортера, долл."])
cl_dummies = pd.get_dummies(sub["Кластер"], prefix="cluster", drop_first=True, dtype=float)
sub = pd.concat([sub, cl_dummies], axis=1)
sub_train, sub_test = sub.loc[sub["Year"] < 2023], sub.loc[sub["Year"] >= 2023]

ext_rows = []
for name, cols in [
    ("Базовая", BASE_X),
    ("С доходом на душу", BASE_X + ["ln_gdp_pc_imp"]),
    ("С индикаторами кластеров", BASE_X + list(cl_dummies.columns)),
]:
    m = LinearRegression().fit(sub_train[cols], sub_train["ln_trade"])
    pred_log = m.predict(sub_test[cols])
    pred_lvl = np.exp(pred_log)
    ext_rows.append({
        "Спецификация": name,
        "MAE, млн долл.": mean_absolute_error(sub_test["Поток, долл."], pred_lvl) / 1e6,
        "RMSE, млн долл.": math.sqrt(mean_squared_error(sub_test["Поток, долл."], pred_lvl)) / 1e6,
        "R2 в логарифмах": r2_score(sub_test["ln_trade"], pred_log),
    })
extensions_table = pd.DataFrame(ext_rows)
save_table(extensions_table, "11_gravity_extensions")
display(extensions_table.round(6))

# Рисунок 5: факт против прогноза для российских поставок на тестовых годах
rus_test = test.loc[test["ISO3 экспортера"] == "RUS"].copy()
rus_test["Прогноз, млн долл."] = rus_test["Прогноз: гравитационная"] / 1e6
rus_test["Факт, млн долл."] = rus_test["Поток, долл."] / 1e6
save_table(rus_test[["Year", "Импортер", "Факт, млн долл.", "Прогноз, млн долл."]], "12_russia_test_predictions")

fig, ax = plt.subplots(figsize=(7.2, 3.5))
plot_err = (
    test.loc[(test["ISO3 экспортера"] == "RUS") | (test["ISO3 импортера"].isin(["USA", "DEU", "CHN", "JPN"]))]
    .groupby(["Экспортер", "Импортер"], as_index=False)
    .agg(**{"Факт, млн долл.": ("Поток, долл.", lambda s: s.sum() / 1e6),
            "Прогноз, млн долл.": ("Прогноз: гравитационная", lambda s: s.sum() / 1e6)})
)
ax.scatter(plot_err["Прогноз, млн долл."], plot_err["Факт, млн долл."], s=45, color=ACCENT, alpha=0.85)
for _, row in plot_err.iterrows():
    if row["Экспортер"] == "Россия" or row["Прогноз, млн долл."] > 100:
        label = f"{row['Экспортер']} → {row['Импортер']}"
        ax.annotate(label, (row["Прогноз, млн долл."], row["Факт, млн долл."]),
                    textcoords="offset points", xytext=(4, 4), fontsize=7.5)
lims = [0.01, 2600]
ax.plot(lims, lims, ls="--", color=MUTED, lw=1, label="Идеальное совпадение (факт = прогноз)")
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlim(lims)
ax.set_ylim(lims)
ax.set_xlabel("Прогноз модели, млн долл. (сумма за 2023–2024)")
ax.set_ylabel("Фактические поставки, млн долл.")
ax.set_title("Гравитационная модель: крупнейшие потоки на тестовых годах 2023–2024", pad=16)
ax.legend(frameon=False, fontsize=8.5, loc="upper left")
fig.savefig(FIGURES_DIR / "gravity_actual_vs_predicted.png")
plt.close(fig)

# %% [markdown]
# ## 4. Российская панель: pooled OLS, FE и RE
#
# Для импортёров из России оцениваем три спецификации на одной и той же сбалансированной по составу странах панели:
# $$\ln X_{it} = \beta_0 + \beta_1 \ln GDP_{it} + \beta_2 \ln Pop_{it} + \beta_3 ER_{it} + u_{it}.$$
# Постоянный признак — сухопутная граница с Россией (14 стран, включая границы Калининградской области и КНДР). В FE он поглощается страновыми эффектами, в RE оценивается совместно с годовыми индикаторами.

# %%
pop_wdi, _ = load_wdi_panel("SP.POP.TOTL", "Население", 2018, 2024)
er_wdi, _ = load_wdi_panel("PA.NUS.FCRF", "Обменный курс", 2018, 2024)

rus_panel = (
    world.loc[(world["ISO3 экспортера"] == "RUS") & (world["Поток, долл."] > 0)]
    .rename(columns={"Поток, долл.": "Exports"})
    .merge(gdp_imp_wdi.rename(columns={"ВВП импортера, долл.": "GDP"}), left_on=["ISO3 импортера", "Year"], right_on=["ISO3", "Year"], how="inner")
    .drop(columns=["ISO3"])
    .merge(pop_wdi, left_on=["ISO3 импортера", "Year"], right_on=["ISO3", "Year"], how="inner")
    .drop(columns=["ISO3"])
    .merge(er_wdi, left_on=["ISO3 импортера", "Year"], right_on=["ISO3", "Year"], how="inner")
    .drop(columns=["ISO3"])
)
# Исключаем одногодичных импортёров: они не дают внутристрановой вариации для FE
counts = rus_panel.groupby("ISO3 импортера")["Year"].transform("count")
rus_panel = rus_panel.loc[counts >= 2].copy()
rus_panel["ln_Exports"] = np.log(rus_panel["Exports"])
rus_panel["ln_GDP"] = np.log(rus_panel["GDP"])
rus_panel["ln_Pop"] = np.log(rus_panel["Население"])
rus_panel["ER"] = rus_panel["Обменный курс"]
rus_panel = rus_panel.set_index(["ISO3 импортера", "Year"]).sort_index()

X_COLS = ["ln_GDP", "ln_Pop", "ER"]
y = rus_panel["ln_Exports"]
X = sm.add_constant(rus_panel[X_COLS])

pooled = sm.OLS(y, X).fit(cov_type="HC1")

fe_model = PanelOLS(y, X, entity_effects=True, time_effects=True)
fe = fe_model.fit(cov_type="clustered", cluster_entity=True)

neighbors = {"NOR", "FIN", "EST", "LVA", "LTU", "POL", "BLR", "UKR", "GEO", "AZE", "KAZ", "CHN", "MNG", "PRK"}
rus_panel["Border"] = rus_panel.index.get_level_values("ISO3 импортера").isin(neighbors).astype(int)
year_dummies = pd.get_dummies(rus_panel.index.get_level_values("Year"), prefix="year", drop_first=True, dtype=float)
year_dummies.index = rus_panel.index
Z_re = X.assign(Border=rus_panel["Border"]).join(year_dummies)
re_model = RandomEffects(y, Z_re)
re = re_model.fit(cov_type="clustered", cluster_entity=True)

# Тест Хаусмана по общим наклонным коэффициентам на классических (нескорректированных) ковариациях
fe_classic = fe_model.fit(cov_type="unadjusted")
re_classic = re_model.fit(cov_type="unadjusted")
diff = (fe_classic.params[X_COLS] - re_classic.params[X_COLS]).to_numpy()
vcov = (fe_classic.cov.loc[X_COLS, X_COLS] - re_classic.cov.loc[X_COLS, X_COLS]).to_numpy()
vcov = (vcov + vcov.T) / 2
scale = np.sqrt(np.maximum(np.abs(np.diag(vcov)), np.finfo(float).tiny))
vcov_scaled, diff_scaled = vcov / np.outer(scale, scale), diff / scale
eigvals = np.linalg.eigvalsh(vcov_scaled)
hausman_ok = bool(eigvals.min() > 1e-10)
hausman_h = float(diff_scaled @ np.linalg.solve(vcov_scaled, diff_scaled)) if hausman_ok else np.nan
hausman_p = float(stats.chi2.sf(hausman_h, len(X_COLS))) if hausman_ok else np.nan

# Тест Мундлака: средние по стране регрессоры в модели RE со скорректированными ошибками
means = rus_panel[X_COLS].groupby(level="ISO3 импортера").transform("mean").add_prefix("mean_")
cre = RandomEffects(y, Z_re.join(means)).fit(cov_type="clustered", cluster_entity=True)
restrictions = np.zeros((len(X_COLS), len(cre.params)))
for j, col in enumerate(means.columns):
    restrictions[j, cre.params.index.get_loc(col)] = 1
mundlak = cre.wald_test(restriction=restrictions)

print(f"Панель РФ: {rus_panel.index.get_level_values('ISO3 импортера').nunique()} стран, "
      f"{rus_panel.index.get_level_values('Year').nunique()} лет, N={len(rus_panel)}")
print(f"Тест Хаусмана: H = {hausman_h:.4f}, df = {len(X_COLS)}, p = {hausman_p:.5f}")
print(f"Тест Мундлака: chi2 = {mundlak.stat:.4f}, df = {mundlak.df}, p = {mundlak.pval:.5f}")

# Сравнительная таблица коэффициентов с робастными/кластерными ошибками
def model_block(res, cols, prefix):
    return pd.DataFrame({
        "Модель": prefix,
        "Переменная": cols,
        "Коэффициент": res.params[cols].values,
        "Станд. ошибка": res.std_errors[cols].values if hasattr(res, "std_errors") else res.bse[cols].values,
        "p-значение": res.pvalues[cols].values,
    })

panel_coefs = pd.concat([
    model_block(pooled, ["const"] + X_COLS, "Pooled OLS (HC1)"),
    model_block(fe, X_COLS, "FE (страны и годы, кластерные SE)"),
    model_block(re, ["const"] + X_COLS + ["Border"], "RE (кластерные SE)"),
], ignore_index=True)
save_table(panel_coefs, "13_panel_coefficients")
save_table(pd.DataFrame([
    {"Проверка": "Тест Хаусмана (FE против RE)", "Статистика": hausman_h, "df": len(X_COLS), "p-значение": hausman_p},
    {"Проверка": "Тест Мундлака (кластерные SE)", "Статистика": float(mundlak.stat), "df": int(mundlak.df), "p-значение": float(mundlak.pval)},
]), "14_hausman_mundlak")
display(panel_coefs.round(5))

# In-sample качество подгонки: включаем оценённые эффекты FE и RE
log_fitted = {
    "Pooled OLS": pooled.fittedvalues,
    "FE": fe.fitted_values.iloc[:, 0] + fe.estimated_effects.iloc[:, 0],
    "RE": re.fitted_values.iloc[:, 0] + re.estimated_effects.iloc[:, 0],
}
fit_rows = []
for name, fitted in log_fitted.items():
    e_usd = np.exp(fitted) - rus_panel["Exports"]
    e_log = fitted - y
    fit_rows.append({
        "Модель": name,
        "N": len(e_usd),
        "MAE, долл.": e_usd.abs().mean(),
        "RMSE, долл.": math.sqrt((e_usd ** 2).mean()),
        "MAE, логарифм": e_log.abs().mean(),
        "RMSE, логарифм": math.sqrt((e_log ** 2).mean()),
    })
panel_fit_table = pd.DataFrame(fit_rows)
save_table(panel_fit_table, "15_panel_insample_fit")
display(panel_fit_table.round(2))

# %% [markdown]
# ### Модельные разрывы $G_{it} = \hat y_{it} - y_{it}$ в 2024 году
#
# Разрыв считаем в денежном выражении: $\Delta_{i} = \exp(\hat{\ln X}_{i,2024}) - X_{i,2024}$. Это отклонение фактической поставки от оценки модели при наблюдаемых макропоказателях, а **не прогноз дополнительных продаж**.

# %%
fitted_2024_log = log_fitted["FE"].loc[(slice(None), 2024)].rename("ln_fitted")
gap_2024 = rus_panel.loc[(slice(None), 2024), ["Exports"]].join(fitted_2024_log)
gap_2024["Прогноз FE, долл."] = np.exp(gap_2024["ln_fitted"])
gap_2024["Факт, долл."] = gap_2024["Exports"]
gap_2024["Разрыв, долл."] = gap_2024["Прогноз FE, долл."] - gap_2024["Факт, долл."]
gap_2024["Разрыв, % прогноза"] = 100 * gap_2024["Разрыв, долл."] / gap_2024["Прогноз FE, долл."]
gap_2024 = gap_2024.reset_index().merge(
    world[["ISO3 импортера", "Импортер"]].drop_duplicates("ISO3 импортера"), on="ISO3 импортера", how="left"
)
top10_gaps = gap_2024.nlargest(10, "Разрыв, долл.")[
    ["Импортер", "ISO3 импортера", "Факт, долл.", "Прогноз FE, долл.", "Разрыв, долл.", "Разрыв, % прогноза"]
]
save_table(top10_gaps, "16_top10_fe_gaps")
display(top10_gaps.round(0))

fig, ax = plt.subplots(figsize=(6.4, 2.9))
top10_plot = top10_gaps.head(10).iloc[::-1]
ax.barh(top10_plot["Импортер"], top10_plot["Разрыв, долл."] / 1e3, color=[ACCENT if i < 3 else LIGHT for i in range(10)][::-1], height=0.62)
for i, (_, row) in enumerate(top10_plot.iterrows()):
    ax.text(row["Разрыв, долл."] / 1e3 + 3, i, f"${row['Разрыв, долл.']:,.0f}".replace(",", " "), va="center", fontsize=12)
ax.set_xlabel("Положительный разрыв (оценка FE минус факт), тыс. долл.")
ax.set_xlim(0, 265)
ax.set_ylim(-0.6, 10.2)
ax.set_title("Топ-10 разрывов между оценкой FE и фактом, 2024", pad=16)
fig.savefig(FIGURES_DIR / "panel_top10_gaps.png")
plt.close(fig)

# %% [markdown]
# ## 5. Сравнение условий доступа: Узбекистан и Польша (ДЗ 11–12)
#
# По рейтингу FE для углублённого сравнения выбраны **Узбекистан** (1-е место по денежному разрыву: 553,9 тыс. факт против 780,5 тыс. оценки FE) и **Польша** (3-е место: 381,5 тыс. факт против 443,2 тыс. оценки FE).
#
# Проверенные тарифы на 24.11.2026:
# - **Узбекистан** (ТН ВЭД ЕАЭС 0409000000): общий тариф ПП-3818 — 10%, однако для российского происхождения действует освобождение в рамках СНГ ЗСТ (статья 300 Таможенного кодекса Узбекистана и Приложение 1.I.2 Протокола от 18.04.2013). Требуется ветеринарный допуск.
# - **Польша / ЕС** (CN 0409 00 00): базовая ставка ЕС 17,3% плюс дополнительная пошлина 50 п. п. для российского происхождения (регламент (ЕС) 2025/1227, действует с 20.07.2025), итого **67,3%** адвалорной ставки; пониженные квоты исключены. Требуются допуск предприятия к выгрузке в ЕС, ветеринарный сертификат HON, пограничный контроль и мониторинг SENT.
#
# Формула удельной стоимости доступа:
# $$C_{access} = \frac{F + n B}{q} + v + \frac{T}{q},$$
# где $F$ — фиксированные расходы за год, $B$ — расходы на партию, $v$ — нетарифные расходы на единицу, $T$ — тарифные платежи за год. Нетарифные компоненты ниже заданы **условно** (для демонстрации структуры расходов), а тарифы — по проверенным ставкам.

# %%
access_params = pd.DataFrame([
    # country, F_fixed_usd (подготовка документов, допуск, аудит), B_batch_usd (испытания партии, сертификация, контроль),
    # v_var_usd_per_kg (дополнительные требования на кг), tariff_rate (проверенная ставка)
    ("Узбекистан", 2500.0, 400.0, 0.10, 0.0),
    ("Польша", 8000.0, 1500.0, 0.25, 0.673),
], columns=["Рынок", "F_фиксированные_долл", "B_партия_долл", "v_на_кг_долл", "Тарифная_ставка"])
access_params["Примечание"] = "Тариф проверен на 24.11.2026; нетарифные F, B, v заданы условно для сравнения масштаба"
save_table(access_params, "17_access_parameters")

scenarios = pd.DataFrame([
    ("Малая партия: 1 т, 1 партия/год", 1000, 1),
    ("Средняя партия: 5 т, 2 партии/год", 5000, 2),
    ("Крупная партия: 20 т, 4 партии/год", 20000, 4),
], columns=["Сценарий", "q_кг", "n_партий"])
price_per_kg = 3.0  # условная таможенная стоимость $3/кг (3 000 долл./т) для расчёта адвалорной пошлины

rows = []
for _, market_row in access_params.iterrows():
    for _, sc in scenarios.iterrows():
        F, B, v, t = (market_row["F_фиксированные_долл"], market_row["B_партия_долл"],
                      market_row["v_на_кг_долл"], market_row["Тарифная_ставка"])
        q, n = sc["q_кг"], sc["n_партий"]
        goods_value = q * price_per_kg
        duty_total = goods_value * t
        fixed_per_kg = F / q
        batch_per_kg = n * B / q
        tariff_per_kg = duty_total / q
        c_access = fixed_per_kg + batch_per_kg + v + tariff_per_kg
        rows.append({
            "Рынок": market_row["Рынок"],
            "Сценарий": sc["Сценарий"],
            "Объём, кг": q,
            "Партий в год": n,
            "F/q, долл./кг": fixed_per_kg,
            "nB/q, долл./кг": batch_per_kg,
            "v, долл./кг": v,
            "T/q, долл./кг": tariff_per_kg,
            "C_access, долл./кг": c_access,
            "AVE, % стоимости": 100 * c_access / price_per_kg,
        })
access_results = pd.DataFrame(rows)
save_table(access_results, "18_access_cost_comparison")
display(access_results.round(3))

# Рисунок 7: состав удельных расходов на 1 кг в малой и крупной партии
fig, ax = plt.subplots(figsize=(6.4, 2.9))
plot_sub = access_results.loc[access_results["Сценарий"].isin([
    "Малая партия: 1 т, 1 партия/год", "Крупная партия: 20 т, 4 партии/год"
])].copy()
x_labels = [f"{r['Рынок']}\n{'1 т, 1 партия' if r['Объём, кг'] == 1000 else '20 т, 4 партии'}" for _, r in plot_sub.iterrows()]
x_pos = np.arange(len(plot_sub))
bottom = np.zeros(len(plot_sub))
for col, label, color in [
    ("F/q, долл./кг", "Фиксированные F/q", ACCENT),
    ("nB/q, долл./кг", "Партийные nB/q", "#64748B"),
    ("v, долл./кг", "Переменные v", LIGHT),
    ("T/q, долл./кг", "Тариф T/q", DANGER),
]:
    vals = plot_sub[col].values
    ax.bar(x_pos, vals, bottom=bottom, label=label, color=color, width=0.55)
    bottom += vals
for x, total, ave in zip(x_pos, bottom, plot_sub["AVE, % стоимости"]):
    ax.text(x, total + 0.35, f"${total:.2f}/кг\n(AVE {ave:.1f}%)", ha="center", fontsize=12, fontweight="bold")
ax.set_xticks(x_pos)
ax.set_xticklabels(x_labels)
ax.set_ylabel("Удельные расходы доступа,\nдолл./кг мёда")
ax.set_ylim(0, max(bottom) * 1.42)
ax.set_title("Удельная стоимость доступа при разном объёме поставки", pad=16)
ax.legend(frameon=False, fontsize=12, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.17))
fig.savefig(FIGURES_DIR / "access_cost_comparison.png")
plt.close(fig)

# Порог чувствительности: при каком годовом объёме C_access Польши сравняется с Узбекистаном
# F_PL/q + n_PL*B_PL/q + v_PL + 2.019 <= F_UZ/q + n_UZ*B_UZ/q + v_UZ
# Даже при нулевых нетарифных расходах Польши только тариф 67,3% добавляет $2,019/кг при $3/кг.
sensitivity_rows = []
for tariff_uz_scenario in [0.0, 0.10]:
    for q in [1000, 5000, 10000, 20000, 50000, 100000]:
        c_uz = (2500 / q + 400 / q + 0.10) + 3.0 * tariff_uz_scenario
        c_pl = (8000 / q + 4 * 1500 / q + 0.25) + 3.0 * 0.673
        sensitivity_rows.append({
            "Годовой объём Узбекистана, кг": q,
            "Ставка Узбекистана": tariff_uz_scenario,
            "C_access Узбекистан, долл./кг": c_uz,
            "C_access Польша (20 т), долл./кг": c_pl,
            "Разница Польша - Узбекистан, долл./кг": c_pl - c_uz,
        })
sensitivity_table = pd.DataFrame(sensitivity_rows)
save_table(sensitivity_table, "19_access_sensitivity")

# Динамика доли российского мёда в импорте Узбекистана и Польши (2018–2024)
share_rows = []
for iso, name in [("UZB", "Узбекистан"), ("POL", "Польша")]:
    sub = world.loc[world["ISO3 импортера"] == iso]
    imp = sub.groupby("Year")["Поток, долл."].sum()
    rus = sub.loc[sub["ISO3 экспортера"] == "RUS"].groupby("Year")["Поток, долл."].sum()
    for year in YEARS:
        imp_val = float(imp.get(year, 0.0))
        rus_val = float(rus.get(year, 0.0))
        share_rows.append({
            "Рынок": name, "Год": year,
            "Импорт рынка, долл.": imp_val,
            "Поставки из РФ, долл.": rus_val,
            "Доля РФ, %": 100 * rus_val / imp_val if imp_val > 0 else np.nan,
        })
market_shares = pd.DataFrame(share_rows)
save_table(market_shares, "20_market_shares")


# %% [markdown]
# ## 6. Выгрузка журнала источников
#
# Сохраняем прямые ссылки на все использованные ответы API и дату обращения для приложения к статье.

# %%
sources_df = pd.DataFrame(source_log).drop_duplicates(subset=["URL"])
save_table(sources_df, "00_api_sources")
print(f"Готово: {len(list(TABLES_DIR.glob('*.csv')))} таблиц CSV и графики в {FIGURES_DIR.relative_to(ROOT)}")
