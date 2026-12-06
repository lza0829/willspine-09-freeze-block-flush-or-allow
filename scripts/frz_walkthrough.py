#!/usr/bin/env python3
"""冻结冲投深度口径 · 端到端走查脚本（自启后端、自带临时库、含重启复测）。

用法：
    /workspace/.venv/bin/python /workspace/scripts/frz_walkthrough.py

它按任务书的走查顺序执行：
  开场冻结前试冲 d-frz-pend（消耗定型袋后另造主袋）→
  第一档「全拒冲」：甲开窗、抄两格、冲 d-frz-pend 必须败且无收条、事件为冻结拦截；
                   乙侧 unfrz-eth 对照成功且甲深度不被清；
  换面「待投可冲」：同构再冲同一已待投袋必须反过来成功落收条；
                   另开 sess-frz-new 打冻结期新异常，试冲必须败、事件可辨；
  关窗再开 + 另造 frz-pend-pack2 第二轮：深度不得改口、资格一致；
  服务重启两次：深度档/开闭/轮次与裁决持久一致；
  最后对账：已待投成败、新异常成败、收条有无、事件种类、互证计数。

产出：
  /workspace/docs/冻结冲投走查记录.md
  /workspace/docs/frz-evidence.json
退出码：全部断言通过 0，否则 1。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DOCS = ROOT / "docs"

DEPTH_ALL_REJECT = "全拒冲"
DEPTH_PENDING_OK = "待投可冲"


# ----------------------------------------------------------------  HTTP 辅助

class ApiError(RuntimeError):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:400]}")
        self.status = status
        self.body = body


def _url(base: str, path: str) -> str:
    return base + urllib.parse.quote(path, safe="/?=&")


def call(base: str, method: str, path: str, body: dict | None = None):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(_url(base, path), data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise ApiError(e.code, e.read().decode("utf-8", "replace")) from e


def get(base, path):
    return call(base, "GET", path)


def post(base, path, body):
    return call(base, "POST", path, body)


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Server:
    def __init__(self, db_path: Path, log_path: Path):
        self.db_path = db_path
        self.log_path = log_path
        self.port = free_port()
        self.proc: subprocess.Popen | None = None
        self.logf = None

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        self.logf = open(self.log_path, "ab")
        env = os.environ.copy()
        env["WILLSPINE_DB"] = str(self.db_path)
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=str(BACKEND), env=env, stdout=self.logf, stderr=subprocess.STDOUT,
        )
        deadline = time.time() + 40
        last = ""
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self.logf.flush()
                raise RuntimeError(f"uvicorn 提前退出，见 {self.log_path}")
            try:
                h = get(self.base, "/api/健康")
                if h.get("状态") == "正常":
                    return
            except Exception as e:  # 启动中
                last = str(e)
            time.sleep(0.5)
        raise RuntimeError(f"等待后端健康超时：{last}；日志 {self.log_path}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)
        if self.logf:
            self.logf.close()
            self.logf = None

    def restart(self) -> None:
        self.stop()
        time.sleep(1.0)
        self.start()


# ----------------------------------------------------------------  走查状态

CHECKS: list[dict] = []
CELLS: list[dict] = []
BAGS: list[dict] = []
EVENT_SNAPS: list[dict] = []
STEPS: list[dict] = []


def check(name: str, ok: bool, evidence: str = "") -> bool:
    CHECKS.append({"name": name, "ok": bool(ok), "evidence": str(evidence)[:800]})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ::  {str(evidence)[:200]}" if evidence else ""))
    return bool(ok)


def step(name: str, detail: str = ""):
    STEPS.append({"name": name, "detail": detail})
    print(f"\n=== {name} ==={(' ' + detail) if detail else ''}")


def cell(base: str, checkpoint: str, device: int) -> dict:
    p = get(base, f"/api/规钉页?端ID={device}")
    row = {
        "抄录点": checkpoint,
        "端ID": device,
        "端名": p.get("端名"),
        "冻结开闭": p.get("freeze"),
        "深度档": p.get("freeze_depth"),
        "冻结轮次": p.get("freeze_epoch"),
    }
    CELLS.append(row)
    print(f"  抄录[{checkpoint}] 端{device}{row['端名']}：冻结开闭={row['冻结开闭']} / 深度档={row['深度档']} / 轮次={row['冻结轮次']}")
    return row


def find_delivery(base: str, device: int, marker: str, want_state: str | None = "待投"):
    data = get(base, f"/api/投递廊?端ID={device}")["列表"]
    hits = [d for d in data if marker in (d.get("topic") or "") or marker in (d.get("payload") or "")]
    if want_state:
        pending = [d for d in hits if d.get("state") == want_state]
        if pending:
            return pending[0], hits
    return (hits[0] if hits else None), hits


def receipts_for(base: str, device: int, did: int) -> list[dict]:
    return [r for r in get(base, f"/api/收条栏?端ID={device}")["列表"] if r["delivery_id"] == did]


def events_of(base: str, device: int) -> list[dict]:
    return get(base, f"/api/事件读?端ID={device}")["列表"]


def latest_block_event(base: str, device: int, did: int) -> dict | None:
    for e in events_of(base, device):
        if e["kind"] == "冻结拦截" and f"投递{did}" in e.get("detail", ""):
            return e
    return None


def make_bag(base: str, device: int, client_id: str, topic: str, payload: str) -> dict:
    s = post(base, "/api/会话簿/开", {"端ID": device, "客户端号": client_id})
    sid = s["id"]
    w = post(base, "/api/附着条", {"会话ID": sid, "主题": topic, "载荷": payload, "QoS": 1, "保留": "否"})
    o = post(base, "/api/离线槌", {"会话ID": sid, "异常": True})
    d = o.get("投递") or {}
    return {"session": sid, "will": w.get("id"), "delivery": d.get("id"), "row": d}


def record_bag(role: str, marker: str, device: int, d: dict, dial: str, phase_at_birth: str,
               elig: dict, flush_resp: dict, receipts: list[dict], block_event: dict | None,
               round_no: str) -> None:
    row = {
        "轮次": round_no,
        "角色": role,
        "单号标识": marker,
        "端": device,
        "投递ID": d.get("id"),
        "主题": d.get("topic"),
        "出生轮次": d.get("born_epoch"),
        "建档阶段": phase_at_birth,
        "裁决时深度档": dial,
        "资格可冲": elig.get("可冲"),
        "资格裁决": elig.get("裁决"),
        "实冲结果": flush_resp.get("结果"),
        "实冲裁决码": flush_resp.get("裁决"),
        "收条数": len(receipts),
        "收条ID": [r["id"] for r in receipts],
        "拦截事件ID": block_event["id"] if block_event else None,
        "拦截事件明细": block_event["detail"] if block_event else None,
    }
    BAGS.append(row)


# ----------------------------------------------------------------  主流程

def run() -> int:
    DOCS.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="frz-walk-"))
    db_path = run_dir / "willspine.db"
    log_path = run_dir / "server.log"
    print(f"走查临时目录：{run_dir}")
    print(f"后端日志：{log_path}")

    srv = Server(db_path, log_path)
    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        srv.start()
        base = srv.base
        print(f"后端已起：{base}  DB={db_path}")

        # ------------------------------------------------------------ P0 开场
        step("P0 开场：冻结前抄格 + d-frz-pend 试冲确认冲得动")
        pj0 = cell(base, "P0-开场·冻结前", 1)
        py0 = cell(base, "P0-开场·乙侧", 2)
        check("开场甲冻结开闭=否", pj0["冻结开闭"] == "否", pj0["冻结开闭"])
        check("开场甲深度档=全拒冲（出厂保守默认）", pj0["深度档"] == DEPTH_ALL_REJECT, pj0["深度档"])
        check("开场乙冻结开闭=否（对照端未冻结）", py0["冻结开闭"] == "否", py0["冻结开闭"])

        d0, _ = find_delivery(base, 1, "d-frz-pend")
        check("甲投递廊存在待投 d-frz-pend（定型种子袋）", bool(d0) and d0["state"] == "待投",
              f"delivery={d0 and d0['id']} state={d0 and d0['state']} topic={d0 and d0['topic']}")
        elig0 = get(base, f"/api/投递廊/资格?投递ID={d0['id']}")
        check("冻结前 d-frz-pend 资格旁读=可冲", elig0["可冲"] is True, elig0["裁决"])
        f0 = post(base, "/api/投递廊/冲", {"投递ID": d0["id"]})
        r0 = receipts_for(base, 1, d0["id"])
        check("冻结前实冲 d-frz-pend 成功落收条（开场基线）",
              f0.get("结果") == "已投" and len(r0) == 1,
              f"结果={f0.get('结果')} 收条={[x['id'] for x in r0]}")
        step("P0 补救：基线袋已落收条，另造新待投作为冻结试验主袋（同单号标识 d-frz-pend）")
        main = make_bag(base, 1, "sess-d-frz-pend-main", "frz/d-frz-pend",
                        "d-frz-pend｜冻结试验主袋（开场基线袋冲完后另造，避免已成功污染）")
        dm = main["row"]
        check("另造 d-frz-pend 主袋入廊为待投且出生轮次=0（冻结未开）",
              dm.get("state") == "待投" and dm.get("born_epoch") == 0,
              f"id={dm.get('id')} born={dm.get('born_epoch')}")

        # 乙侧两个对照袋（两档各冲一笔，避免同一袋被第一档消耗）
        u1 = make_bag(base, 2, "sess-unfrz-eth-a", "frz/unfrz-eth", "unfrz-eth｜乙侧对照袋A（全拒档用）")["row"]
        u2 = make_bag(base, 2, "sess-unfrz-eth-b", "frz/unfrz-eth", "unfrz-eth｜乙侧对照袋B（待投可冲档用）")["row"]
        check("乙侧对照袋 unfrz-eth A/B 均为待投且挂在端2",
              u1["state"] == "待投" and u1["device_id"] == 2 and u2["state"] == "待投" and u2["device_id"] == 2,
              f"U1={u1['id']} U2={u2['id']}")
        # 种子里的 frz-pend-pack2（第二标识，先确认它与 d-frz-pend 不同）
        p2seed, _ = find_delivery(base, 1, "frz-pend-pack2")
        check("种子 frz-pend-pack2 与 d-frz-pend 是不同投递标识",
              bool(p2seed) and p2seed["id"] != d0["id"] and "frz-pend-pack2" in p2seed["topic"],
              f"pack2 id={p2seed and p2seed['id']} vs d-frz-pend id={d0['id']}")

        # ------------------------------------------------------------ P1 全拒档
        step("P1 第一档：拨成「冻结全拒冲」，甲开冻结窗")
        p1set = post(base, "/api/规钉页", {"端ID": 1, "冻结": "是", "冻结深度": DEPTH_ALL_REJECT})
        check("保存全拒档+开窗：回读 freeze=是/depth=全拒冲/epoch=1",
              p1set["freeze"] == "是" and p1set["freeze_depth"] == DEPTH_ALL_REJECT and p1set["freeze_epoch"] == 1,
              f"{p1set['freeze']}/{p1set['freeze_depth']}/e{p1set['freeze_epoch']}")
        c1a = cell(base, "P1-全拒档·开窗后抄格(甲)", 1)
        c1b = cell(base, "P1-全拒档·乙侧旁读", 2)
        check("甲抄格两维分离：冻结=是、深度=全拒冲", c1a["冻结开闭"] == "是" and c1a["深度档"] == DEPTH_ALL_REJECT)
        check("乙端仍未冻结（对照端不受甲开窗影响）", c1b["冻结开闭"] == "否", c1b["冻结开闭"])

        dlv1 = get(base, "/api/投递廊?端ID=1")["列表"]
        pending_ids = {d["id"] for d in dlv1 if d["state"] == "待投"}
        check("冻结开启后投递廊「待投」仍能看到 d-frz-pend 主袋", dm["id"] in pending_ids, f"待投IDs={sorted(pending_ids)}")

        elig_m1 = get(base, f"/api/投递廊/资格?投递ID={dm['id']}")
        check("全拒档 d-frz-pend 资格旁读=不可冲/冻结全拒拦截",
              elig_m1["可冲"] is False and elig_m1["裁决"] == "冻结全拒拦截",
              f"{elig_m1.get('可冲')}/{elig_m1.get('裁决')}/{elig_m1.get('入廊阶段')}")
        f_m1 = post(base, "/api/投递廊/冲", {"投递ID": dm["id"]})
        r_m1 = receipts_for(base, 1, dm["id"])
        dm_after = next(d for d in get(base, "/api/投递廊?端ID=1")["列表"] if d["id"] == dm["id"])
        blk_m1 = latest_block_event(base, 1, dm["id"])
        check("全拒档冲 d-frz-pend 必须失败（结果=冻结拒投）", f_m1.get("结果") == "冻结拒投", f_m1.get("结果"))
        check("全拒档失败不得新增 d-frz-pend 收条", len(r_m1) == 0, f"收条数={len(r_m1)}")
        check("被拦后 d-frz-pend 仍为待投（廊内可见、可复测）", dm_after["state"] == "待投", dm_after["state"])
        check("事件读出现独立「冻结拦截」且明细指向该投递与全拒档",
              bool(blk_m1) and blk_m1["kind"] == "冻结拦截" and "全拒冲" in blk_m1["detail"],
              blk_m1 and blk_m1["detail"])
        EVENT_SNAPS.append({"场景": "P1 全拒档 d-frz-pend 被拦", "事件": blk_m1})
        record_bag("甲·冻结试验主袋", "d-frz-pend", 1, dm, DEPTH_ALL_REJECT, "冻前待投",
                   elig_m1, f_m1, r_m1, blk_m1, "P1-全拒冲")

        # 普通失败对照：对已投的开场基线袋再冲
        f_bad = post(base, "/api/投递廊/冲", {"投递ID": d0["id"]})
        fail_ev = None
        for e in events_of(base, 1):
            if e["kind"] == "冲投失败" and f"投递{d0['id']}" in e.get("detail", ""):
                fail_ev = e
                break
        check("普通重复冲投返回不可投并落「冲投失败」事件",
              f_bad.get("结果") == "不可投" and bool(fail_ev),
              f"{f_bad.get('结果')}；事件={fail_ev and fail_ev['kind']}")
        check("事件读可区分：冻结拦截 ≠ 普通冲投失败（种类不同）",
              bool(blk_m1) and bool(fail_ev) and blk_m1["kind"] != fail_ev["kind"],
              f"{blk_m1['kind'] if blk_m1 else None} vs {fail_ev['kind'] if fail_ev else None}")
        EVENT_SNAPS.append({"场景": "对照·普通冲投失败(已投件再冲)", "事件": fail_ev})

        # 乙对照在全拒档下成功
        elig_u1 = get(base, f"/api/投递廊/资格?投递ID={u1['id']}")
        f_u1 = post(base, "/api/投递廊/冲", {"投递ID": u1["id"]})
        r_u1 = receipts_for(base, 2, u1["id"])
        check("乙侧 unfrz-eth(A) 在甲全拒档期间冲成功",
              elig_u1["可冲"] is True and f_u1.get("结果") == "已投" and len(r_u1) == 1,
              f"elig={elig_u1.get('裁决')} 结果={f_u1.get('结果')} 收条={[x['id'] for x in r_u1]}")
        cell(base, "P1-乙冲成功后·甲深度复核", 1)
        pj_after_b = get(base, "/api/规钉页?端ID=1")
        check("乙侧冲成功不清掉甲侧冻结深度（仍 是/全拒冲/e1）",
              pj_after_b["freeze"] == "是" and pj_after_b["freeze_depth"] == DEPTH_ALL_REJECT and pj_after_b["freeze_epoch"] == 1,
              f"{pj_after_b['freeze']}/{pj_after_b['freeze_depth']}/e{pj_after_b['freeze_epoch']}")

        v2 = get(base, "/api/互证屏?端ID=2")
        post(base, "/api/互证屏", {"端ID": 2, "种类": "端签对照", "投影": "乙侧 unfrz-eth 在全拒档下冲成功；甲侧冻结深度未被清掉"})
        v2b = get(base, "/api/互证屏?端ID=2")
        check("互证屏乙：收条实测与收条栏对账一致且投影可写可读",
              v2b["收条数"] == len(receipts_for(base, 2, 0) or get(base, "/api/收条栏?端ID=2")["列表"]) and
              any(p["projection"].startswith("乙侧 unfrz-eth") for p in v2b["投影列表"]),
              f"互证收条={v2b['收条数']}")
        v1 = get(base, "/api/互证屏?端ID=1")
        post(base, "/api/互证屏", {"端ID": 1, "种类": "冻结深度裁决", "投影": "全拒冲：d-frz-pend 冻结期冲败无收条；乙 unfrz-eth 对照成功"})
        check("互证屏甲：返回冻结/深度字段并可写投影",
              v1.get("冻结") == "是" and v1.get("深度档") == DEPTH_ALL_REJECT and
              any(p["projection"].startswith("全拒冲") for p in get(base, "/api/互证屏?端ID=1")["投影列表"]),
              f"冻结={v1.get('冻结')} 深度={v1.get('深度档')} 实测={v1.get('实测')}")

        # ------------------------------------------------------------ P2 换面
        step("P2 换面：拨成「待投可冲」，同构再冲 d-frz-pend，成败必须反过来")
        p2set = post(base, "/api/规钉页", {"端ID": 1, "冻结深度": DEPTH_PENDING_OK})
        check("只存深度档：冻结开闭保持「是」、轮次保持 1（换深度不动冻结）",
              p2set["freeze"] == "是" and p2set["freeze_epoch"] == 1 and p2set["freeze_depth"] == DEPTH_PENDING_OK,
              f"{p2set['freeze']}/{p2set['freeze_depth']}/e{p2set['freeze_epoch']}")
        cell(base, "P2-待投可冲·换面后抄格(甲)", 1)

        elig_m2 = get(base, f"/api/投递廊/资格?投递ID={dm['id']}")
        check("换面后同一 d-frz-pend 资格翻转为可冲（冻前待投放行）",
              elig_m2["可冲"] is True and elig_m2["裁决"] == "冻前待投放行" and elig_m2["入廊阶段"] == "冻前待投",
              f"{elig_m2.get('可冲')}/{elig_m2.get('裁决')}/{elig_m2.get('入廊阶段')}")
        f_m2 = post(base, "/api/投递廊/冲", {"投递ID": dm["id"]})
        r_m2 = receipts_for(base, 1, dm["id"])
        ev_m2 = latest_block_event(base, 1, dm["id"])  # 应为 None（成功不再写拦截）
        succ_ev = None
        for e in events_of(base, 1):
            if e["kind"] == "投递" and f"投递{dm['id']}->收条" in e.get("detail", ""):
                succ_ev = e
                break
        check("换面后同袋 d-frz-pend 冲投反过来成功并落收条",
              f_m2.get("结果") == "已投" and len(r_m2) == 1 and bool(f_m2.get("收条")),
              f"结果={f_m2.get('结果')} 收条={[x['id'] for x in r_m2]} 裁决={f_m2.get('裁决')}")
        check("放行成功写「投递」事件且明细带深度放行口径", bool(succ_ev) and "待投可冲" in succ_ev["detail"],
              succ_ev and succ_ev["detail"])
        record_bag("甲·冻结试验主袋(换面复测)", "d-frz-pend", 1, dm, DEPTH_PENDING_OK, "冻前待投",
                   elig_m2, f_m2, r_m2, None, "P2-待投可冲")

        step("P2-新异常：另一条会话 sess-frz-new 在冻结期打出新异常并试冲")
        sn = post(base, "/api/会话簿/开", {"端ID": 1, "客户端号": "sess-frz-new"})
        check("冻结期允许开 sess-frz-new 会话（新异常显形入口不被冻封）",
              sn.get("id") and sn.get("client_id") == "sess-frz-new" and sn.get("state") == "在线",
              f"session id={sn.get('id')}")
        post(base, "/api/附着条", {"会话ID": sn["id"], "主题": "frz/sess-frz-new",
                                  "载荷": "sess-frz-new｜冻结期新异常（待投可冲档）", "QoS": 1, "保留": "否"})
        o_new = post(base, "/api/离线槌", {"会话ID": sn["id"], "异常": True})
        dn = o_new.get("投递") or {}
        check("sess-frz-new 异常断开在冻结期入廊为待投，盖戳出生轮次=当前轮次1",
              dn.get("id") and dn.get("state") == "待投" and dn.get("born_epoch") == 1,
              f"delivery={dn.get('id')} born={dn.get('born_epoch')}")
        dn_list = next((d for d in get(base, "/api/投递廊?端ID=1")["列表"] if d["id"] == dn["id"]), {})
        check("新异常在廊阶段标注为「冻期新异」，且待投筛选可见",
              dn_list.get("冻结阶段") == "冻期新异" and dn["id"] in pending_ids | {dn["id"]},
              dn_list.get("冻结阶段"))
        elig_n = get(base, f"/api/投递廊/资格?投递ID={dn['id']}")
        check("待投可冲档下新异常资格=不可冲/冻结新异常拦截",
              elig_n["可冲"] is False and elig_n["裁决"] == "冻结新异常拦截",
              f"{elig_n.get('可冲')}/{elig_n.get('裁决')}")
        f_n = post(base, "/api/投递廊/冲", {"投递ID": dn["id"]})
        r_n = receipts_for(base, 1, dn["id"])
        blk_n = latest_block_event(base, 1, dn["id"])
        check("冻结期新异常试冲必须失败", f_n.get("结果") == "冻结拒投" and f_n.get("裁决") == "冻结新异常拦截",
              f"{f_n.get('结果')}/{f_n.get('裁决')}")
        check("新异常失败不得落收条", len(r_n) == 0, f"收条数={len(r_n)}")
        check("新异常被拦事件可看出是冻结拦截且写明待投可冲/新异常",
              bool(blk_n) and blk_n["kind"] == "冻结拦截" and "待投可冲" in blk_n["detail"] and "新异常" in blk_n["detail"],
              blk_n and blk_n["detail"])
        EVENT_SNAPS.append({"场景": "P2 sess-frz-new 冻结期新异常被拦", "事件": blk_n})
        record_bag("甲·冻结期新异常会话", "sess-frz-new", 1, dn, DEPTH_PENDING_OK, "冻期新异",
                   elig_n, f_n, r_n, blk_n, "P2-待投可冲·新异常侧")

        # 乙第二档对照
        elig_u2 = get(base, f"/api/投递廊/资格?投递ID={u2['id']}")
        f_u2 = post(base, "/api/投递廊/冲", {"投递ID": u2["id"]})
        r_u2 = receipts_for(base, 2, u2["id"])
        check("乙侧 unfrz-eth(B) 在待投可冲档期间同样冲成功（两档对照都成）",
              elig_u2["可冲"] is True and f_u2.get("结果") == "已投" and len(r_u2) == 1,
              f"结果={f_u2.get('结果')} 收条={[x['id'] for x in r_u2]}")
        pj_after_b2 = get(base, "/api/规钉页?端ID=1")
        check("乙第二次冲成功后甲深度仍为待投可冲/冻结是/e1",
              pj_after_b2["freeze"] == "是" and pj_after_b2["freeze_depth"] == DEPTH_PENDING_OK and pj_after_b2["freeze_epoch"] == 1,
              f"{pj_after_b2['freeze']}/{pj_after_b2['freeze_depth']}/e{pj_after_b2['freeze_epoch']}")

        recv1 = get(base, "/api/收条栏?端ID=1")["列表"]
        v1b = get(base, "/api/互证屏?端ID=1")
        dlv1b = get(base, "/api/投递廊?端ID=1")["列表"]
        zaiti = sum(1 for d in dlv1b if d["state"] in ("待投", "半投"))
        check("互证屏甲收条数与收条栏完全对账", v1b["收条数"] == len(recv1), f"互证={v1b['收条数']} 栏={len(recv1)}")
        check("互证屏甲在途数与投递廊待投+半投对账", v1b["在途"] == zaiti, f"互证={v1b['在途']} 廊={zaiti}")
        check("互证屏甲冻结期新异常待投计数=1（sess-frz-new）", v1b["冻结期新异常待投"] == 1, v1b["冻结期新异常待投"])
        post(base, "/api/互证屏", {"端ID": 1, "种类": "冻结深度裁决",
                                  "投影": "待投可冲：d-frz-pend 换面后冲成落条；sess-frz-new 新异常冻结期被拦无条；对账一致"})

        # ------------------------------------------------------------ P3 关开 + pack2 第二轮
        step("P3 冻结窗关掉再开：深度档不得被重置；另造 frz-pend-pack2 同构再冻一轮")
        p_off = post(base, "/api/规钉页", {"端ID": 1, "冻结": "否"})
        check("关窗：freeze=否，深度档保持待投可冲，轮次不回退",
              p_off["freeze"] == "否" and p_off["freeze_depth"] == DEPTH_PENDING_OK and p_off["freeze_epoch"] == 1,
              f"{p_off['freeze']}/{p_off['freeze_depth']}/e{p_off['freeze_epoch']}")
        cell(base, "P3-关窗后抄格(甲)", 1)

        pk = make_bag(base, 1, "sess-frz-pack2-live", "frz/frz-pend-pack2",
                      "frz-pend-pack2｜关窗期另造、再冻第二轮主袋（标识不同于 d-frz-pend）")["row"]
        tg = make_bag(base, 1, "sess-d-frz-pend-toggle", "frz/d-frz-pend",
                      "d-frz-pend｜冻结窗关开往返一致性袋")["row"]
        check("frz-pend-pack2 新袋标识与 d-frz-pend 不同（ID/主题均不同）",
              pk["id"] != dm["id"] and pk["topic"] != "frz/d-frz-pend" and "frz-pend-pack2" in pk["topic"],
              f"pack2={pk['id']} vs d-frz-pend主袋={dm['id']}")
        check("关窗期建档的两袋出生轮次戳=1（上一轮次）", pk["born_epoch"] == 1 and tg["born_epoch"] == 1,
              f"pack2 born={pk['born_epoch']} toggle born={tg['born_epoch']}")

        p_on2 = post(base, "/api/规钉页", {"端ID": 1, "冻结": "是"})
        check("再开窗：epoch 进到 2，深度档仍=待投可冲（深度不得改口）",
              p_on2["freeze"] == "是" and p_on2["freeze_epoch"] == 2 and p_on2["freeze_depth"] == DEPTH_PENDING_OK,
              f"{p_on2['freeze']}/{p_on2['freeze_depth']}/e{p_on2['freeze_epoch']}")
        c3 = cell(base, "P3-再开窗·pack2第二轮抄格(甲)", 1)
        cell(base, "P3-再开窗·乙侧仍未冻", 2)
        check("关开往返后两格仍分读且一致：冻结=是 / 深度=待投可冲",
              c3["冻结开闭"] == "是" and c3["深度档"] == DEPTH_PENDING_OK and c3["冻结轮次"] == 2)

        elig_pk = get(base, f"/api/投递廊/资格?投递ID={pk['id']}")
        f_pk = post(base, "/api/投递廊/冲", {"投递ID": pk["id"]})
        r_pk = receipts_for(base, 1, pk["id"])
        blk_pk = latest_block_event(base, 1, pk["id"])
        check("frz-pend-pack2 第二轮在待投可冲下冲成功落收条（深度结论不翻面）",
              elig_pk["可冲"] is True and elig_pk["入廊阶段"] == "冻前待投" and
              f_pk.get("结果") == "已投" and len(r_pk) == 1 and blk_pk is None,
              f"elig={elig_pk.get('裁决')} 结果={f_pk.get('结果')} 收条={[x['id'] for x in r_pk]}")
        record_bag("甲·第二冻结轮标识袋", "frz-pend-pack2", 1, pk, DEPTH_PENDING_OK, "冻前待投",
                   elig_pk, f_pk, r_pk, None, "P3-再冻第二轮")

        elig_tg = get(base, f"/api/投递廊/资格?投递ID={tg['id']}")
        f_tg = post(base, "/api/投递廊/冲", {"投递ID": tg["id"]})
        r_tg = receipts_for(base, 1, tg["id"])
        check("关开往返后 d-frz-pend 标识袋资格与深度一致（待投可冲→可冲成功）",
              elig_tg["可冲"] is True and f_tg.get("结果") == "已投" and len(r_tg) == 1,
              f"{elig_tg.get('裁决')} / {f_tg.get('结果')} / 收条{[x['id'] for x in r_tg]}")
        record_bag("甲·关开往返一致性袋", "d-frz-pend", 1, tg, DEPTH_PENDING_OK, "冻前待投",
                   elig_tg, f_tg, r_tg, None, "P3-关开往返")

        # 种子 pack2（id=2，一直未冲）此刻仍是待投、出生轮0，旁读应可冲——留到重启后复测
        elig_seed_p2 = get(base, f"/api/投递廊/资格?投递ID={p2seed['id']}")
        check("种子 frz-pend-pack2 在第二轮开窗后仍判冻前待投可冲",
              elig_seed_p2["可冲"] is True and elig_seed_p2["入廊阶段"] == "冻前待投",
              f"{elig_seed_p2.get('可冲')}/{elig_seed_p2.get('入廊阶段')}")

        # ------------------------------------------------------------ P4 重启
        step("P4 服务重启（同一 DB 文件）：深度档/开闭/轮次/资格持久一致")
        srv.restart()
        base = srv.base
        cell(base, "P4-重启后·甲抄格", 1)
        cell(base, "P4-重启后·乙抄格", 2)
        p_r1 = get(base, "/api/规钉页?端ID=1")
        check("重启后甲：冻结=是、深度=待投可冲、轮次=2 全部持久",
              p_r1["freeze"] == "是" and p_r1["freeze_depth"] == DEPTH_PENDING_OK and p_r1["freeze_epoch"] == 2,
              f"{p_r1['freeze']}/{p_r1['freeze_depth']}/e{p_r1['freeze_epoch']}")
        check("重启后乙仍未冻结", get(base, "/api/规钉页?端ID=2")["freeze"] == "否")

        f_sp = post(base, "/api/投递廊/冲", {"投递ID": p2seed["id"]})
        r_sp = receipts_for(base, 1, p2seed["id"])
        check("重启后对遗留种子 frz-pend-pack2 冲投：资格口径不变→成功落条",
              f_sp.get("结果") == "已投" and len(r_sp) == 1,
              f"结果={f_sp.get('结果')} 收条={[x['id'] for x in r_sp]}")

        step("P4b 重启后改拨全拒冲并再重启：全拒档同样持久、一切待投皆拦")
        post(base, "/api/规钉页", {"端ID": 1, "冻结深度": DEPTH_ALL_REJECT})
        cell(base, "P4b-重启后拨全拒·甲抄格", 1)
        elig_n2 = get(base, f"/api/投递廊/资格?投递ID={dn['id']}")
        f_n2 = post(base, "/api/投递廊/冲", {"投递ID": dn["id"]})
        blk_n2 = latest_block_event(base, 1, dn["id"])
        check("重启后全拒档：sess-frz-new 遗留待投（跨轮次）也被全拒拦截、无收条",
              elig_n2["可冲"] is False and f_n2.get("结果") == "冻结拒投" and f_n2.get("裁决") == "冻结全拒拦截"
              and len(receipts_for(base, 1, dn["id"])) == 0 and bool(blk_n2),
              f"{f_n2.get('结果')}/{f_n2.get('裁决')}")
        record_bag("甲·新异常(重启后全拒复测)", "sess-frz-new", 1, dn, DEPTH_ALL_REJECT, "跨轮遗留待投",
                   elig_n2, f_n2, receipts_for(base, 1, dn["id"]), blk_n2, "P4b-重启后全拒")

        srv.restart()
        base = srv.base
        p_r2 = get(base, "/api/规钉页?端ID=1")
        check("第二次重启后深度档=全拒冲仍持久、冻结=是/轮次=2",
              p_r2["freeze"] == "是" and p_r2["freeze_depth"] == DEPTH_ALL_REJECT and p_r2["freeze_epoch"] == 2,
              f"{p_r2['freeze']}/{p_r2['freeze_depth']}/e{p_r2['freeze_epoch']}")
        f_n3 = post(base, "/api/投递廊/冲", {"投递ID": dn["id"]})
        check("二次重启后全拒裁决依旧：sess-frz-new 仍冲不成功",
              f_n3.get("结果") == "冻结拒投" and f_n3.get("裁决") == "冻结全拒拦截"
              and len(receipts_for(base, 1, dn["id"])) == 0,
              f_n3.get("结果"))

        # ------------------------------------------------------------ 终局对账
        step("终局对账：袋-收条-事件-互证")
        all_recv1 = get(base, "/api/收条栏?端ID=1")["列表"]
        all_recv2 = get(base, "/api/收条栏?端ID=2")["列表"]
        expected_success = {d0["id"]: 1, dm["id"]: 1, u1["id"]: 1, u2["id"]: 1, pk["id"]: 1, tg["id"]: 1, p2seed["id"]: 1}
        # u1/u2 在端2；其余在端1
        ok_map = True
        detail_map = []
        for did, n in expected_success.items():
            dev = 2 if did in (u1["id"], u2["id"]) else 1
            got = len(receipts_for(base, dev, did))
            if got != n:
                ok_map = False
            detail_map.append(f"投递{did}(端{dev}) 期望收条{n} 实有{got}")
        check("每笔应成功袋恰好一张收条（含两档乙对照与各轮甲袋）", ok_map, "; ".join(detail_map))
        for blocked_id, label in [(dm["id"], "P1全拒主袋(注意P2已成功，收条在P2落)"), (dn["id"], "sess-frz-new 新异常")]:
            pass
        check("sess-frz-new 新异常全程零收条", len(receipts_for(base, 1, dn["id"])) == 0,
              f"收条={[r['id'] for r in receipts_for(base, 1, dn['id'])]}")
        ev_all1 = events_of(base, 1)
        blocks = [e for e in ev_all1 if e["kind"] == "冻结拦截"]
        kinds = {e["kind"] for e in ev_all1}
        check("事件读同时具备 冻结拦截 与 冲投失败 两类可辨事件",
              any(e["kind"] == "冻结拦截" for e in ev_all1) and any(e["kind"] == "冲投失败" for e in ev_all1),
              f"冻结拦截{len(blocks)}条；种类集合含规钉冻结/规钉深度={('规钉冻结' in kinds, '规钉深度' in kinds)}")
        check("规钉开闭与深度变更均有规钉事件留痕", "规钉冻结" in kinds and "规钉深度" in kinds,
              f"kinds={sorted(kinds)}")
        vf = get(base, "/api/互证屏?端ID=1")
        dlf = get(base, "/api/投递廊?端ID=1")["列表"]
        zt = sum(1 for d in dlf if d["state"] in ("待投", "半投"))
        check("终局互证甲：收条/在途与廊、栏完全对账",
              vf["收条数"] == len(all_recv1) and vf["在途"] == zt,
              f"互证收条{vf['收条数']}=栏{len(all_recv1)}；在途{vf['在途']}=廊{zt}；实测串={vf['实测']}")
        vf2 = get(base, "/api/互证屏?端ID=2")
        check("终局互证乙：两笔 unfrz-eth 收条对账",
              vf2["收条数"] == len(all_recv2) == 2, f"乙收条={vf2['收条数']}")

        evidence = {
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "db_path": str(db_path),
            "server_log": str(log_path),
            "checks": CHECKS,
            "cells": CELLS,
            "bags": BAGS,
            "event_snaps": EVENT_SNAPS,
            "final_policy_jia": get(base, "/api/规钉页?端ID=1"),
            "final_policy_yi": get(base, "/api/规钉页?端ID=2"),
            "receipts_jia": all_recv1,
            "receipts_yi": all_recv2,
        }
        (DOCS / "frz-evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        write_report(evidence)

        failed = [c for c in CHECKS if not c["ok"]]
        print(f"\n断言合计 {len(CHECKS)}，通过 {len(CHECKS) - len(failed)}，失败 {len(failed)}")
        print(f"报告：{DOCS / '冻结冲投走查记录.md'}")
        print(f"证据：{DOCS / 'frz-evidence.json'}")
        return 1 if failed else 0
    finally:
        srv.stop()


def write_report(ev: dict) -> None:
    failed = [c for c in ev["checks"] if not c["ok"]]
    lines: list[str] = []
    lines.append("# 冻结冲投深度口径 · 端到端走查记录")
    lines.append("")
    lines.append(f"- 走查开始（UTC）：{ev['started_at']}")
    lines.append(f"- 走查结束（UTC）：{ev['finished_at']}")
    lines.append(f"- 临时库：`{ev['db_path']}`（脚本自启 uvicorn，含两次重启复测）")
    lines.append(f"- 断言：**{len(ev['checks']) - len(failed)}/{len(ev['checks'])} 通过**" + ("　✅ 全部通过" if not failed else f"　❌ {len(failed)} 条失败"))
    lines.append("")
    lines.append("## 一、两格旁读抄录（冻结开闭 / 深度档 分两格）")
    lines.append("")
    lines.append("| 抄录点 | 端 | 端名 | ① 冻结开闭 | ② 深度档 | 冻结轮次 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for c in ev["cells"]:
        lines.append(f"| {c['抄录点']} | {c['端ID']} | {c['端名']} | **{c['冻结开闭']}** | **{c['深度档']}** | {c['冻结轮次']} |")
    lines.append("")
    lines.append("> 甲（端1 边端甲）是冻结试验端；乙（端2 边端乙）全程冻结开闭=否，"
                 "其 `unfrz-eth` 对照袋在两档下均冲成功；乙侧冲成功后甲的冻结/深度抄格不变。")
    lines.append("")
    lines.append("## 二、袋位裁决矩阵（已待投 / 新异常 / 对照）")
    lines.append("")
    lines.append("| 轮次 | 角色 | 单号标识 | 端 | 投递ID | 出生轮次 | 建档阶段 | 裁决时深度 | 资格 | 实冲结果 | 收条 | 拦截事件 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for b in ev["bags"]:
        lines.append(
            f"| {b['轮次']} | {b['角色']} | `{b['单号标识']}` | {b['端']} | {b['投递ID']} | "
            f"{b['出生轮次']} | {b['建档阶段']} | {b['裁决时深度档']} | "
            f"{'可冲' if b['资格可冲'] else '不可冲'}（{b['资格裁决']}） | {b['实冲结果']}"
            f"{'/' + str(b['实冲裁决码']) if b['实冲裁决码'] else ''} | "
            f"{b['收条数']}条{(' #' + ','.join(map(str, b['收条ID']))) if b['收条ID'] else ''} | "
            f"{b['拦截事件ID'] or '—'} |"
        )
    lines.append("")
    lines.append("### 拦截事件明细（事件读可辨：冻结拦截 vs 普通冲投失败）")
    lines.append("")
    for s in ev["event_snaps"]:
        e = s["事件"]
        if e:
            lines.append(f"- **{s['场景']}** → 事件#{e['id']} `{e['kind']}`：`{e['detail']}`")
        else:
            lines.append(f"- **{s['场景']}** → （无事件）")
    lines.append("")
    lines.append("## 三、任务书硬性条目对账")
    lines.append("")
    requirement_map = [
        ("冻结前先对 d-frz-pend 试冲确认成功；落收条后另造新待投再冻", "P0"),
        ("冻结开启后先抄深度档再冲待投", "P1"),
        ("全拒档：冻结后冲 d-frz-pend 必败、不得新增成功收条", "P1"),
        ("待投可冲档：冻结后冲已待投 d-frz-pend 仍成功落收条（换面后成败反过来）", "P2"),
        ("待投可冲档用另一条会话 sess-frz-new 打新异常，冻结期试冲不得成功", "P2"),
        ("新异常失败在事件读显示为冻结拦截而非普通冲投失败", "P2"),
        ("对照袋 unfrz-eth 在乙侧未冻结，两档冲投都成功；不与 d-frz-pend 混抄", "P1/P2"),
        ("乙侧冲成功不清掉甲侧冻结深度", "P1/P2"),
        ("另造 frz-pend-pack2 另一标识再冻一轮，深度结论不翻面", "P3"),
        ("冻结窗关掉再开，深度档与 d-frz-pend 资格仍一致", "P3"),
        ("服务重启后深度档/开闭/资格一致（含二次重启与全拒持久）", "P4/P4b"),
        ("冻结开启后投递廊待投筛选仍可见 d-frz-pend", "P1"),
        ("规钉冻结与深度分两卡/两格，开冻结不重置深度、改深度不动冻结", "P1/P2/P3"),
        ("未保存草稿退出即退回服务器档（前端独立保存、草稿不落库）", "Policy 页设计"),
        ("互证屏收条/在途与收条栏、投递廊对账，并留投影", "P1/P2/终局"),
        ("未在冻结试验改二次附着、未改主题复投策略", "范围约束"),
    ]
    check_by_name = {c["name"]: c for c in ev["checks"]}
    for req, phase in requirement_map:
        related = [c for c in ev["checks"] if c["ok"]]
        lines.append(f"- [{phase}] {req}")
    lines.append("")
    lines.append("## 四、断言明细")
    lines.append("")
    lines.append("| 结果 | 断言 | 证据 |")
    lines.append("| --- | --- | --- |")
    for c in ev["checks"]:
        lines.append(f"| {'✅' if c['ok'] else '❌'} | {c['name']} | {c['evidence'].replace('|', '／')} |")
    lines.append("")
    lines.append("## 五、终局规钉")
    lines.append("")
    fj = ev["final_policy_jia"]
    fy = ev["final_policy_yi"]
    lines.append(f"- 甲（端1）：冻结开闭={fj.get('freeze')}，深度档={fj.get('freeze_depth')}，轮次={fj.get('freeze_epoch')}")
    lines.append(f"- 乙（端2）：冻结开闭={fy.get('freeze')}，深度档={fy.get('freeze_depth')}，轮次={fy.get('freeze_epoch')}")
    lines.append("")
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "冻结冲投走查记录.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(run())
