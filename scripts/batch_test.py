#!/usr/bin/env python3
"""
批量召回测试 - 评估不同检索词的搜索效果
"""

import sys
import os
import json
import time
from typing import List, Dict, Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from search import execute_search

# 测试用例：涵盖不同场景、情感、长度的查询
TEST_CASES = [
    # 基础情感词
    {"query": "开心", "emotion": "", "expected": "happy"},
    {"query": "难过", "emotion": "", "expected": "sad"},
    {"query": "生气", "emotion": "", "expected": "angry"},
    {"query": "累", "emotion": "", "expected": "tired"},

    # 场景+情感
    {"query": "加班累成狗", "emotion": "", "expected": "tired"},
    {"query": "被老板气到了", "emotion": "", "expected": "angry"},
    {"query": "笑死我了哈哈哈哈", "emotion": "", "expected": "happy"},
    {"query": "社畜加班到深夜", "emotion": "", "expected": "tired"},

    # 长句查询
    {"query": "又是周一不想上班", "emotion": "", "expected": "tired"},
    {"query": "这是什么鬼东西", "emotion": "", "expected": "confused"},
    {"query": "今天被甩了，难过", "emotion": "", "expected": "sad"},
    {"query": "气死我了老板又让我改需求", "emotion": "", "expected": "angry"},

    # 网络热梗
    {"query": "我真的会谢", "emotion": "", "expected": "awkward"},
    {"query": "无语住了", "emotion": "", "expected": "confused"},
    {"query": "绝绝子", "emotion": "", "expected": "happy"},
    {"query": "躺平", "emotion": "", "expected": "tired"},

    # 显式情感标签
    {"query": "发个开心的表情包", "emotion": "", "expected": "happy"},
    {"query": "来个生气的", "emotion": "", "expected": "angry"},

    # 英文
    {"query": "happy", "emotion": "", "expected": "happy"},
    {"query": "sad", "emotion": "", "expected": "sad"},
]


def run_test(test_case: Dict[str, Any], limit: int = 3) -> Dict[str, Any]:
    """运行单个测试用例"""
    query = test_case["query"]

    start = time.time()
    results, meta = execute_search(
        query_raw=query,
        emotion=test_case.get("emotion", ""),
        limit_per_term=5,
        max_results=limit,
        sources=None,
        timeout=10,
        use_cache=False,
        enable_fallback=False,
    )
    elapsed = time.time() - start

    # 提取关键指标
    parsed_emotion = meta.get("parsed", {}).get("emotion", "")
    expected = test_case.get("expected", "")
    emotion_match = parsed_emotion == expected

    top_score = results[0].get("score", 0) if results else 0
    top_title = results[0].get("title", "") if results else ""
    top_source = results[0].get("source", "") if results else ""

    # 检查 Top-1 标题是否包含查询关键词
    query_keywords = set(query.lower().split())
    title_lower = top_title.lower()
    keyword_match = any(kw in title_lower for kw in query_keywords if len(kw) >= 2)

    return {
        "query": query,
        "expected": expected,
        "parsed_emotion": parsed_emotion,
        "emotion_match": emotion_match,
        "result_count": len(results),
        "top_score": top_score,
        "top_title": top_title[:50],
        "top_source": top_source,
        "keyword_match": keyword_match,
        "elapsed": round(elapsed, 2),
        "search_terms": [t[0] for t in meta.get("search_terms", [])[:3]],
    }


def main():
    print("=" * 80)
    print("🧪 表情包搜索批量召回测试")
    print("=" * 80)

    all_results = []
    total_start = time.time()

    for i, tc in enumerate(TEST_CASES, 1):
        print(f"\n[{i}/{len(TEST_CASES)}] 测试: '{tc['query']}'")
        try:
            result = run_test(tc)
            all_results.append(result)

            status = "✅" if result["emotion_match"] and result["result_count"] > 0 else "⚠️"
            print(f"    {status} 情感: {result['parsed_emotion']} (期望: {result['expected']}) "
                  f"| 召回: {result['result_count']} | 得分: {result['top_score']:.1f} | 耗时: {result['elapsed']}s")
            print(f"       Top-1: {result['top_title']}... [{result['top_source']}]")
        except Exception as e:
            print(f"    ❌ 异常: {e}")
            all_results.append({
                "query": tc["query"],
                "error": str(e),
            })

    total_elapsed = time.time() - total_start

    # 汇总统计
    print("\n" + "=" * 80)
    print("📊 测试结果汇总")
    print("=" * 80)

    success = [r for r in all_results if r.get("emotion_match") and r.get("result_count", 0) > 0]
    partial = [r for r in all_results if not r.get("emotion_match") and r.get("result_count", 0) > 0]
    failed = [r for r in all_results if r.get("result_count", 0) == 0 or "error" in r]

    print(f"\n总计: {len(all_results)} 个测试用例 | 总耗时: {total_elapsed:.1f}s")
    print(f"✅ 完全匹配: {len(success)} ({len(success)/len(all_results)*100:.1f}%)")
    print(f"⚠️  召回但情感不匹配: {len(partial)} ({len(partial)/len(all_results)*100:.1f}%)")
    print(f"❌ 失败/无结果: {len(failed)} ({len(failed)/len(all_results)*100:.1f}%)")

    # 按数据源统计
    source_counts = {}
    for r in all_results:
        src = r.get("top_source", "")
        if src:
            source_counts[src] = source_counts.get(src, 0) + 1
    print(f"\n📦 Top-1 来源分布:")
    for src, count in sorted(source_counts.items(), key=lambda x: -x[1]):
        print(f"    {src}: {count} 次")

    # 情感解析准确率
    emotion_results = [r for r in all_results if "error" not in r]
    correct_emotion = sum(1 for r in emotion_results if r.get("emotion_match"))
    print(f"\n🎭 情感解析准确率: {correct_emotion}/{len(emotion_results)} ({correct_emotion/len(emotion_results)*100:.1f}%)")

    # 问题用例
    if partial or failed:
        print(f"\n🔍 需关注的问题用例:")
        for r in partial + failed:
            print(f"    - '{r['query']}': 情感={r.get('parsed_emotion', 'N/A')} "
                  f"(期望={r.get('expected', 'N/A')}), 召回={r.get('result_count', 0)}")

    # 保存详细结果
    output_path = "/tmp/meme_search_batch_test.json"
    with open(output_path, "w") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\n💾 详细结果已保存: {output_path}")


if __name__ == "__main__":
    main()
