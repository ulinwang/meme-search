"""
搜狗表情搜索 (pic.sogou.com) 表情包数据源
无需 API Key，直接从移动端搜索结果页解析
"""

import requests
import re
import json
from typing import List, Dict, Any
from urllib.parse import quote


class SogouEmojiSource:
    """搜狗表情搜索数据源"""

    NAME = "sogou"
    BASE_URL = "https://pic.sogou.com"
    SEARCH_URL = "https://pic.sogou.com/pic/emo/searchList.jsp"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://pic.sogou.com/pic/emo/index.jsp",
    }

    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    def search(self, keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        搜索表情包

        Args:
            keyword: 搜索关键词
            limit: 返回结果数量上限

        Returns:
            表情包列表
        """
        results = []

        try:
            params = {
                "keyword": keyword,
                "spver": "0",
                "rcer": "",
            }

            resp = self.session.get(
                self.SEARCH_URL,
                params=params,
                timeout=self.timeout,
            )
            resp.raise_for_status()

            # 从 HTML 中提取 window.__INITIAL_STATE__ 的 JSON 数据
            html = resp.text
            state_match = re.search(
                r'window\.__INITIAL_STATE__=({.+?});\s*\(function',
                html,
                re.DOTALL,
            )

            if not state_match:
                print(f"[sogou] 未找到初始状态数据", file=__import__('sys').stderr)
                return results

            try:
                state = json.loads(state_match.group(1))
            except json.JSONDecodeError as e:
                print(f"[sogou] JSON 解析失败: {e}", file=__import__('sys').stderr)
                return results

            # 从 emotions 数组提取单个表情
            emotions = state.get("emosearch", {}).get("emotions", [])
            for item in emotions[:limit]:
                try:
                    thumb_url = item.get("thumbSrc", "")
                    # thumbSrc 是缩略图，尝试从 source 推断原图
                    # 但 source 是网页链接，不是图片
                    # 直接用 thumbSrc 作为图片 URL
                    if not thumb_url:
                        continue

                    # 搜狗缩略图 URL 格式
                    # https://img03.sogoucdn.com/app/a/100520093/xxx.jpg
                    # 尝试获取大图：将 100520093 改为 100520021
                    full_url = thumb_url.replace("/100520093/", "/100520021/")

                    result = {
                        "url": full_url,
                        "title": f"{keyword}表情包",
                        "source": self.NAME,
                        "tags": [keyword],
                        "width": None,
                        "height": None,
                        "format": self._detect_format(full_url),
                    }
                    results.append(result)
                except Exception:
                    continue

            # 从 emoGroupList 提取表情组（组图）
            group_lists = state.get("emosearch", {}).get("emoGroupList", [])
            for group in group_lists[:limit]:
                try:
                    for item in group[:3]:  # 每个组最多取3张
                        pic_url = item.get("picUrl", "")
                        group_name = item.get("groupName", keyword)
                        if not pic_url:
                            continue

                        results.append({
                            "url": pic_url,
                            "title": f"{group_name}表情包",
                            "source": self.NAME,
                            "tags": [keyword, group_name],
                            "width": item.get("picWidth"),
                            "height": item.get("picHeight"),
                            "format": self._detect_format(pic_url),
                        })
                except Exception:
                    continue

        except requests.exceptions.RequestException as e:
            print(f"[sogou] 网络请求失败: {e}", file=__import__('sys').stderr)
        except Exception as e:
            print(f"[sogou] 解析失败: {e}", file=__import__('sys').stderr)

        return results[:limit]

    def _detect_format(self, url: str) -> str:
        """检测图片格式"""
        url_lower = url.lower()
        if url_lower.endswith('.gif'):
            return 'gif'
        elif url_lower.endswith('.png'):
            return 'png'
        elif url_lower.endswith('.jpg') or url_lower.endswith('.jpeg'):
            return 'jpg'
        elif url_lower.endswith('.webp'):
            return 'webp'
        return 'jpg'  # 默认 jpg


if __name__ == "__main__":
    src = SogouEmojiSource()
    res = src.search("开心", limit=5)
    for r in res:
        print(f"[{r['source']}] {r['title'][:20]}... -> {r['url'][:60]}...")
