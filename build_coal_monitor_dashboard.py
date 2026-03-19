#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

VENDOR_DIR = Path(__file__).with_name(".vendor")
if VENDOR_DIR.exists():
    sys.path.insert(0, str(VENDOR_DIR))

from PIL import Image, ImageFilter, ImageOps

BASE_URL = "https://www.ccera.com.cn"
WORKDIR = Path(__file__).resolve().parent
CACHE_DIR = WORKDIR / ".coal_monitor" / "cache"
OUTPUT_JSON = WORKDIR / "coal-monitor-data.json"
OUTPUT_JS = WORKDIR / "coal-monitor-data.js"

LISTING_ROOTS = {
    2026: "/web/177/list.html",
    2025: "/web/172/list.html",
}


@dataclass(frozen=True)
class RowSpec:
    category_id: str
    category_name: str
    key: str
    name: str
    unit: str
    group: str


ROW_SPECS: list[RowSpec] = [
    RowSpec("coal_price", "煤炭价格", "bspi_5500k", "BSPI 5500K", "点", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cci_5500k", "CCI 5500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cci_5000k", "CCI 5000K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cci_4500k", "CCI 4500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cctd_5500k", "CCTD 5500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cctd_5000k", "CCTD 5000K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "cctd_4500k", "CCTD 4500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ceci_5500k", "CECI 5500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ceci_5000k", "CECI 5000K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ceci_4500k", "CECI 4500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ordos_pit_5500k", "内蒙古鄂尔多斯混煤坑口价 5500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ordos_pit_5000k", "内蒙古鄂尔多斯混煤坑口价 5000K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ordos_truck_5500k", "内蒙古鄂尔多斯混煤车板价 5500K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ordos_truck_5000k", "内蒙古鄂尔多斯混煤车板价 5000K", "元/吨", "煤炭价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_contract", "中价·新华焦煤价格指数(CCP) 长协指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_spot", "中价·新华焦煤价格指数(CCP) 现货指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_auction", "中价·新华焦煤价格指数(CCP) 竞价指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_shanxi_composite", "中价·新华山西焦煤价格指数 综合指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_shanxi_contract", "中价·新华山西焦煤价格指数 长协指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_shanxi_spot", "中价·新华山西焦煤价格指数 现货指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "ccp_shanxi_auction", "中价·新华山西焦煤价格指数 竞价指数", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "tunlan_contract_rail", "屯兰焦精煤(12-5) 长协(铁路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "tunlan_spot_rail", "屯兰焦精煤(12-5) 现货(铁路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "tunlan_auction_rail", "屯兰焦精煤(12-5) 竞价(铁路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "malan_spot_rail", "马兰肥精煤(12-5) 现货(铁路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "malan_auction_rail", "马兰肥精煤(12-5) 竞价(铁路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "shuangliu_spot_road", "双柳肥精煤(12-3) 现货(公路)", "元/吨", "焦煤价格"),
    RowSpec("coal_price", "煤炭价格", "shuangliu_auction_road", "双柳肥精煤(12-3) 竞价(公路)", "元/吨", "焦煤价格"),
    RowSpec("port_inventory", "环渤海港口库存", "qinhuangdao_port", "秦皇岛港", "万吨", "港口库存"),
    RowSpec("port_inventory", "环渤海港口库存", "caofeidian_port", "曹妃甸港", "万吨", "港口库存"),
    RowSpec("port_inventory", "环渤海港口库存", "jingtang_port", "京唐港", "万吨", "港口库存"),
    RowSpec("port_inventory", "环渤海港口库存", "huanghua_port", "黄骅港", "万吨", "港口库存"),
    RowSpec("port_inventory", "环渤海港口库存", "bohai_total_port", "合计", "万吨", "港口库存"),
    RowSpec("domestic_shipping", "国内海运费", "coastal_freight_index", "中国沿海煤炭运价指数", "点", "海运费"),
    RowSpec("domestic_shipping", "国内海运费", "qh_gz_route", "秦皇岛-广州(5-6万DWT)", "元/吨", "海运费"),
    RowSpec("domestic_shipping", "国内海运费", "qh_zjg_route", "秦皇岛-张家港(2-3万DWT)", "元/吨", "海运费"),
    RowSpec("domestic_shipping", "国内海运费", "qh_nj_route", "秦皇岛-南京(3-4万DWT)", "元/吨", "海运费"),
    RowSpec("domestic_shipping", "国内海运费", "qh_sh_route", "秦皇岛-上海(4-5万DWT)", "元/吨", "海运费"),
    RowSpec("international_coal", "国际煤价", "ara_6000k", "ARA港6000K", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "richards_bay_6000k", "理查德港6000K", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "newcastle_6000k", "纽卡斯尔6000K", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "australia_5500k", "澳洲煤5500K", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "indonesia_3800k", "印尼煤3800K", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "fengjing_fob", "峰景煤FOB价格", "美元/吨", "国际煤价"),
    RowSpec("international_coal", "国际煤价", "fengjing_cfr_china", "峰景煤中国CFR价格", "美元/吨", "国际煤价"),
    RowSpec("steel_market", "国内钢材市场", "steel_composite_index", "钢材综合指数", "点", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "steel_long_index", "长材指数", "点", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "steel_plate_index", "板材指数", "点", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "rebar_hb400", "螺纹钢(三级) HB400", "元/吨", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "plate_q235", "中厚板 Q235", "元/吨", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "hot_rolled_q235", "热轧卷板 Q235", "元/吨", "钢材市场"),
    RowSpec("steel_market", "国内钢材市场", "cold_rolled_spcc", "冷轧薄板 SPCC", "元/吨", "钢材市场"),
    RowSpec("building_material", "国内建材市场", "cement_price_index", "水泥价格指数", "点", "建材市场"),
    RowSpec("building_material", "国内建材市场", "concrete_price_index", "混凝土价格指数", "点", "建材市场"),
    RowSpec("building_material", "国内建材市场", "cement_clinker_utilization", "水泥熟料产能利用率", "%", "建材市场"),
]

SECTION_COUNTS: dict[str, int] = {
    "coal_price": 28,
    "port_inventory": 5,
    "domestic_shipping": 5,
    "international_coal": 7,
    "steel_market": 7,
    "building_material": 3,
}

SECTION_TITLES = {
    "port_inventory": ("环渤海港口库存变化情况", "环渤海港口库存"),
    "domestic_shipping": ("国内海运费变化情况", "沿海煤炭运价"),
    "international_coal": ("国际煤炭价格变化情况", "国际煤"),
    "steel_market": ("国内钢材市场价格变化情况", "钢材市场"),
    "building_material": ("国内建材市场变化情况", "建材市场"),
}

SECTION_ORDER = [
    "coal_price",
    "port_inventory",
    "domestic_shipping",
    "international_coal",
    "steel_market",
    "building_material",
]

ROW_ALIASES: dict[str, list[str]] = {
    "qinhuangdao_port": ["秦皇岛"],
    "caofeidian_port": ["曹妃甸"],
    "jingtang_port": ["京唐港", "京唐"],
    "huanghua_port": ["黄骅"],
    "bohai_total_port": ["合计"],
    "coastal_freight_index": ["运价指数"],
    "qh_gz_route": ["广州", "567dwt"],
    "qh_zjg_route": ["张家港", "2377", "23万"],
    "qh_nj_route": ["南京", "34770", "34万"],
    "qh_sh_route": ["上海", "45万"],
    "ara_6000k": ["ara"],
    "richards_bay_6000k": ["理查德"],
    "newcastle_6000k": ["纽卡"],
    "australia_5500k": ["澳洲"],
    "indonesia_3800k": ["印尼", "3800k"],
    "fengjing_fob": ["f08", "fob"],
    "fengjing_cfr_china": ["cfr"],
    "steel_composite_index": ["综合指数"],
    "steel_long_index": ["长材指数"],
    "steel_plate_index": ["板材指数"],
    "rebar_hb400": ["hb400", "he8400", "螺纹钢"],
    "plate_q235": ["中厚板", "q235", "0235"],
    "hot_rolled_q235": ["热轧", "卷板"],
    "cold_rolled_spcc": ["spcc", "冷轧"],
    "cement_price_index": ["水泥价格"],
    "concrete_price_index": ["混凝土"],
    "cement_clinker_utilization": ["利用率", "产能"],
}

CATEGORY_META = [
    {"id": "coal_price", "name": "煤炭价格", "description": "煤价指数与焦煤报价"},
    {"id": "port_inventory", "name": "环渤海港口库存", "description": "四港库存与合计"},
    {"id": "domestic_shipping", "name": "国内海运费", "description": "沿海运价指数与主要航线"},
    {"id": "international_coal", "name": "国际煤价", "description": "海外动力煤与峰景煤报价"},
    {"id": "steel_market", "name": "钢材市场", "description": "钢材指数与主要品种价格"},
    {"id": "building_material", "name": "建材市场", "description": "水泥、混凝土与熟料产能利用率"},
]


def fetch_text(url: str, cache_path: Path | None = None, refresh: bool = False) -> str:
    if cache_path and cache_path.exists() and not refresh:
        return cache_path.read_text(encoding="utf-8")
    result = subprocess.run(
        ["curl", "-L", "--max-time", "30", "-A", "Mozilla/5.0", url],
        capture_output=True,
        check=True,
    )
    text = result.stdout.decode("utf-8", errors="ignore")
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return text


def fetch_binary(url: str, cache_path: Path, refresh: bool = False) -> Path:
    if cache_path.exists() and not refresh:
        return cache_path
    result = subprocess.run(
        ["curl", "-L", "--max-time", "30", "-A", "Mozilla/5.0", url],
        capture_output=True,
        check=True,
    )
    content = result.stdout
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_bytes(content)
    return cache_path


def discover_page_urls(year: int, refresh: bool = False) -> list[str]:
    root_path = LISTING_ROOTS[year]
    first_url = f"{BASE_URL}{root_path}"
    list_cache = CACHE_DIR / "lists" / f"{year}-1.html"
    html = fetch_text(first_url, cache_path=list_cache, refresh=refresh)
    match = re.search(r"共(\d+)页", html)
    total_pages = int(match.group(1)) if match else 1
    urls = [first_url]
    if total_pages == 1:
        return urls
    prefix = root_path.rsplit(".", 1)[0]
    for page in range(2, total_pages + 1):
        urls.append(f"{BASE_URL}{prefix}_{page}.html")
    return urls


def parse_listing_page(html: str) -> list[dict[str, str]]:
    pattern = re.compile(
        r'<li><a target="_blank" href="(?P<href>/web/\d+/\d+/\d+\.html)">(?P<title>[^<]+)</a><span class="time">(?P<time>[^<]+)</span></li>'
    )
    results = []
    for match in pattern.finditer(html):
        results.append(
            {
                "article_url": f"{BASE_URL}{match.group('href')}",
                "title": match.group("title").strip(),
                "publish_date": match.group("time").strip(),
            }
        )
    return results


def discover_articles(years: list[int], refresh: bool = False) -> list[dict[str, str]]:
    articles: list[dict[str, str]] = []
    seen: set[str] = set()
    for year in years:
        for page_index, url in enumerate(discover_page_urls(year, refresh=refresh), start=1):
            cache_path = CACHE_DIR / "lists" / f"{year}-{page_index}.html"
            html = fetch_text(url, cache_path=cache_path, refresh=refresh)
            for item in parse_listing_page(html):
                if item["article_url"] in seen:
                    continue
                seen.add(item["article_url"])
                item["year"] = str(year)
                articles.append(item)
    articles.sort(key=lambda item: item["publish_date"])
    return articles


def article_id(article_url: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "-", article_url).strip("-")


def extract_image_url(article_html: str) -> str:
    match = re.search(r'<div class="NewsText">.*?<img src="([^"]+)"', article_html, flags=re.S)
    if not match:
        raise ValueError("未找到周报图片地址")
    image_path = match.group(1).strip()
    if image_path.startswith("http"):
        return image_path
    return f"{BASE_URL}{image_path}"


def preprocess_image(source_path: Path, output_path: Path) -> tuple[int, int]:
    with Image.open(source_path) as image:
        width, height = image.size
        crop = image.crop((40, 320, width - 40, height - 416))
        grayscale = ImageOps.grayscale(crop)
        grayscale = ImageOps.autocontrast(grayscale)
        grayscale = grayscale.filter(ImageFilter.MedianFilter(size=3))
        large = grayscale.resize((grayscale.width * 2, grayscale.height * 2))
        large = large.filter(ImageFilter.SHARPEN)
        black_white = large.point(lambda pixel: 255 if pixel > 182 else 0, mode="1")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        black_white.save(output_path)
        return black_white.size


def run_tesseract_tsv(image_path: Path, output_path: Path, refresh: bool = False) -> str:
    if output_path.exists() and not refresh:
        return output_path.read_text(encoding="utf-8")
    command = [
        "tesseract",
        str(image_path),
        "stdout",
        "-l",
        "chi_sim+eng",
        "--psm",
        "6",
        "tsv",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result.stdout, encoding="utf-8")
    return result.stdout


def normalize_numeric(text: str) -> str:
    text = text.replace("O", "0").replace("o", "0").replace("l", "1")
    text = text.replace("I", "1").replace("B", "8").replace("S", "5")
    text = text.replace("。", ".").replace("，", ".").replace(":", ".")
    text = re.sub(r"[^0-9.\-]", "", text)
    text = re.sub(r"\.(?=.*\.)", "", text)
    return text.rstrip(".")


def parse_number(text: str) -> float | int | None:
    cleaned = normalize_numeric(text)
    if not cleaned or cleaned in {"-", ".", "-."}:
        return None
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return int(value) if value.is_integer() else round(value, 2)


def group_lines(tsv_text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(tsv_text), delimiter="\t")
    lines: list[dict[str, Any]] = []
    current_key: tuple[str, str, str] | None = None
    current_tokens: list[dict[str, Any]] = []
    current_top = 0
    for row in reader:
        if row.get("level") != "5" or not row.get("text"):
            continue
        key = (row["block_num"], row["par_num"], row["line_num"])
        token = {
            "text": row["text"],
            "left": int(row["left"]),
            "top": int(row["top"]),
            "width": int(row["width"]),
        }
        if current_key != key and current_tokens:
            current_tokens.sort(key=lambda item: item["left"])
            lines.append(
                {
                    "text": " ".join(token_item["text"] for token_item in current_tokens),
                    "tokens": current_tokens,
                    "top": current_top,
                }
            )
            current_tokens = []
        if current_key != key:
            current_key = key
            current_top = token["top"]
        current_tokens.append(token)
    if current_tokens:
        current_tokens.sort(key=lambda item: item["left"])
        lines.append(
            {
                "text": " ".join(token_item["text"] for token_item in current_tokens),
                "tokens": current_tokens,
                "top": current_top,
            }
        )
    return lines


def join_column_value(tokens: list[dict[str, Any]]) -> float | int | None:
    parts = []
    for token in tokens:
        if not re.search(r"\d", token["text"]):
            continue
        fragment = token["text"].replace("O", "0").replace("o", "0").replace("l", "1")
        fragment = fragment.replace("I", "1").replace("B", "8").replace("S", "5")
        fragment = fragment.replace("。", ".").replace("，", ".").replace(":", ".")
        fragment = re.sub(r"[^0-9.\-]", "", fragment)
        if fragment:
            parts.append(fragment)
    parts = [part for part in parts if part]
    if not parts:
        return None
    if any("." in part for part in parts):
        candidate = "".join(parts)
    elif len(parts) > 1 and len(parts[-1]) in {1, 2}:
        candidate = "".join(parts[:-1]) + "." + parts[-1]
    else:
        candidate = "".join(parts)
    return parse_number(candidate)


def extract_date_from_text(text: str) -> str | None:
    match = re.search(r"(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if not match:
        return None
    year, month, day = match.groups()
    return f"{year}-{int(month):02d}-{int(day):02d}"


def fallback_date_from_title(title: str) -> str | None:
    digits = re.findall(r"\d+", title)
    if not digits:
        return None
    candidate = digits[-1]
    if len(candidate) == 9 and candidate.startswith("20"):
        candidate = candidate[:6] + candidate[7:]
    if len(candidate) != 8:
        return None
    return f"{candidate[:4]}-{candidate[4:6]}-{candidate[6:8]}"


def line_to_values(line: dict[str, Any], image_width: int) -> tuple[float | int | None, float | int | None]:
    current_tokens = [
        token
        for token in line["tokens"]
        if image_width * 0.56 <= token["left"] <= image_width * 0.70
    ]
    previous_tokens = [
        token
        for token in line["tokens"]
        if image_width * 0.72 <= token["left"] <= image_width * 0.84
    ]
    return join_column_value(current_tokens), join_column_value(previous_tokens)


def detect_section(text: str, current_section: str) -> str:
    compact = compact_text(text)
    if "海运" in compact and "变化情况" in compact:
        return "domestic_shipping"
    if "国际" in compact and "变化情况" in compact:
        return "international_coal"
    if "钢材" in compact and "变化情况" in compact:
        return "steel_market"
    if "建材" in compact and "变化情况" in compact:
        return "building_material"
    if "港口库存" in compact or ("环渤海" in compact and "变化情况" in compact):
        return "port_inventory"
    for section_id, keywords in SECTION_TITLES.items():
        if any(compact_text(keyword) in compact for keyword in keywords):
            return section_id
    return current_section


def compact_text(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", text).lower()


def match_row_alias(spec: RowSpec, text: str) -> bool:
    compact = compact_text(text)
    return any(alias in compact for alias in ROW_ALIASES.get(spec.key, []))


def align_section_rows(section_id: str, items: list[dict[str, Any]], specs: list[RowSpec]) -> dict[str, dict[str, Any]]:
    if section_id == "coal_price":
        aligned: dict[str, dict[str, Any]] = {}
        for spec, item in zip(specs, items):
            if item["current"] is None and item["previous"] is None:
                continue
            aligned[spec.key] = {"current": item["current"], "previous": item["previous"]}
        return aligned

    anchors: list[tuple[int, int]] = []
    used_row_indices: set[int] = set()
    for item_pos, item in enumerate(items):
        for row_index, spec in enumerate(specs):
            if row_index in used_row_indices:
                continue
            if match_row_alias(spec, item["text"]):
                anchors.append((item_pos, row_index))
                used_row_indices.add(row_index)
                break

    placements: list[dict[str, Any] | None] = [None] * len(specs)
    assigned_items: set[int] = set()
    previous_item_pos = -1
    previous_row_index = -1

    for item_pos, row_index in anchors:
        segment_positions = [pos for pos in range(previous_item_pos + 1, item_pos) if pos not in assigned_items]
        available_rows = list(range(previous_row_index + 1, row_index))
        if previous_row_index == -1:
            available_rows = available_rows[-len(segment_positions) :]
        else:
            available_rows = available_rows[: len(segment_positions)]
        for pos, available_row in zip(segment_positions, available_rows):
            placements[available_row] = items[pos]
            assigned_items.add(pos)
        placements[row_index] = items[item_pos]
        assigned_items.add(item_pos)
        previous_item_pos = item_pos
        previous_row_index = row_index

    trailing_positions = [pos for pos in range(previous_item_pos + 1, len(items)) if pos not in assigned_items]
    trailing_rows = [row for row in range(previous_row_index + 1, len(specs))]
    for pos, row_index in zip(trailing_positions, trailing_rows):
        placements[row_index] = items[pos]

    aligned = {}
    for row_index, item in enumerate(placements):
        if not item:
            continue
        if item["current"] is None and item["previous"] is None:
            continue
        aligned[specs[row_index].key] = {"current": item["current"], "previous": item["previous"]}
    return aligned


def parse_report(lines: list[dict[str, Any]], image_width: int, title: str) -> dict[str, Any]:
    report_date = None
    for line in lines[:20]:
        report_date = extract_date_from_text(line["text"])
        if report_date:
            break
    report_date = report_date or fallback_date_from_title(title)

    specs_by_section: defaultdict[str, list[RowSpec]] = defaultdict(list)
    for spec in ROW_SPECS:
        specs_by_section[spec.category_id].append(spec)

    current_section = "coal_price"
    section_items: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in lines:
        text = line["text"]
        current_section = detect_section(text, current_section)
        if "202" in text and "单位" in text:
            continue
        if "免责声明" in text:
            break
        current_value, previous_value = line_to_values(line, image_width)
        section_specs = specs_by_section[current_section]
        has_alias = any(match_row_alias(spec, text) for spec in section_specs)
        if current_value is None and previous_value is None and not has_alias:
            continue
        if current_value and isinstance(current_value, int) and current_value > 20000000:
            continue
        section_items[current_section].append(
            {
                "text": text,
                "current": current_value,
                "previous": previous_value,
            }
        )
        if (
            current_section == "coal_price"
            and len(section_items[current_section]) >= SECTION_COUNTS["coal_price"]
            and current_section != SECTION_ORDER[-1]
        ):
            current_section = SECTION_ORDER[SECTION_ORDER.index(current_section) + 1]

    data_rows: dict[str, dict[str, Any]] = {}
    warnings = []
    for section_id, specs in specs_by_section.items():
        aligned_rows = align_section_rows(section_id, section_items[section_id], specs)
        data_rows.update(aligned_rows)
        found_count = len(aligned_rows)
        if found_count != len(specs):
            warnings.append(f"{section_id}:{found_count}/{len(specs)}")

    return {
        "report_date": report_date,
        "data_rows": data_rows,
        "warnings": warnings,
    }


def build_series(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    series_map: dict[str, dict[str, Any]] = {}
    spec_lookup = {spec.key: spec for spec in ROW_SPECS}
    for spec in ROW_SPECS:
        series_map[spec.key] = {
            "key": spec.key,
            "name": spec.name,
            "unit": spec.unit,
            "categoryId": spec.category_id,
            "categoryName": spec.category_name,
            "group": spec.group,
            "values": [],
        }
    for report in sorted(reports, key=lambda item: item["reportDate"]):
        for key, row in report["rows"].items():
            series_map[key]["values"].append(
                {
                    "date": report["reportDate"],
                    "value": row["current"],
                    "previous": row["previous"],
                    "articleUrl": report["articleUrl"],
                    "imageUrl": report["imageUrl"],
                }
            )
    output = []
    for key in spec_lookup:
        item = series_map[key]
        if item["values"]:
            output.append(item)
    return output


def serialize_dataset(reports: list[dict[str, Any]]) -> dict[str, Any]:
    series = build_series(reports)
    valid_dates = [report["reportDate"] for report in reports if report["reportDate"]]
    valid_dates.sort()
    return {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "source": {
            "name": "中国煤炭经济研究会 - 周度数据汇总",
            "url": f"{BASE_URL}/web/177/list.html",
            "note": "图片周报经 OCR 与规则解析得到，建议结合原图复核关键数值。",
        },
        "reportCount": len(reports),
        "dateRange": {
            "start": valid_dates[0] if valid_dates else None,
            "end": valid_dates[-1] if valid_dates else None,
        },
        "categories": CATEGORY_META,
        "reports": reports,
        "series": series,
    }


def build_dataset(years: list[int], refresh: bool = False) -> dict[str, Any]:
    reports: list[dict[str, Any]] = []
    for article in discover_articles(years, refresh=refresh):
        identifier = article_id(article["article_url"])
        article_cache = CACHE_DIR / "articles" / f"{identifier}.html"
        article_html = fetch_text(article["article_url"], cache_path=article_cache, refresh=refresh)
        image_url = extract_image_url(article_html)
        image_suffix = Path(image_url).suffix or ".jpg"
        image_path = fetch_binary(image_url, CACHE_DIR / "images" / f"{identifier}{image_suffix}", refresh=refresh)
        processed_path = CACHE_DIR / "processed" / f"{identifier}.png"
        image_width, _ = preprocess_image(image_path, processed_path)
        tsv_path = CACHE_DIR / "ocr" / f"{identifier}.tsv"
        lines = group_lines(run_tesseract_tsv(processed_path, tsv_path, refresh=refresh))
        parsed = parse_report(lines, image_width, article["title"])
        if not parsed["report_date"]:
            continue
        reports.append(
            {
                "title": article["title"],
                "publishDate": article["publish_date"],
                "reportDate": parsed["report_date"],
                "articleUrl": article["article_url"],
                "imageUrl": image_url,
                "warnings": parsed["warnings"],
                "rows": parsed["data_rows"],
            }
        )
    reports.sort(key=lambda item: item["reportDate"])
    deduped: dict[str, dict[str, Any]] = {}
    for report in reports:
        deduped[report["reportDate"]] = report
    return serialize_dataset(list(deduped.values()))


def write_outputs(dataset: dict[str, Any]) -> None:
    OUTPUT_JSON.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    OUTPUT_JS.write_text(
        "window.COAL_MONITOR_DATA = " + json.dumps(dataset, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="构建煤炭监控面板数据")
    parser.add_argument("--years", nargs="+", type=int, default=[2025, 2026], help="抓取的年份列表")
    parser.add_argument("--refresh", action="store_true", help="忽略缓存重新抓取")
    args = parser.parse_args()
    dataset = build_dataset(sorted(set(args.years)), refresh=args.refresh)
    write_outputs(dataset)
    print(
        json.dumps(
            {
                "reportCount": dataset["reportCount"],
                "seriesCount": len(dataset["series"]),
                "dateRange": dataset["dateRange"],
                "outputJson": str(OUTPUT_JSON),
                "outputJs": str(OUTPUT_JS),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
