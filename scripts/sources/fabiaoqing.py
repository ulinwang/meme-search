"""
发表情网 (fabiaoqing.com) 表情包数据源
无需 API Key，直接网页抓取

支持三种召回方式：
1. 关键词搜索 → search()
2. 热门表情列表 → get_trending()  (biaoqing/lists/page/{n}.html)
3. 流行表情包组 → get_hot_sets()   (bqb/lists/type/hot/page/{n}.html)
"""

import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional
from urllib.parse import quote


class FabiaoqingSource:
    """发表情网数据源"""

    NAME = "fabiaoqing"
    BASE_URL = "https://fabiaoqing.com"
    SEARCH_URL = "https://fabiaoqing.com/search/search/keyword/{keyword}"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": "https://fabiaoqing.com/",
    }

    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    # ============================================================
    # 1. 关键词搜索
    # ============================================================

    def search(self, keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
        """关键词搜索表情包"""
        try:
            encoded_kw = quote(keyword)
            url = self.SEARCH_URL.format(keyword=encoded_kw)
            return self._fetch_and_parse(url, limit, keyword, container_selector=".searchbqppdiv, .bqppdiv, .bqpp")
        except Exception as e:
            print(f"[fabiaoqing/search] 失败: {e}")
            return []

    # ============================================================
    # 2. 热门表情列表 (biaoqing/lists/page/{n}.html)
    # ============================================================

    def get_trending(self, page: int = 1, limit: int = 10) -> List[Dict[str, Any]]:
        """
        获取热门表情列表

        Args:
            page: 页码 (1-360)
            limit: 返回数量上限

        Returns:
            散装热门表情包列表
        """
        url = f"{self.BASE_URL}/biaoqing/lists/page/{page}.html"
        return self._fetch_and_parse(url, limit, keyword="热门", container_selector=".tagbqppdiv")

    # ============================================================
    # 3. 流行表情包组 (bqb/lists/type/hot/page/{n}.html)
    # ============================================================

    def get_hot_sets(self, page: int = 1, limit: int = 5) -> List[Dict[str, Any]]:
        """
        获取流行表情包组（套图）

        每套图包含多张预览图，返回每张预览图作为独立结果，
        带 _set_info 标记属于哪套图。

        Args:
            page: 页码 (1-3323)
            limit: 返回数量上限

        Returns:
            套图预览图列表，每项带 _set_info 标记
        """
        try:
            url = f"{self.BASE_URL}/bqb/lists/type/hot/page/{page}.html"
            resp = self.session.get(url, timeout=self.timeout)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'lxml')
            results = []

            # 每个套图是一个 .bqba 链接
            set_links = soup.select('a.bqba')

            for set_link in set_links:
                if len(results) >= limit:
                    break

                try:
                    # 套图标题
                    title_elem = set_link.select_one('h1.ui.header')
                    set_title = title_elem.get_text(strip=True) if title_elem else "热门套图"

                    # 套图详情页链接
                    detail_href = set_link.get('href', '')
                    if detail_href.startswith('/'):
                        detail_url = self.BASE_URL + detail_href
                    else:
                        detail_url = detail_href

                    # 套图内预览图
                    preview_divs = set_link.select('.bqppdiv')
                    for div in preview_divs:
                        img = div.find('img')
                        if not img:
                            continue

                        img_url = self._extract_img_url(img)
                        if not img_url:
                            continue

                        # 提取单图标题（从 img alt 或 div 内的 p 标签）
                        img_title = img.get('alt', '') or set_title
                        # 清理标题中的冗余前缀
                        img_title = img_title.split(' - ')[0] if ' - ' in img_title else img_title

                        result = {
                            "url": img_url,
                            "title": img_title.strip() or set_title,
                            "source": self.NAME,
                            "tags": [set_title, "热门套图"],
                            "width": None,
                            "height": None,
                            "format": self._detect_format(img_url),
                            "_set_info": {
                                "set_title": set_title,
                                "detail_url": detail_url,
                                "set_source": "fabiaoqing_hot_sets",
                            }
                        }
                        results.append(result)
                        if len(results) >= limit:
                            break

                except Exception:
                    continue

            return results[:limit]

        except Exception as e:
            print(f"[fabiaoqing/get_hot_sets] 失败: {e}")
            return []

    # ============================================================
    # 公共解析逻辑
    # ============================================================

    def _fetch_and_parse(self, url: str, limit: int, keyword: str, container_selector: str) -> List[Dict[str, Any]]:
        """抓取页面并解析表情包"""
        results = []

        try:
            resp = self.session.get(url, timeout=self.timeout)
            resp.raise_for_status()

            soup = BeautifulSoup(resp.text, 'lxml')
            containers = soup.select(container_selector)

            for container in containers[:limit]:
                try:
                    result = self._parse_container(container, keyword)
                    if result:
                        results.append(result)
                except Exception:
                    continue

            # 兜底：如果没找到，尝试通用 img 选择器
            if not results:
                imgs = soup.select('img')
                for img in imgs[:limit * 2]:
                    try:
                        img_url = self._extract_img_url(img)
                        if not img_url:
                            continue
                        # 过滤非表情包
                        if not any(domain in img_url for domain in ['soutula', 'biaoqingbao', 'qqbiaoqing']):
                            continue
                        # 过滤透明占位图
                        if 'transparent.gif' in img_url:
                            continue

                        title = img.get('title') or img.get('alt') or keyword
                        results.append({
                            "url": img_url,
                            "title": title.strip(),
                            "source": self.NAME,
                            "tags": [keyword, title.strip()],
                            "width": None,
                            "height": None,
                            "format": self._detect_format(img_url),
                        })
                    except Exception:
                        continue

        except requests.exceptions.RequestException as e:
            print(f"[fabiaoqing] 网络请求失败: {e}")
        except Exception as e:
            print(f"[fabiaoqing] 解析失败: {e}")

        return results[:limit]

    def _parse_container(self, container, keyword: str) -> Optional[Dict[str, Any]]:
        """解析单个表情包容器"""
        img = container.find('img')
        if not img:
            return None

        img_url = self._extract_img_url(img)
        if not img_url:
            return None

        # 提取标题（优先 a[title]，其次 img[title]，最后 img[alt]）
        a_tag = container.find_parent('a') or container.find('a')
        title = (a_tag.get('title') if a_tag else None) \
                or img.get('title') \
                or img.get('alt') \
                or keyword

        return {
            "url": img_url,
            "title": title.strip(),
            "source": self.NAME,
            "tags": [keyword, title.strip()],
            "width": None,
            "height": None,
            "format": self._detect_format(img_url),
        }

    def _extract_img_url(self, img) -> Optional[str]:
        """从 img 标签提取图片 URL"""
        # 优先取 data-original（lazyload 原图），其次是 data-src，最后是 src
        img_url = img.get('data-original') or img.get('data-src') or img.get('src', '')

        if not img_url or img_url.startswith('data:'):
            return None

        # 过滤透明占位图
        if 'transparent.gif' in img_url or 'lazyload' in img_url:
            return None

        # 补全 URL
        if img_url.startswith('//'):
            img_url = 'https:' + img_url
        elif img_url.startswith('/'):
            img_url = self.BASE_URL + img_url

        return img_url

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
        return 'unknown'


if __name__ == "__main__":
    src = FabiaoqingSource()

    print("=== 搜索 ===")
    res = src.search("开心", limit=3)
    for r in res:
        print(f"[搜索] {r['title'][:20]} -> {r['url'][:50]}...")

    print("\n=== 热门表情 ===")
    res = src.get_trending(page=1, limit=3)
    for r in res:
        print(f"[热门] {r['title'][:20]} -> {r['url'][:50]}...")

    print("\n=== 表情包组 ===")
    res = src.get_hot_sets(page=1, limit=3)
    for r in res:
        set_title = r.get('_set_info', {}).get('set_title', '')
        print(f"[套图/{set_title[:15]}] {r['title'][:20]} -> {r['url'][:50]}...")
