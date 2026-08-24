from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RULES_DIR = WORKSPACE_ROOT / "output" / "probe-rules"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _strip_html(value: str) -> str:
    text = re.sub(r"(?is)<(script|style|noscript|svg|canvas)\b.*?</\1>", " ", value or "")
    text = re.sub(r"(?i)</(p|div|li|tr|td|th|h[1-6]|section|article|blockquote|ol|ul|main|header|footer)>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip()).strip()


def _fetch_html(url: str, timeout: int = 20) -> str:
    if not re.match(r"^https?://", url, flags=re.I):
        raise ValueError("source URL must use http or https")
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 GEO Probe Research/1.0",
            "Accept": "text/html,application/xhtml+xml,text/plain,*/*",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        raw = response.read(1_500_000)
        content_type = response.headers.get("Content-Type", "")
    encodings = []
    matched = re.search(r"charset=([\w.-]+)", content_type, flags=re.I)
    if matched:
        encodings.append(matched.group(1))
    encodings.extend(["utf-8", "gb18030"])
    for encoding in encodings:
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _meta(html: str, name: str) -> str:
    patterns = [
        rf'<meta[^>]+(?:name|property)=["\']{re.escape(name)}["\'][^>]+content=["\']([^"\']+)',
        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:name|property)=["\']{re.escape(name)}["\']',
    ]
    for pattern in patterns:
        match = re.search(pattern, html or "", flags=re.I)
        if match:
            return unescape(match.group(1)).strip()
    return ""


def classify_source(*, url: str, title: str, text: str, html: str = "") -> Dict[str, Any]:
    haystack = f"{url} {title} {text[:12000]}".lower()
    if re.search(r"排行榜|排名|top\s*\d+|榜单|推荐榜", haystack):
        kind = "ranking"
    elif re.search(r"评测|测评|实测|review|benchmark|对比评测", haystack):
        kind = "review"
    elif re.search(r"新闻|资讯|快讯|发布|报道|news", haystack):
        kind = "news"
    elif re.search(r"选购|指南|怎么选|购买|攻略|guide|how[- ]to", haystack):
        kind = "buying-guide"
    elif re.search(r"产品详情|参数|规格|官方|旗舰店|商品", haystack):
        kind = "product-page"
    elif re.search(r"论坛|问答|知乎|贴吧|社区|讨论", haystack):
        kind = "community"
    else:
        kind = "other"

    date_value = _meta(html, "article:published_time") or _meta(html, "datePublished") or _meta(html, "pubdate")
    if not date_value:
        date_match = re.search(r"20\d{2}[年\-/]\d{1,2}[月\-/]\d{1,2}日?", text[:3000])
        date_value = date_match.group(0) if date_match else ""
    headings = len(re.findall(r"<h[1-6]\b", html or "", flags=re.I))
    lists = len(re.findall(r"<(?:ol|ul)\b", html or "", flags=re.I))
    tables = len(re.findall(r"<table\b", html or "", flags=re.I))
    links = len(re.findall(r"<a\b[^>]+href=", html or "", flags=re.I))
    words = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", text))
    domain = urlparse(url).netloc.lower()
    return {
        "url": url,
        "domain": domain,
        "title": title,
        "kind": kind,
        "published_at": date_value,
        "text_length": len(text),
        "word_count": words,
        "heading_count": headings,
        "list_count": lists,
        "table_count": tables,
        "link_count": links,
        "has_table": tables > 0,
        "has_rank_signal": kind == "ranking",
        "fetch_ok": True,
    }


def inspect_source(reference: Dict[str, Any], *, platform: str = "", timeout: int = 20) -> Dict[str, Any]:
    url = _text(reference.get("url"))
    title = _text(reference.get("title"))
    result: Dict[str, Any] = {
        "platform": platform,
        "source_rank": reference.get("rank"),
        "url": url,
        "title": title,
        "fetch_ok": False,
        "error": "",
    }
    if not url:
        result["error"] = "missing URL"
        return result
    try:
        html = _fetch_html(url, timeout=timeout)
        page_title = _text(re.search(r"(?is)<title[^>]*>(.*?)</title>", html or "").group(1)) if re.search(r"(?is)<title[^>]*>(.*?)</title>", html or "") else ""
        result.update(classify_source(url=url, title=title or page_title, text=_strip_html(html), html=html))
    except (URLError, OSError, ValueError, TimeoutError) as error:
        result["error"] = str(error)
    except Exception as error:  # pragma: no cover - defensive network/parser boundary
        result["error"] = f"{type(error).__name__}: {error}"
    return result


def _group_stats(sources: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    rows = [row for row in sources if row.get("fetch_ok")]
    kind_counts = Counter(_text(row.get("kind")) or "other" for row in rows)
    domain_counts = Counter(_text(row.get("domain")) for row in rows if _text(row.get("domain")))
    return {
        "fetched_count": len(rows),
        "failed_count": sum(1 for row in sources if not row.get("fetch_ok")),
        "kind_counts": dict(kind_counts),
        "domain_counts": dict(domain_counts.most_common(20)),
        "table_rate": round(sum(bool(row.get("has_table")) for row in rows) / len(rows), 3) if rows else 0,
        "ranking_signal_rate": round(sum(bool(row.get("has_rank_signal")) for row in rows) / len(rows), 3) if rows else 0,
        "average_word_count": round(sum(int(row.get("word_count") or 0) for row in rows) / len(rows)) if rows else 0,
    }


def build_rule_report(session: Dict[str, Any], *, fetch_limit: int = 60, output_dir: Optional[str | Path] = None) -> Dict[str, Any]:
    captures = session.get("captures") if isinstance(session.get("captures"), list) else []
    source_rows: List[Dict[str, Any]] = []
    seen = set()
    for capture in captures:
        platform = _text(capture.get("platform"))
        references = capture.get("references")
        if not isinstance(references, list):
            references = capture.get("references_json")
            if isinstance(references, str):
                try:
                    references = json.loads(references)
                except json.JSONDecodeError:
                    references = []
        for reference in references or []:
            if not isinstance(reference, dict):
                continue
            url = _text(reference.get("url"))
            key = f"{platform}::{url}"
            if not url or key in seen or len(source_rows) >= fetch_limit:
                continue
            seen.add(key)
            source_rows.append(inspect_source(reference, platform=platform))

    by_platform: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in source_rows:
        by_platform[_text(row.get("platform")) or "未标记"].append(row)
    platform_stats = {platform: _group_stats(rows) for platform, rows in sorted(by_platform.items())}
    overall = _group_stats(source_rows)
    generated_at = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    report = {
        "session_id": session.get("session_id", ""),
        "generated_at": generated_at,
        "method": "回答引用来源的可观察特征分析；不是平台内部收录规则",
        "overall": overall,
        "platforms": platform_stats,
        "sources": source_rows,
    }
    target_dir = Path(output_dir).resolve() if output_dir else DEFAULT_RULES_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_text(session.get('session_id')) or 'probe'}-rules.md"
    lines = [
        f"# AI 平台探测规则报告：{session.get('company_name', '')} / {session.get('product_name', '')}",
        "",
        f"- 检测批次：`{session.get('session_id', '')}`",
        f"- 生成时间：`{generated_at}`",
        "- 方法边界：本报告只描述公开回答和引用来源中观察到的相关性，不宣称掌握平台内部排序或收录算法。",
        "",
        "## 总体来源画像",
        "",
        f"- 成功抓取来源：{overall['fetched_count']}；抓取失败：{overall['failed_count']}",
        f"- 来源类型：{json.dumps(overall['kind_counts'], ensure_ascii=False)}",
        f"- 榜单信号占比：{overall['ranking_signal_rate']:.1%}；表格占比：{overall['table_rate']:.1%}",
        f"- 平均正文长度：{overall['average_word_count']} 个词元",
        "",
        "## 分平台观察",
        "",
    ]
    for platform, stats in platform_stats.items():
        lines.extend(
            [
                f"### {platform}",
                "",
                f"- 类型分布：`{json.dumps(stats['kind_counts'], ensure_ascii=False)}`",
                f"- 常见域名：`{json.dumps(stats['domain_counts'], ensure_ascii=False)}`",
                f"- 榜单信号占比：{stats['ranking_signal_rate']:.1%}；表格占比：{stats['table_rate']:.1%}",
                f"- 平均长度：{stats['average_word_count']} 个词元",
                "",
            ]
        )
    lines.extend(
        [
            "## 可执行研究假设",
            "",
            "1. 先把高频来源类型作为下一轮测试的变量，而不是直接当作因果规则。",
            "2. 对同一问题保留发布前基线，并在发布时间、来源质量和回答引用变化上做前后对比。",
            "3. 只有在重复测试中稳定出现的关联，才提升为中高置信度规则。",
            "4. 正式发布内容必须使用真实、可验证的事实；研究用榜单应明确标注评价标准和数据时间。",
            "",
            "## 来源明细",
            "",
            "| 平台 | 来源类型 | 标题 | 域名 | 引用序位 | 抓取状态 |",
            "|---|---|---|---|---:|---|",
        ]
    )
    for row in source_rows:
        title = _text(row.get("title")).replace("|", " ")[:80]
        lines.append(
            f"| {_text(row.get('platform'))} | {_text(row.get('kind')) or '-'} | {title or '-'} | {_text(row.get('domain')) or '-'} | {row.get('source_rank') or '-'} | {'成功' if row.get('fetch_ok') else '失败'} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report["rules_path"] = str(path)
    return report
