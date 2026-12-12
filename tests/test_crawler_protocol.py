"""Offline regression checks: python -B -m unittest discover -s tests -v."""

import datetime
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = (
    "91Pinse/91Pinse.py",
    "91Porn/91Porn.py",
    "BaddiesOnly/BaddiesOnly.py",
    "Fapnut/fapnut.py",
    "Kanav/kanav.py",
    "MemoJav/MemoJav.py",
    "Pimpbunny/Pimpbunny.py",
    "Truvaze/Truvaze.py",
    "WatchPorn/WatchPorn.py",
)


class SourceHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests[self.path] += 1
        if self.path == "/disconnect":
            self.close_connection = True
            return
        if self.path == "/redirect-loop":
            self.send_response(302)
            self.send_header("Location", self.path)
        elif self.path == "/cf-403":
            self.send_response(403)
            self.send_header("Cf-Mitigated", "challenge")
        elif self.path == "/bunny-403":
            body = b'<html><script src="/.bunny-shield/assets/shield-challenge.js"></script></html>'
            self.send_response(403)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        elif self.path == "/get_file/demo.mp4":
            self.send_response(302)
            self.send_header("Location", "https://cdn.example.net/stream/demo.mp4?token=abc")
        elif self.path == "/get_file/rate_limited.mp4":
            self.send_response(429)
            self.send_header("Retry-After", "45")
        elif self.path == "/hls/live.m3u8":
            body = b"#EXTM3U\n#EXT-X-VERSION:7\n#EXTINF:8.0,\nmaster0.m4s\n"
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        elif self.path == "/hls/dead.m3u8":
            body = b"<!doctype html><html><body>Not found</body></html>"
            self.send_response(404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        else:
            self.send_response(int(self.path.rsplit("/", 1)[1]))
            self.send_header("Retry-After", "60")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


class CrawlerProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = {}
        for index, relative in enumerate(SCRIPTS):
            spec = importlib.util.spec_from_file_location(
                "protocol_test_crawler_%d" % index, ROOT / relative)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls.modules[relative] = module
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), SourceHandler)
        cls.server.daemon_threads = True
        cls.server.requests = Counter()
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.base_url = "http://127.0.0.1:%d" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.server_thread.join(timeout=2)

    @contextmanager
    def crawler(self, module, config=None):
        feed = next(f["id"] for f in json.loads(module.CRAWLER_FEEDS) if f.get("default"))
        crawler_class = (module.Porn91ProtocolCrawler if hasattr(module, "Porn91ProtocolCrawler")
                         else module.Crawler)
        crawler = crawler_class(dict(feed_id=feed, config={"base_url": self.base_url, **(config or {})}))
        crawler.session.trust_env = False
        try:
            yield crawler
        finally:
            crawler.session.close()

    @staticmethod
    def deadline(module, scope="source"):
        when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=10)
        return module.CommandDeadline(when.isoformat(), scope)

    def fetch(self, crawler, module, path, scope):
        deadline = self.deadline(module, scope)
        if hasattr(crawler, "fetch_text"):
            return crawler.fetch_text(self.base_url + path, deadline, scope, self.base_url)
        return crawler.fetch_page(self.base_url + path, deadline, scope, self.base_url)

    def test_pagination_continues_after_duplicate_or_empty_page(self):
        for relative, module in self.modules.items():
            for middle in (["1", "2", "3"], []):
                with self.subTest(crawler=relative, middle=middle), self.crawler(module) as crawler:
                    rows = {1: ["1", "2", "3"], 2: middle, 3: ["2", "4", "5"]}
                    fetched = []

                    def fetch_page(url, *args):
                        page = int(url.rsplit("/", 1)[1])
                        fetched.append(page)
                        return '<div class="row no-videos" data-page="%d"></div>' % page

                    def parse_listing(text, *args):
                        page = int(re.search(r'data-page="(\d+)"', str(text))[1])
                        return [dict(id=i, viewkey=i, title="Video " + i,
                                     detail_url=self.base_url + "/detail/" + i) for i in rows[page]]

                    crawler.page_url = lambda page: self.base_url + "/page/" + str(page)
                    crawler.next_page = lambda text, page: page + 1 if page < 3 else None
                    if hasattr(crawler, "spider"):
                        crawler.fetch_page = fetch_page
                        crawler.spider.parse_list_page = parse_listing
                    else:
                        crawler.fetch_text = fetch_page
                        crawler.parse_listing = parse_listing

                    first = crawler.discover(None, 2, self.deadline(module))
                    self.assertEqual([i["source_id"] for i in first["items"]], ["1", "2"])
                    self.assertEqual(first["next_cursor"], "page:1:2")
                    self.assertEqual(first, crawler.discover(None, 2, self.deadline(module)))

                    tail = crawler.discover(first["next_cursor"], 2, self.deadline(module))
                    self.assertEqual([i["source_id"] for i in tail["items"]], ["3"])
                    self.assertEqual(tail["next_cursor"], "page:2:0")

                    empty = crawler.discover(tail["next_cursor"], 2, self.deadline(module))
                    self.assertEqual(empty, dict(items=[], next_cursor="page:3:0"))
                    self.assertEqual(empty, crawler.discover(tail["next_cursor"], 2, self.deadline(module)))

                    final = crawler.discover(empty["next_cursor"], 2, self.deadline(module))
                    self.assertEqual([i["source_id"] for i in final["items"]], ["4", "5"])
                    self.assertIsNone(final["next_cursor"])
                    self.assertEqual(final, crawler.discover(empty["next_cursor"], 2, self.deadline(module)))
                    self.assertEqual(fetched, [1, 2, 3])

    def test_http_errors_keep_operation_scope_without_automatic_retries(self):
        cases = (
            (401, "auth_required", False),
            (403, "auth_required", False),
            (404, "not_found", False),
            (410, "not_found", False),
            (429, "rate_limited", True),
            (500, "source_unavailable", True),
            (503, "source_unavailable", True),
        )
        for relative, module in self.modules.items():
            for scope in ("item", "source"):
                for status, code, retryable in cases:
                    with self.subTest(crawler=relative, scope=scope, status=status), self.crawler(module) as crawler:
                        path = "/status/%d" % status
                        before = self.server.requests[path]
                        with self.assertRaises(module.SourceError) as raised:
                            self.fetch(crawler, module, path, scope)
                        fields = raised.exception.fields
                        expected_scope = "source" if code in {"auth_required", "rate_limited"} else scope
                        self.assertEqual(fields["scope"], expected_scope)
                        self.assertEqual(fields["code"], code)
                        self.assertEqual(fields["retryable"], retryable)
                        if retryable:
                            self.assertEqual(fields["retry_after_seconds"], 60)
                        self.assertEqual(self.server.requests[path] - before, 1)

    def test_connection_and_redirect_failures_keep_operation_scope(self):
        for relative, module in self.modules.items():
            for scope in ("item", "source"):
                for path, count in (("/disconnect", 1), ("/redirect-loop", 11)):
                    with self.subTest(crawler=relative, scope=scope, path=path), self.crawler(module) as crawler:
                        before = self.server.requests[path]
                        with self.assertRaises(module.SourceError) as raised:
                            self.fetch(crawler, module, path, scope)
                        fields = raised.exception.fields
                        self.assertEqual(fields["scope"], scope)
                        self.assertEqual(fields["code"], "source_unavailable")
                        self.assertTrue(fields["retryable"])
                        self.assertEqual(self.server.requests[path] - before, count)

    def test_91porn_detail_preserves_signed_media_url(self):
        module = self.modules["91Porn/91Porn.py"]
        url = ("https://media.example//mp43/1257203.mp4"
               "?st=a%2Fb%2Bc%3D&e=1793719366&k=46c03b&f=x%26y%3Dz")
        source = '<source src="%s" type="video/mp4">' % url.replace("&", "&amp;")
        pages = {
            "strencode2": '<script>document.write(strencode2("%s"));</script>' % quote(source, safe=""),
            "source": "<video>" + source + "</video>",
            "plain_url": '<script>const media = "%s";</script>' % url,
        }
        with self.crawler(module) as crawler:
            for name, text in pages.items():
                with self.subTest(format=name):
                    detail = crawler.spider.parse_detail_page(text, self.base_url)
                    self.assertEqual(detail["video_url"], url)
                    self.assertEqual(detail["source_id"], "1257203")

    def test_91porn_resolve_preserves_signed_media_url(self):
        module = self.modules["91Porn/91Porn.py"]
        url = ("https://media.example//mp43/1257203.mp4"
               "?st=a%2Fb%2Bc%3D&e=1793719366&k=46c03b&f=x%26y%3Dz")
        source = "<source src='%s' type='video/mp4'>" % url
        text = ('<title>Test video - 91porn</title>'
                '<video><source src="https://ads.example/placeholder.mp4">'
                '<script>document.write(strencode2("%s"));</script></video>') % quote(source, safe="")
        candidate = dict(discovery_key="viewkey:test", source_id="test", locator=dict(viewkey="test"))
        with self.crawler(module) as crawler:
            crawler.fetch_page = Mock(return_value=text)
            crawler.metadata["test"] = dict(source_id="1257203")
            item = crawler.resolve(candidate, self.deadline(module, "item"))
            self.assertEqual(item["media"]["url"], url)
            self.assertEqual(item["source_id"], candidate["source_id"])
            self.assertEqual(item["title"], "Test video")

    def test_91porn_job_ignores_legacy_max_pages(self):
        module = self.modules["91Porn/91Porn.py"]
        for max_pages in (1, 2, 0, "legacy"):
            for feed_id, category in module.FEED_CATEGORIES.items():
                with self.subTest(max_pages=max_pages, feed=feed_id), self.crawler(module, {"max_pages": max_pages}) as crawler:
                    crawler.category = category
                    html = '<a href="v.php?category=%s&amp;page=10">Last page</a>' % category
                    self.assertEqual(crawler.next_page(html, 1), 2)
                    self.assertEqual(crawler.next_page(html, 9), 10)
                    self.assertIsNone(crawler.next_page(html, 10))

    def test_91porn_standalone_still_stops_at_max_pages(self):
        module = self.modules["91Porn/91Porn.py"]
        for max_pages in (1, 2):
            with self.subTest(max_pages=max_pages):
                spider = module.Porn91Spider(max_pages=max_pages, max_empty_pages=4, resume=False)
                try:
                    spider.log = lambda *args: None
                    spider.random_sleep = lambda *args: None
                    spider.fetch_page = Mock(return_value="<empty />")
                    spider.parse_list_page = Mock(return_value=[])
                    spider._save_results = Mock()
                    spider._print_summary = lambda: None
                    spider.crawl()
                    self.assertEqual(spider.fetch_page.call_count, max_pages)
                    spider._save_results.assert_called_once_with()
                finally:
                    spider.session.close()

    def test_copied_single_file_accepts_stop(self):
        with tempfile.TemporaryDirectory(prefix="crawler-protocol-test-") as temp:
            work = Path(temp)
            for relative, module in self.modules.items():
                with self.subTest(crawler=relative):
                    copied = work / Path(relative).name
                    shutil.copyfile(ROOT / relative, copied)
                    feed = next(f["id"] for f in json.loads(module.CRAWLER_FEEDS) if f.get("default"))
                    job = dict(protocol="crawler.v3", task_id="test-task", crawler_id="test-crawler",
                               feed_id=feed, work_dir=str(work), config={"base_url": self.base_url})
                    job_file = work / "job.json"
                    job_file.write_text(json.dumps(job), encoding="utf-8")
                    stop = dict(type="stop", request_id="test-stop", reason="any-reason",
                                deadline_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
                    result = subprocess.run(
                        [sys.executable, "-B", str(copied), "--job", str(job_file)],
                        cwd=work, input=json.dumps(stop) + "\n", capture_output=True,
                        encoding="utf-8", timeout=5)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(len(result.stdout.splitlines()), 1)
                    self.assertEqual(json.loads(result.stdout), dict(type="stopped", request_id="test-stop"))

    def test_fapnut_skips_sponsored_and_external_cards(self):
        module = self.modules["Fapnut/fapnut.py"]
        html = (
            '<article class="loop-video" data-post-id="101">'
            '<a href="/real-video/"><span class="entry-header">Real Video</span></a>'
            '<span class="duration">04:20</span></article>'
            '<article class="loop-video rtsc-sponsored-card" data-post-id="202">'
            '<a href="/sponsored-ad/"><span class="entry-header">Ad</span></a></article>'
            '<article class="loop-video" data-post-id="303">'
            '<a href="https://candyai.gg/home2?via=dalzn5"><span class="entry-header">External Ad</span></a></article>'
        )
        with self.crawler(module) as crawler:
            rows = crawler.parse_listing(module.BeautifulSoup(html, "html.parser"))
            self.assertEqual([r["id"] for r in rows], ["101"])
            self.assertEqual(rows[0]["duration_seconds"], 260)

    def test_truvaze_prefers_matching_source_id_media_and_extracts_metadata(self):
        module = self.modules["Truvaze/Truvaze.py"]
        detail_html = (
            '<html><head>'
            '<meta property="og:image" content="https://pbs.twimg.com/amplify_video_thumb/1/img/thumb.jpg"/>'
            '<meta property="og:description" content="Sample desc"/>'
            '</head><body>'
            '<h1>素人のX(Twitter)エロ動画（5:34） - X(Twitter)無料エロ動画保存ランキング</h1>'
            '<a href="https://video.twimg.com/amplify_video/99/vid/otherVideo.mp4">Related</a>'
            '<a href="https://video.twimg.com/amplify_video/1/vid/abc123.mp4?tag=29">Download</a>'
            '<a href="/category/amateur">#素人</a>'
            '</body></html>'
        )
        candidate = dict(
            discovery_key="detail:abc123",
            source_id="abc123",
            locator=dict(id="abc123", detail_url=self.base_url + "/movie/abc123"),
        )
        with self.crawler(module) as crawler:
            crawler.fetch_text = Mock(return_value=detail_html)
            item = crawler.resolve(candidate, self.deadline(module, "item"))
            self.assertEqual(item["media"]["url"], "https://video.twimg.com/amplify_video/1/vid/abc123.mp4?tag=29")
            self.assertEqual(item["media"]["headers"]["Referer"], "https://x.com/")
            self.assertEqual(item["media"]["headers"]["Origin"], "https://x.com")
            self.assertEqual(item["title"], "素人のX(Twitter)エロ動画（5:34）")
            self.assertEqual(item["duration_seconds"], 334)
            self.assertEqual(item["thumbnail"]["url"], "https://pbs.twimg.com/amplify_video_thumb/1/img/thumb.jpg")
            self.assertEqual(item["description"], "Sample desc")

    def test_baddiesonly_resolves_get_file_redirect_to_cdn(self):
        module = self.modules["BaddiesOnly/BaddiesOnly.py"]
        detail_html = (
            '<html><head><meta property="og:title" content="Demo Title - BaddiesOnly.tv"/></head>'
            '<body><script>var flashvars = {video_url: "' + self.base_url + '/get_file/demo.mp4", '
            'video_url_text: "1080p"};</script></body></html>'
        )
        candidate = dict(
            discovery_key="detail:24018",
            source_id="24018",
            locator=dict(id="24018", detail_url=self.base_url + "/videos/24018/demo/"),
        )
        with self.crawler(module) as crawler:
            crawler.fetch_text = Mock(return_value=detail_html)
            item = crawler.resolve(candidate, self.deadline(module, "item"))
            self.assertEqual(item["media"]["url"], "https://cdn.example.net/stream/demo.mp4?token=abc")
            self.assertEqual(item["title"], "Demo Title")

    def test_91porn_cloudflare_403_and_cookie_isolation(self):
        module = self.modules["91Porn/91Porn.py"]
        with self.crawler(module, {"cookie": "cf_clearance=secret"}) as crawler:
            with self.assertRaises(module.SourceError) as raised:
                crawler.fetch_page(self.base_url + "/cf-403", self.deadline(module, "source"), "source", self.base_url)
            self.assertEqual(raised.exception.fields["code"], "auth_required")
            self.assertIn("Cloudflare", raised.exception.fields["message"])
            external = crawler.media_object("https://cdn.other-host.example/video.mp4", self.base_url)
            self.assertNotIn("Cookie", external["headers"])
            same_site = crawler.media_object(self.base_url + "/video.mp4", self.base_url)
            self.assertIn("Cookie", same_site["headers"])

    def test_memojav_supports_multiple_feeds_and_cleans_title(self):
        module = self.modules["MemoJav/MemoJav.py"]
        feeds = {f["id"] for f in json.loads(module.CRAWLER_FEEDS)}
        self.assertTrue({"milf", "best", "4k", "home"}.issubset(feeds))
        crawler = module.Crawler(dict(feed_id="4k", config={"base_url": self.base_url}))
        try:
            self.assertEqual(crawler.page_url(1), self.base_url + "/categories/4k")
            self.assertEqual(crawler.page_url(2), self.base_url + "/categories/4k/page-2")
        finally:
            crawler.session.close()
        best = module.Crawler(dict(feed_id="best", config={"base_url": self.base_url}))
        try:
            self.assertEqual(best.page_url(1), self.base_url + "/best/")
            self.assertEqual(best.page_url(2), self.base_url + "/best/page-2")
        finally:
            best.session.close()

    def test_memojav_verifies_hls_and_skips_encoding_without_retry(self):
        module = self.modules["MemoJav/MemoJav.py"]
        with self.crawler(module) as crawler:
            crawler.verify_media_url(self.base_url + "/hls/live.m3u8", "hls", self.base_url, self.deadline(module, "item"))
            with self.assertRaises(module.SourceError) as dead:
                crawler.verify_media_url(self.base_url + "/hls/dead.m3u8", "hls", self.base_url, self.deadline(module, "item"))
            self.assertEqual(dead.exception.fields["scope"], "item")
            self.assertEqual(dead.exception.fields["code"], "not_found")
            self.assertFalse(dead.exception.fields["retryable"])

            responses = [
                '<html><head><meta property="og:title" content="NSFS-477 - MemoJav"/></head><body><iframe class="responsive-iframe" src="/embed/NSFS-477"></iframe></body></html>',
                "<html></html>",
                'for (;;);{"type":"encoding","success":true}',
            ]
            crawler.fetch_text = Mock(side_effect=responses)
            with self.assertRaises(module.SourceError) as enc:
                crawler.resolve_detail("NSFS-477", self.base_url + "/video/NSFS-477", self.deadline(module, "item"))
            self.assertEqual(enc.exception.fields["scope"], "item")
            self.assertEqual(enc.exception.fields["code"], "not_found")
            self.assertFalse(enc.exception.fields["retryable"])

    def test_baddiesonly_normalizes_origin_thumbnail_and_propagates_redirect_errors(self):
        module = self.modules["BaddiesOnly/BaddiesOnly.py"]
        self.assertEqual(
            module.Crawler.normalize_thumbnail_url("https://baddiesonly.tv/contents/videos_screenshots/24000/24027/preview.jpg"),
            "http://baddiesonly.tv/contents/videos_screenshots/24000/24027/preview.jpg",
        )
        self.assertEqual(
            module.Crawler.normalize_thumbnail_url("https://cdn.example.net/thumb.jpg"),
            "https://cdn.example.net/thumb.jpg",
        )
        with self.crawler(module) as crawler:
            with self.assertRaises(module.SourceError) as raised:
                crawler.resolve_media_redirect(self.base_url + "/get_file/rate_limited.mp4", self.deadline(module, "item"), self.base_url)
            self.assertEqual(raised.exception.fields["scope"], "source")
            self.assertEqual(raised.exception.fields["code"], "rate_limited")
            self.assertTrue(raised.exception.fields["retryable"])
            self.assertEqual(raised.exception.fields["retry_after_seconds"], 45)

    def test_pimpbunny_extracts_astro_island_sources_and_bunny_shield(self):
        module = self.modules["Pimpbunny/Pimpbunny.py"]
        props = json.dumps({
            "videoId": [0, 205217],
            "initialSource": [0, "https://pimpbunny.com/get_video/42/hash/205217_720p.mp4/?v-acctoken=tok720"],
            "sources": [1, [
                [0, {"name": [0, "1080p"], "quality": [0, "hd"], "src": [0, "https://pimpbunny.com/get_video/42/hash/205217_1080p.mp4/?v-acctoken=tok1080"]}],
                [0, {"name": [0, "720p"], "quality": [0, "hd"], "src": [0, "https://pimpbunny.com/get_video/42/hash/205217_720p.mp4/?v-acctoken=tok720"]}],
            ]],
            "models": [1, [[0, {"name": [0, "Hannah Owo"]}]]],
        })
        detail_html = (
            '<html><head>'
            '<meta property="og:title" content="Demo Clip | PimpBunny"/>'
            '<meta property="og:image" content="https://pimpbunny.com/thumb.jpg"/>'
            '<meta property="og:description" content="Sample description"/>'
            '</head><body>'
            '<astro-island component-url="/_astro/OpenPlayer.js" props=\'' + props + '\'></astro-island>'
            '</body></html>'
        )
        candidate = dict(
            discovery_key="detail:demo-clip",
            source_id="demo-clip",
            locator=dict(id="demo-clip", detail_url=self.base_url + "/videos/demo-clip/"),
        )
        with self.crawler(module, {"cookie": "pb=secret"}) as crawler:
            crawler.fetch_text = Mock(return_value=detail_html)
            item = crawler.resolve(candidate, self.deadline(module, "item"))
            self.assertEqual(item["media"]["url"], "https://pimpbunny.com/get_video/42/hash/205217_1080p.mp4/?v-acctoken=tok1080")
            self.assertEqual(item["title"], "Demo Clip")
            self.assertEqual(item["author"], "Hannah Owo")
            self.assertEqual(item["thumbnail"]["url"], "https://pimpbunny.com/thumb.jpg")
            self.assertNotIn("Cookie", crawler.media_object("https://other.example/v.mp4", self.base_url)["headers"])

        with self.crawler(module) as crawler:
            with self.assertRaises(module.SourceError) as shield:
                crawler.fetch_text(self.base_url + "/bunny-403", self.deadline(module, "source"), "source", self.base_url)
            self.assertEqual(shield.exception.fields["code"], "auth_required")
            self.assertIn("Bunny Shield", shield.exception.fields["message"])

    def test_91pinse_cleans_title_and_kanav_category_feeds(self):
        pinse = self.modules["91Pinse/91Pinse.py"]
        with self.crawler(pinse) as crawler:
            crawler.fetch_text = Mock(side_effect=[
                '<html><head><meta property="og:title" content="测试视频 - 91PinSe"/></head><body></body></html>',
                '{"url":"https://cdn.example/video/pl.m3u8"}',
            ])
            cand = dict(discovery_key="detail:123", source_id="123", locator=dict(id="123", detail_url=self.base_url + "/v/123"))
            item = crawler.resolve(cand, self.deadline(pinse, "item"))
            self.assertEqual(item["title"], "测试视频")
            self.assertEqual(item["media"]["url"], "https://cdn.example/video/pl.m3u8")

        kanav = self.modules["Kanav/kanav.py"]
        feeds = {f["id"] for f in json.loads(kanav.CRAWLER_FEEDS)}
        self.assertTrue({"latest", "hot", "chinese-sub", "domestic", "tanhua"}.issubset(feeds))
        sub = kanav.Crawler(dict(feed_id="chinese-sub", config={"base_url": self.base_url}))
        try:
            self.assertEqual(sub.page_url(1), self.base_url + "/index.php/vod/show/id/1.html")
            self.assertEqual(sub.page_url(2), self.base_url + "/index.php/vod/show/id/1/page/2.html")
        finally:
            sub.session.close()


if __name__ == "__main__":
    unittest.main()
