"""定时任务：星标同步、发布检查、汇总推送。"""
import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from . import db, notify, translate
from .config import ENV
from .tzutil import local_tz, now_iso

log = logging.getLogger("release-radar")

NOTIFIED_PENDING = 0
NOTIFIED_SENT = 1
NOTIFIED_FAILED = 2
NOTIFIED_BASELINE = 3
NOTIFIED_STALE = 4   # 被同仓库更新的版本覆盖，不再推送


def parse_digest_times(s: str):
    """'08:00,20:00' -> ('8,20', '0,0')；非法输入回退默认 08:00/20:00。"""
    hours, minutes = [], []
    for part in (s or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            h, m = part.split(":")
            hh, mm = int(h), int(m)
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                hours.append(hh)
                minutes.append(mm)
        except Exception:
            continue
    if not hours:
        return "8,20", "0,0"
    return ",".join(str(h) for h in sorted(set(hours))), ",".join(str(m) for m in sorted(set(minutes)))


def build_scheduler(state) -> AsyncIOScheduler:
    tz = local_tz()
    s = db.get_settings()
    sched = AsyncIOScheduler(
        timezone=tz,
        # 错过触发（执行器被占）时，在宽限期内仍补跑而不是丢弃
        job_defaults={
            "misfire_grace_time": 3600,   # 允许 1 小时内补跑
            "coalesce": True,             # 多次错过只补跑一次
            "max_instances": 1,
        },
    )
    sched.add_job(
        sync_starred_job,
        IntervalTrigger(minutes=max(5, int(s["star_sync_interval_min"]))),
        args=[state],
        id="sync_starred",
        max_instances=1,
        coalesce=True,
    )
    sched.add_job(
        check_releases_job,
        IntervalTrigger(minutes=max(1, int(s["check_interval_min"]))),
        args=[state],
        id="check",
        max_instances=1,
        coalesce=True,
    )
    h, m = parse_digest_times(s["digest_times"])
    sched.add_job(
        digest_job,
        CronTrigger(hour=h, minute=m, timezone=tz),
        args=[state],
        id="digest",
        misfire_grace_time=3600,   # 定时汇总绝不允许因执行器瞬忙而被丢弃
        max_instances=1,
        coalesce=True,
    )
    return sched


def reschedule(state):
    """设置变更后即时生效（检查间隔 / 星标同步间隔 / 汇总时间）。"""
    sched = state["sched"]
    s = db.get_settings()
    tz = local_tz()
    sched.reschedule_job("check", trigger=IntervalTrigger(minutes=max(1, int(s["check_interval_min"]))))
    sched.reschedule_job("sync_starred", trigger=IntervalTrigger(minutes=max(5, int(s["star_sync_interval_min"]))))
    h, m = parse_digest_times(s["digest_times"])
    sched.reschedule_job("digest", trigger=CronTrigger(hour=h, minute=m, timezone=tz))


async def sync_starred_job(state):
    gh = state["gh"]
    if not gh.has_token:
        log.warning("未配置 GITHUB_TOKEN，跳过星标同步（手动添加的仓库仍会被监控）")
        return {"ok": False, "msg": "未配置 GitHub Token，无法同步星标"}
    try:
        count = 0
        async for item in gh.iter_starred():
            db.upsert_starred_repo(item)
            count += 1
        db.set_meta("last_star_sync", now_iso())
        db.set_meta("last_star_sync_error", "")
        log.info("星标同步完成：%d 个仓库", count)
        return {"ok": True, "msg": f"同步完成，共 {count} 个星标仓库"}
    except Exception as e:
        log.error("星标同步失败：%s", e)
        db.set_meta("last_star_sync_error", str(e)[:300])
        return {"ok": False, "msg": f"同步失败：{e}"}


async def check_releases_job(state):
    try:
        return await check_releases(state)
    except Exception as e:
        log.exception("发布检查异常: %s", e)
        return {"ok": False, "msg": f"检查异常：{e}"}


async def check_releases(state):
    gh = state["gh"]
    s = db.get_settings()
    include_pre = str(s.get("include_prerelease", "0")) == "1"
    # 配额自我保护：剩余低于阈值时本轮跳过（304 不扣配额，正常很难触底）；阈值 0 = 关闭
    guard_min = ENV.quota_guard_min
    if guard_min > 0 and gh.remaining is not None:
        try:
            if int(gh.remaining) < guard_min:
                log.warning("GitHub 配额不足（剩余 %s < %s），本轮检查跳过", gh.remaining, guard_min)
                return
        except (TypeError, ValueError):
            pass
    repos = db.check_repos()
    if not repos:
        db.set_meta("last_full_check", now_iso())
        return
    sem = asyncio.Semaphore(6)

    async def one(repo):
        async with sem:
            try:
                return await process_repo(state, repo, include_pre)
            except Exception as e:
                log.warning("检查 %s 失败: %s", repo["full_name"], e)
                return 0

    results = await asyncio.gather(*(one(r) for r in repos))
    new_total = sum(int(x or 0) for x in results)
    db.set_meta("last_full_check", now_iso())
    msg = f"检查完成：{len(repos)} 个仓库，发现 {new_total} 个新版本"
    if new_total:
        msg += "，已实时推送" if str(s.get("mode", "realtime")) == "realtime" else "，等待下次汇总推送"
    return {"ok": True, "msg": msg}


async def process_repo(state, repo, include_pre):
    gh = state["gh"]
    s = db.get_settings()
    status, rels, etag = await gh.get_releases(repo["full_name"], repo["etag"])
    if status == "not_modified":
        db.update_check_state(repo["id"], repo["latest_tag"], etag or repo["etag"])
        return
    if status != "ok":
        db.update_check_state(repo["id"], repo["latest_tag"], etag or repo["etag"])
        return
    rels = [r for r in rels if not r.get("draft") and (include_pre or not r.get("prerelease"))]
    if not rels:
        db.update_check_state(repo["id"], repo["latest_tag"], etag or repo["etag"])
        return

    rels.sort(key=lambda r: r.get("published_at") or "")
    latest = rels[-1]
    latest_tag = latest.get("tag_name") or latest.get("name") or ""

    new_count = 0
    first_time = not repo["latest_tag"]
    if first_time:
        # 基线：首次发现该仓库只记录当前最新一版，不轰炸历史
        baseline_state = NOTIFIED_PENDING if str(s.get("baseline_notify", "0")) == "1" else NOTIFIED_BASELINE
        if latest_tag:
            db.insert_release(repo, {**latest, "tag_name": latest_tag}, baseline_state)
        db.update_check_state(repo["id"], latest_tag, etag)
        if str(s.get("baseline_notify", "0")) == "1":
            await _notify_pending(state, repo, s)
        return 0

    for r in rels:
        tag = r.get("tag_name") or r.get("name") or ""
        if not tag or tag == repo["latest_tag"]:
            continue
        if db.insert_release(repo, {**r, "tag_name": tag}, NOTIFIED_PENDING):
            new_count += 1
            log.info("%s 发现新版本 %s", repo["full_name"], tag)
    db.update_check_state(repo["id"], latest_tag, etag)
    await _notify_pending(state, repo, s)
    return new_count


async def _notify_pending(state, repo, s):
    """实时模式（或重点仓库）逐条推送；汇总模式留给 digest_job。"""
    pending = db.pending_releases(repo["id"])
    if not pending:
        return
    realtime = str(s.get("mode", "realtime")) == "realtime" or bool(repo.get("pinned"))
    if not realtime:
        return
    for rel in pending:
        msg = notify.build_release_message(repo, rel, s)
        results = await state["notifier"].send_all(msg)
        ok_any = any(ok for _, ok, _ in results)
        db.mark_notified([rel["id"]], NOTIFIED_SENT if ok_any else NOTIFIED_FAILED)
        for ch, ok, detail in results:
            db.add_history(repo["full_name"], rel["tag_name"], ch, "sent" if ok else "fail", "" if ok else detail)


async def digest_job(state):
    try:
        return await run_digest(state)
    except Exception as e:
        log.exception("汇总推送异常: %s", e)
        return {"ok": False, "msg": f"汇总异常：{e}"}


async def run_digest(state):
    s = db.get_settings()
    # 同仓库积压的旧版本先标记为「已被覆盖」（digest_pending 只取每仓最新一条）
    for rid in {r["repo_id"] for r in db.digest_pending()}:
        latest_id = db.q1(
            "SELECT id FROM releases WHERE repo_id=? AND notified=0 ORDER BY id DESC LIMIT 1",
            (rid,),
        )["id"]
        stale = db.q(
            "SELECT id FROM releases WHERE repo_id=? AND notified=0 AND id<>?",
            (rid, latest_id),
        )
        if stale:
            db.mark_notified([x["id"] for x in stale], NOTIFIED_STALE)
    rows = db.digest_pending()
    if not rows:
        db.set_meta("last_digest", now_iso())
        db.set_meta("last_digest_count", "0")
        return {"ok": True, "msg": "汇总完成：暂无待推送的新版本"}

    # 版本变更（v旧→v新）
    prev = db.prev_tags([r["repo_id"] for r in rows])
    for r in rows:
        r["prev_tag"] = prev.get(r["repo_id"], "")

    # 英文日志翻译（受设置开关控制，失败回退原文）。
    # 只翻译「实际展示的截断文本」，避免为完整长日志浪费翻译额度
    if str(s.get("translate_enabled", "1")) == "1":
        max_lines = max(3, min(8, int(s.get("changelog_max_lines", 12) or 12)))
        for r in rows:
            cleaned = notify.md_to_text(r.get("body") or "")
            if not cleaned or translate.is_mostly_cjk(cleaned):
                continue
            # 文件模式下写入完整文档，翻译全文；文本模式只翻译展示部分
            shown = cleaned if str(s.get("digest_as_file", "1")) == "1" else notify.truncate_lines(cleaned, max_lines)
            try:
                r["body"] = await translate.translate_text(shown)
            except Exception as e:
                log.warning("翻译 %s 日志失败（回退原文）: %s", r.get("full_name"), e)

    ok_any = False
    sent_pages = 0
    as_file = str(s.get("digest_as_file", "1")) == "1"
    if as_file:
        # 文件模式：明细 → .md 文件消息；总览 → 文本消息（文件之后发送）
        doc = notify.build_digest_file(rows, s, batch_label=f"共 {len(rows)} 个新版本")
        notifier = state["notifier"]
        file_chans = [n for n, ch in notifier.channels.items() if hasattr(ch, "send_file")]
        text_chans = [n for n in notifier.channels if n not in file_chans]
        if file_chans:
            for n in file_chans:
                try:
                    await notifier.channels[n].send_file(doc)
                    ok_any = True
                    db.add_history("*(汇总 文件)*", f"{len(rows)} 个版本", n, "sent", doc["filename"])
                except Exception as e:
                    db.add_history("*(汇总 文件)*", f"{len(rows)} 个版本", n, "fail", str(e)[:300])
            sent_pages += 1
        # 不支持文件的通道：回退为完整文本分页
        if text_chans:
            fallback = notify.build_digest_message(rows, s)
            for i, part in enumerate(fallback["parts"], 1):
                if i > 1 or file_chans:
                    await asyncio.sleep(2.5)
                for n in text_chans:
                    try:
                        await notifier.channels[n].send(part)
                        ok_any = True
                        db.add_history(f"*(汇总 {part.get('label', i)})*", f"{len(rows)} 个版本", n, "sent", "")
                    except Exception as e:
                        db.add_history(f"*(汇总 {part.get('label', i)})*", f"{len(rows)} 个版本", n, "fail", str(e)[:300])
                sent_pages += 1
        # 总览文本（最后发送）
        ov = notify.build_digest_overview(rows, s)
        for i, part in enumerate(ov["parts"], 1):
            if sent_pages > 0 or i > 1:
                await asyncio.sleep(2.5)
            results = await notifier.send_all(part)
            ok_any = ok_any or any(ok for _, ok, _ in results)
            for ch, ok, detail in results:
                db.add_history(f"*(汇总 {part['label']})*", f"{len(rows)} 个版本", ch, "sent" if ok else "fail", "" if ok else detail)
            sent_pages += 1
    else:
        msg = notify.build_digest_message(rows, s)
        parts = msg["parts"]
        for i, part in enumerate(parts, 1):
            if i > 1:
                await asyncio.sleep(2.5)   # 页间留间隔：避免企微投递队列重排导致乱序
            results = await state["notifier"].send_all(part)
            ok_any = ok_any or any(ok for _, ok, _ in results)
            for ch, ok, detail in results:
                db.add_history(
                    f"*(汇总 {part.get('label', str(i))})*", f"{len(rows)} 个版本",
                    ch, "sent" if ok else "fail", "" if ok else detail,
                )
            sent_pages += 1
    if ok_any:
        db.mark_notified([r["id"] for r in rows], NOTIFIED_SENT)
    db.set_meta("last_digest", now_iso())
    db.set_meta("last_digest_count", str(len(rows)))
    mode_txt = "文件+总览" if as_file else "文本分页"
    if ok_any:
        return {"ok": True, "msg": f"汇总完成：{len(rows)} 个新版本，{mode_txt}共 {sent_pages} 条消息已推送"}
    return {"ok": False, "msg": "汇总完成，但所有渠道发送失败（详情见历史页）"}
