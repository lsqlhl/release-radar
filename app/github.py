"""GitHub API 客户端。

要点：
- 认证：配置 GITHUB_TOKEN 后为 5000 次/小时；未认证仅 60 次/小时。
- 条件请求：带 If-None-Match(ETag)，命中 304 时不计入每小时配额，
  因此绝大多数轮询成本趋近于 0，只有真正出现新内容时才消耗配额。
"""
import httpx


class GithubClient:
    def __init__(self, token: str, api_base: str):
        self.api = api_base
        self.headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "release-radar/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self._client = None
        # 最近一次响应的配额信息（用于面板展示与自我保护）
        self.remaining = None
        self.limit = None
        self.reset = None

    async def start(self):
        self._client = httpx.AsyncClient(timeout=20.0, follow_redirects=True)

    async def stop(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    def set_token(self, token: str):
        """页面保存新 Token 后热更新（无需重启）。"""
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        else:
            self.headers.pop("Authorization", None)

    @property
    def has_token(self) -> bool:
        return "Authorization" in self.headers

    def _absorb_quota(self, r: httpx.Response):
        self.remaining = r.headers.get("x-ratelimit-remaining")
        self.limit = r.headers.get("x-ratelimit-limit")
        self.reset = r.headers.get("x-ratelimit-reset")

    async def _get(self, url, etag=None):
        headers = dict(self.headers)
        if etag:
            headers["If-None-Match"] = etag
        r = await self._client.get(url, headers=headers)
        self._absorb_quota(r)
        return r

    async def iter_starred(self):
        """迭代当前账号的全部星标仓库（需要 token），带 starred_at（星标时间）。"""
        page = 1
        headers = {**self.headers, "Accept": "application/vnd.github.star+json"}
        while True:
            r = await self._client.get(
                f"{self.api}/user/starred?per_page=100&page={page}", headers=headers
            )
            self._absorb_quota(r)
            if r.status_code == 401:
                raise RuntimeError("GitHub token 无效（401），请检查 Token")
            if r.status_code == 403:
                raise RuntimeError("GitHub 限流或权限不足（403）")
            r.raise_for_status()
            items = r.json()
            if not items:
                break
            for it in items:
                repo = it.get("repo") or it
                yield {
                    "full_name": repo["full_name"],
                    "description": (repo.get("description") or "")[:500],
                    "html_url": repo.get("html_url") or f"https://github.com/{repo['full_name']}",
                    "starred_at": (it.get("starred_at") or "").strip(),
                    "stars": int(repo.get("stargazers_count") or 0),
                    "pushed_at": (repo.get("pushed_at") or "").strip(),
                }
            if len(items) < 100:
                break
            page += 1

    async def get_repo(self, full_name):
        """校验并获取仓库基本信息（手动添加仓库用）。"""
        r = await self._get(f"{self.api}/repos/{full_name}")
        if r.status_code == 200:
            d = r.json()
            return "ok", {
                "full_name": d["full_name"],
                "description": (d.get("description") or "")[:500],
                "html_url": d.get("html_url", ""),
                "stars": int(d.get("stargazers_count") or 0),
                "pushed_at": (d.get("pushed_at") or "").strip(),
            }
        if r.status_code == 404:
            return "not_found", None
        return f"http_{r.status_code}", None

    async def get_releases(self, full_name, etag=None):
        """返回 (status, releases, new_etag)。

        status: ok / not_modified / no_releases / not_found / auth / rate_limited / http_xxx
        """
        r = await self._get(f"{self.api}/repos/{full_name}/releases?per_page=5", etag)
        etag_new = r.headers.get("etag")
        if r.status_code == 304:
            return "not_modified", None, etag_new
        if r.status_code == 200:
            rels = [x for x in r.json() if not x.get("draft")]
            if not rels:
                return "no_releases", [], etag_new
            return "ok", rels, etag_new
        if r.status_code == 404:
            return "not_found", None, etag_new
        if r.status_code == 401:
            return "auth", None, etag_new
        if r.status_code == 403:
            return "rate_limited", None, etag_new
        return f"http_{r.status_code}", None, etag_new
