#!/usr/bin/env python3
"""
meme-search v2 - 多源在线表情包语义搜索（策略优化版）

核心改进：
1. 智能查询解析 - 情感检测 + 关键词提取 + 搜索词扩展
2. 多维评分引擎 - 相关性 + 情感 + 时效 + 质量 + 来源
3. LRU 内存缓存 - 5 分钟 TTL，减少重复请求
4. 兜底策略 - 结果不足时自动泛化搜索
5. 智能多词搜索 - 带权重的搜索词，避免 OR 逻辑泛滥

用法:
    python search_v2.py --query "社畜加班到深夜累成狗" --limit 5
    python search_v2.py --keyword "开心" --emotion "happy" --limit 3 --download
    python search_v2.py --query "哈哈哈哈" --json
"""

import argparse
import json
import sys
import os
import concurrent.futures
from typing import List, Dict, Any, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from strategy import SearchStrategy
from utils import url_to_id
from sources.fabiaoqing import FabiaoqingSource
from sources.sogou_emoji import SogouEmojiSource


SOURCE_MAP = {
    "fabiaoqing": FabiaoqingSource,
    "sogou": SogouEmojiSource,
}

# 全局搜索策略实例
strategy = SearchStrategy(cache_size=50, cache_ttl=300)


def search_single_source(source_name: str, keyword: str, limit: int, timeout: int) -> List[Dict[str, Any]]:
    """搜索单个数据源"""
    try:
        cls = SOURCE_MAP.get(source_name)
        if not cls:
            return []
        src = cls(timeout=timeout)
        results = src.search(keyword, limit=limit)
        # 标记来源
        for r in results:
            r["_search_keyword"] = keyword
        return results
    except Exception as e:
        print(f"[{source_name}/{keyword}] 搜索失败: {e}", file=sys.stderr)
        return []


def fetch_trending(source_name: str, page: int, limit: int, timeout: int) -> List[Dict[str, Any]]:
    """获取热门表情列表（fabiaoqing 专用）"""
    try:
        cls = SOURCE_MAP.get(source_name)
        if not cls or not hasattr(cls, 'get_trending'):
            return []
        src = cls(timeout=timeout)
        results = src.get_trending(page=page, limit=limit)
        for r in results:
            r["_recall_mode"] = "trending"
        return results
    except Exception as e:
        print(f"[{source_name}/trending] 失败: {e}", file=sys.stderr)
        return []


def fetch_hot_sets(source_name: str, page: int, limit: int, timeout: int) -> List[Dict[str, Any]]:
    """获取流行表情包组（fabiaoqing 专用）"""
    try:
        cls = SOURCE_MAP.get(source_name)
        if not cls or not hasattr(cls, 'get_hot_sets'):
            return []
        src = cls(timeout=timeout)
        results = src.get_hot_sets(page=page, limit=limit)
        for r in results:
            r["_recall_mode"] = "hot_sets"
        return results
    except Exception as e:
        print(f"[{source_name}/hot_sets] 失败: {e}", file=sys.stderr)
        return []


def execute_search(
    query_raw: str,
    emotion: str = "",
    limit_per_term: int = 8,
    max_results: int = 10,
    sources: List[str] = None,
    timeout: int = 10,
    use_cache: bool = True,
    enable_fallback: bool = True,
    recall_mode: str = "search",  # search | trending | hot_sets
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    执行完整搜索流程

    Args:
        recall_mode: 召回模式
            - "search": 关键词搜索（默认）
            - "trending": 热门表情列表（fabiaoqing 热门页面）
            - "hot_sets": 流行表情包组（fabiaoqing 套图页面）

    Returns:
        (结果列表, 搜索元信息)
    """
    if sources is None:
        sources = list(SOURCE_MAP.keys())

    # === 模式 1: 热门表情列表 ===
    if recall_mode == "trending":
        print(f"[召回模式] 热门表情列表 | 页: 1 | 源: fabiaoqing", file=sys.stderr)
        results = fetch_trending("fabiaoqing", page=1, limit=max_results, timeout=timeout)
        scored = strategy.score_results(results, {"emotion": emotion or "neutral", "keywords": ["热门"]})
        return scored[:max_results], {
            "from_cache": False,
            "parsed": {"emotion": emotion or "neutral", "keywords": ["热门"]},
            "search_terms": [["热门", 1.0]],
            "total_recalled": len(results),
            "after_dedup": len(results),
            "after_scoring": len(scored),
            "final_count": len(scored[:max_results]),
            "recall_mode": "trending",
            "cache_stats": strategy.get_cache_stats(),
        }

    # === 模式 2: 流行表情包组 ===
    if recall_mode == "hot_sets":
        print(f"[召回模式] 流行表情包组 | 页: 1 | 源: fabiaoqing", file=sys.stderr)
        results = fetch_hot_sets("fabiaoqing", page=1, limit=max_results, timeout=timeout)
        scored = strategy.score_results(results, {"emotion": emotion or "neutral", "keywords": ["套图"]})
        return scored[:max_results], {
            "from_cache": False,
            "parsed": {"emotion": emotion or "neutral", "keywords": ["套图"]},
            "search_terms": [["套图", 1.0]],
            "total_recalled": len(results),
            "after_dedup": len(results),
            "after_scoring": len(scored),
            "final_count": len(scored[:max_results]),
            "recall_mode": "hot_sets",
            "cache_stats": strategy.get_cache_stats(),
        }

    # === 模式 3: 关键词搜索（默认）===
    # 1. 解析查询
    parsed = strategy.parse(query_raw)
    if emotion:
        parsed["emotion"] = emotion

    # 自动切换召回模式（基于关键词检测）
    auto_recall_mode = parsed.get("recall_mode", "search")
    if auto_recall_mode == "trending":
        print(f"[关键词检测] 触发热门表情模式", file=sys.stderr)
        return fetch_trending("fabiaoqing", page=1, limit=max_results, timeout=timeout), {
            "from_cache": False,
            "parsed": parsed,
            "search_terms": [["热门", 1.0]],
            "total_recalled": 0,
            "after_dedup": 0,
            "after_scoring": 0,
            "final_count": 0,
            "recall_mode": "trending",
            "cache_stats": strategy.get_cache_stats(),
        }
    elif auto_recall_mode == "hot_sets":
        print(f"[关键词检测] 触发表情包组模式", file=sys.stderr)
        return fetch_hot_sets("fabiaoqing", page=1, limit=max_results, timeout=timeout), {
            "from_cache": False,
            "parsed": parsed,
            "search_terms": [["套图", 1.0]],
            "total_recalled": 0,
            "after_dedup": 0,
            "after_scoring": 0,
            "final_count": 0,
            "recall_mode": "hot_sets",
            "cache_stats": strategy.get_cache_stats(),
        }

    search_terms = strategy.get_search_terms(parsed)
    query_emotion = parsed.get("emotion", "neutral")
    sources_key = ",".join(sorted(sources))

    # 2. 检查缓存
    if use_cache:
        cached = strategy.check_cache(query_raw, query_emotion, sources_key)
        if cached is not None:
            print(f"[缓存命中] 返回 {len(cached)} 条缓存结果", file=sys.stderr)
            return cached, {
                "from_cache": True,
                "parsed": parsed,
                "search_terms": search_terms,
            }

    # 3. 构建搜索任务（按权重排序，优先搜索高权重词）
    tasks = []
    per_source_terms = {}

    for term, weight in sorted(search_terms, key=lambda x: -x[1]):
        if weight < 0.5:
            continue
        for src_name in sources:
            count = per_source_terms.get(src_name, 0)
            if count < 3:
                tasks.append((src_name, term, weight))
                per_source_terms[src_name] = count + 1

    if not tasks:
        for src_name in sources:
            tasks.append((src_name, query_raw, 1.0))

    print(f"[搜索计划] 查询: '{query_raw}' | 情感: {query_emotion} | 搜索词: {[t[1] for t in tasks[:6]]}", file=sys.stderr)

    # 4. 并行搜索
    all_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(tasks), 8)) as executor:
        future_to_task = {
            executor.submit(search_single_source, src, term, limit_per_term, timeout): (src, term, weight)
            for src, term, weight in tasks
        }

        for future in concurrent.futures.as_completed(future_to_task):
            src_name, term, weight = future_to_task[future]
            try:
                results = future.result()
                for r in results:
                    r["_term_weight"] = weight
                all_results.extend(results)
                print(f"[{src_name}/{term}] 召回 {len(results)} 条 (权重: {weight})", file=sys.stderr)
            except Exception as e:
                print(f"[{src_name}/{term}] 异常: {e}", file=sys.stderr)

    # 5. 去重
    seen = set()
    unique_results = []
    for r in all_results:
        url = r.get("url", "")
        if url and url not in seen:
            seen.add(url)
            unique_results.append(r)

    print(f"[去重] {len(all_results)} -> {len(unique_results)} 条", file=sys.stderr)

    # 6. 评分排序
    scored_results = strategy.score_results(unique_results, parsed)

    # 7. 兜底策略（搜索结果不足时 fallback 到 trending）
    if enable_fallback and strategy.should_fallback(scored_results, min_results=3):
        # 先尝试泛化搜索
        fallback_query = strategy.get_fallback_query(parsed)
        print(f"[兜底] 结果不足，尝试泛化搜索: '{fallback_query}'", file=sys.stderr)

        fallback_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(sources)) as executor:
            futures = {
                executor.submit(search_single_source, src, fallback_query, limit_per_term, timeout): src
                for src in sources
            }
            for future in concurrent.futures.as_completed(futures):
                src = futures[future]
                try:
                    res = future.result()
                    for r in res:
                        r["_term_weight"] = 0.3
                    fallback_results.extend(res)
                except Exception:
                    pass

        existing_urls = {r["url"] for r in scored_results}
        new_fallback = [r for r in fallback_results if r.get("url") not in existing_urls]
        fallback_scored = strategy.score_results(new_fallback, parsed)
        scored_results.extend(fallback_scored)
        scored_results.sort(key=lambda x: x["score"], reverse=True)
        print(f"[兜底] 额外召回 {len(fallback_scored)} 条", file=sys.stderr)

        # 如果还是不足，再 fallback 到 trending
        if strategy.should_fallback(scored_results, min_results=3):
            print(f"[兜底] 泛化搜索仍不足，fallback 到热门表情列表", file=sys.stderr)
            trending_results = fetch_trending("fabiaoqing", page=1, limit=max_results, timeout=timeout)
            existing_urls = {r["url"] for r in scored_results}
            new_trending = [r for r in trending_results if r.get("url") not in existing_urls]
            for r in new_trending:
                r["_term_weight"] = 0.2  # trending 结果权重最低
            trending_scored = strategy.score_results(new_trending, parsed)
            scored_results.extend(trending_scored)
            scored_results.sort(key=lambda x: x["score"], reverse=True)
            print(f"[兜底] 热门表情额外召回 {len(trending_scored)} 条", file=sys.stderr)

    # 8. 截断
    final_results = scored_results[:max_results]

    # 9. 写入缓存
    if use_cache and final_results:
        strategy.save_cache(query_raw, query_emotion, sources_key, final_results)

    # 10. 构建元信息
    meta = {
        "from_cache": False,
        "parsed": parsed,
        "search_terms": search_terms,
        "total_recalled": len(all_results),
        "after_dedup": len(unique_results),
        "after_scoring": len(scored_results),
        "final_count": len(final_results),
        "fallback_triggered": enable_fallback and strategy.should_fallback(scored_results[:max_results], 3) if not final_results else False,
        "cache_stats": strategy.get_cache_stats(),
    }

    return final_results, meta


def download_image(result: Dict[str, Any], output_path: str, timeout: int = 10) -> bool:
    """下载表情包图片"""
    import requests

    url = result.get("url", "")
    source = result.get("source", "")

    referer_map = {
        "fabiaoqing": "https://fabiaoqing.com/",
        "sogou": "https://pic.sogou.com/",
    }

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": referer_map.get(source, "https://www.google.com/"),
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
    }

    try:
        r = requests.get(url, timeout=timeout, headers=headers)
        r.raise_for_status()

        content_type = r.headers.get("Content-Type", "")
        if content_type and not content_type.startswith("image/"):
            return False

        if len(r.content) < 100:
            return False

        with open(output_path, "wb") as f:
            f.write(r.content)
        return True
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(description="表情包多源语义搜索 v2（策略优化版）")
    parser.add_argument("--keyword", "-k", default="", help="搜索关键词")
    parser.add_argument("--emotion", "-e", default="", help="情感标签")
    parser.add_argument("--query", "-q", default="", help="自然语言查询")
    parser.add_argument("--limit", "-l", type=int, default=5, help="返回结果数量上限")
    parser.add_argument("--limit-per-term", type=int, default=8, help="每个搜索词每个源的召回数")
    parser.add_argument("--sources", "-s", default="", help="数据源列表，逗号分隔")
    parser.add_argument("--json", "-j", action="store_true", help="JSON 输出")
    parser.add_argument("--download", "-d", action="store_true", help="下载 Top-1 结果")
    parser.add_argument("--output", "-o", default="", help="下载路径")
    parser.add_argument("--timeout", "-t", type=int, default=10, help="请求超时秒数")
    parser.add_argument("--no-cache", action="store_true", help="禁用缓存")
    parser.add_argument("--no-fallback", action="store_true", help="禁用兜底策略")
    parser.add_argument("--trending", action="store_true", help="热门表情列表模式（fabiaoqing 热门页）")
    parser.add_argument("--hot-sets", action="store_true", help="流行表情包组模式（fabiaoqing 套图页）")
    parser.add_argument("--page", "-p", type=int, default=1, help="分页页码（trending/hot-sets 模式）")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    args = parser.parse_args()

    # 确定召回模式
    recall_mode = "search"
    if args.trending:
        recall_mode = "trending"
    elif args.hot_sets:
        recall_mode = "hot_sets"

    # 确定查询
    if args.query:
        query = args.query
    elif args.keyword:
        query = args.keyword
    elif recall_mode in ("trending", "hot_sets"):
        query = recall_mode  # trending/hot_sets 模式不需要查询词
    else:
        print("错误: 必须提供 --query 或 --keyword", file=sys.stderr)
        sys.exit(1)

    # 数据源
    sources = None
    if args.sources:
        sources = [s.strip() for s in args.sources.split(",") if s.strip() in SOURCE_MAP]
        if not sources:
            print("错误: 无效的数据源", file=sys.stderr)
            sys.exit(1)

    # 执行搜索
    results, meta = execute_search(
        query_raw=query,
        emotion=args.emotion,
        limit_per_term=args.limit_per_term,
        max_results=args.limit,
        sources=sources,
        timeout=args.timeout,
        use_cache=not args.no_cache,
        enable_fallback=not args.no_fallback,
        recall_mode=recall_mode,
    )

    # 输出
    if args.json:
        output = {
            "success": len(results) > 0,
            "query": query,
            "results": results,
            "meta": meta,
        }
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print(f"\n{'='*60}")
        print(f"🎯 查询: '{query}'")
        print(f"🎭 情感: {meta['parsed']['emotion']}")
        print(f"🔍 搜索词: {', '.join([f'{t[0]}({t[1]})' for t in meta['search_terms'][:5]])}")
        print(f"📊 召回: {meta['total_recalled']} | 去重: {meta['after_dedup']} | 最终: {meta['final_count']}")
        if meta.get("from_cache"):
            print("⚡ 来自缓存")
        print(f"{'='*60}\n")

        for i, r in enumerate(results[:10], 1):
            score = r.get("score", 0)
            bar = "█" * int(score / 10) + "░" * (10 - int(score / 10))
            print(f"{i}. [{r['source']}] {bar} {score:.1f}")
            print(f"   {r['title'][:40]}{'...' if len(r['title']) > 40 else ''}")
            print(f"   {r['url'][:70]}...")
            print()

    # 下载
    if args.download and results:
        default_dir = "/tmp/openclaw/memes"
        os.makedirs(default_dir, exist_ok=True)

        top_result = results[0]
        fmt = top_result.get("format", "jpg")
        if fmt == "unknown":
            fmt = "jpg"
        output_path = args.output or f"{default_dir}/meme_{url_to_id(top_result['url'])}.{fmt}"

        for attempt, result in enumerate(results[:3]):
            if download_image(result, output_path, args.timeout):
                print(f"✅ 已下载: {output_path}")
                # 验证文件
                if os.path.exists(output_path):
                    size = os.path.getsize(output_path)
                    print(f"   大小: {size} bytes")
                break
            else:
                print(f"[下载尝试 {attempt+1}/3] 失败，尝试下一条...", file=sys.stderr)
        else:
            print("❌ 所有下载尝试均失败", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
