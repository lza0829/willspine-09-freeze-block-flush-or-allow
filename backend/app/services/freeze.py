"""冻结窗与「冻结冲投」深度口径。

两个维度彼此独立、各自持久化在 devices 行上：

- ``freeze``（冻结开闭）：``是`` / ``否``。每次 否->是 把 ``freeze_epoch`` 加一，
  代表一轮新的冻结窗。冻结开闭本身没有深度语义。
- ``freeze_depth``（深度档）：
  - ``全拒冲``：冻结窗开启期间，该端投递廊里的冲投一律裁决失败，
    包括冻结开启前就已在廊的待投（d-frz-pend 这类）。
  - ``待投可冲``：冻结开启前已在廊的待投（出生轮次 < 当前冻结轮次）
    仍可冲成并落收条；冻结期内新入廊的异常（出生轮次 == 当前轮次）
    一律不得冲成功。

投递行的 ``born_epoch`` 在它经离线槌自动入廊时盖戳为该端当前冻结轮次，
因此「已待投 vs 新异常」不靠时钟、不靠内存态，重启与关开冻结后仍可复判。
"""
from __future__ import annotations

import sqlite3

DEPTH_REJECT_ALL = "全拒冲"
DEPTH_PENDING_OK = "待投可冲"
DEPTH_CHOICES = (DEPTH_REJECT_ALL, DEPTH_PENDING_OK)

# 容忍走查脚本/旧调用方使用的简写或别名；落库与回读一律用规范值。
_DEPTH_ALIASES = {
    "全拒冲": DEPTH_REJECT_ALL,
    "冻结全拒冲": DEPTH_REJECT_ALL,
    "全拒": DEPTH_REJECT_ALL,
    "一律拒冲": DEPTH_REJECT_ALL,
    "待投可冲": DEPTH_PENDING_OK,
    "待投可冲档": DEPTH_PENDING_OK,
    "待投可投": DEPTH_PENDING_OK,
    "待投": DEPTH_PENDING_OK,
    "已待投可冲": DEPTH_PENDING_OK,
}

BLOCK_ALL_REJECT = "冻结全拒拦截"
BLOCK_NEW_ANOMALY = "冻结新异常拦截"
ALLOW_LEGACY_PENDING = "冻前待投放行"
ALLOW_NOT_FROZEN = "冻结关·正常冲投"


def normalize_depth(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text in DEPTH_CHOICES:
        return text
    return _DEPTH_ALIASES.get(text)


def get_device_freeze(conn: sqlite3.Connection, device_id: int) -> dict:
    row = conn.execute(
        "SELECT id, name, freeze, freeze_depth, freeze_epoch FROM devices WHERE id=?",
        (device_id,),
    ).fetchone()
    if row is None:
        # 端不存在时给出安全默认：不冻结、全拒档（与旧规钉最保守行为一致）。
        return {
            "device_id": int(device_id),
            "name": None,
            "freeze": "否",
            "freeze_depth": DEPTH_REJECT_ALL,
            "freeze_epoch": 0,
        }
    d = dict(row)
    d["device_id"] = d.pop("id")
    d["freeze_depth"] = normalize_depth(d.get("freeze_depth")) or DEPTH_REJECT_ALL
    d["freeze_epoch"] = int(d.get("freeze_epoch") or 0)
    return d


def delivery_phase(delivery: sqlite3.Row | dict, fz: dict) -> str:
    """判定投递相对当前冻结窗的入廊阶段。"""
    born = int(delivery["born_epoch"] or 0) if "born_epoch" in delivery.keys() else 0
    epoch = int(fz.get("freeze_epoch") or 0)
    if fz.get("freeze") == "是" and epoch > 0 and born == epoch:
        return "冻期新异"
    if born < epoch:
        return "冻前待投"
    return "常态"


def adjudicate(delivery: sqlite3.Row | dict, fz: dict) -> dict | None:
    """冲投裁决。

    返回 None 表示放行（可继续冲成、落收条）；否则返回拦截裁决 dict，
    含 ``code`` / ``结果`` / ``说明`` / ``阶段`` / ``深度`` / ``冻结``。
    """
    if fz.get("freeze") != "是":
        return None
    phase = delivery_phase(delivery, fz)
    depth = fz.get("freeze_depth") or DEPTH_REJECT_ALL
    did = delivery["id"]
    topic = delivery["topic"] if "topic" in delivery.keys() else ""
    if depth == DEPTH_REJECT_ALL:
        return {
            "code": BLOCK_ALL_REJECT,
            "结果": "冻结拒投",
            "说明": (
                f"规钉深度=全拒冲：端{fz.get('device_id')}冻结窗开启期间，"
                f"投递{did}（主题{topic}，阶段{phase}）一律拒冲，不得新增收条"
            ),
            "阶段": phase,
            "深度": depth,
            "冻结": "是",
        }
    # 待投可冲：只放行冻结开启前已在廊的待投。
    if phase == "冻期新异":
        born = int(delivery["born_epoch"] or 0)
        epoch = int(fz.get("freeze_epoch") or 0)
        return {
            "code": BLOCK_NEW_ANOMALY,
            "结果": "冻结拒投",
            "说明": (
                f"规钉深度=待投可冲：投递{did}（主题{topic}）是冻结期新入廊异常"
                f"（出生轮次{born}=当前冻结轮次{epoch}），冻结期内不得冲成功、不落收条"
            ),
            "阶段": phase,
            "深度": depth,
            "冻结": "是",
        }
    return None


def eligibility(delivery: sqlite3.Row | dict, fz: dict) -> dict:
    """只读资格旁读：不改变任何状态。"""
    block = adjudicate(delivery, fz)
    phase = delivery_phase(delivery, fz)
    state = delivery["state"] if "state" in delivery.keys() else ""
    if state != "待投":
        return {
            "投递ID": delivery["id"],
            "当前状态": state,
            "冻结": fz.get("freeze", "否"),
            "深度档": fz.get("freeze_depth", DEPTH_REJECT_ALL),
            "冻结轮次": int(fz.get("freeze_epoch") or 0),
            "出生轮次": int(delivery["born_epoch"] or 0) if "born_epoch" in delivery.keys() else 0,
            "入廊阶段": phase,
            "可冲": False,
            "裁决": "状态不可投",
            "说明": f"投递{delivery['id']}当前状态为{state}，仅待投可冲",
        }
    if block is None:
        if fz.get("freeze") == "是":
            verdict = ALLOW_LEGACY_PENDING
            note = f"冻结中但深度=待投可冲，投递{delivery['id']}属{phase}，允许冲成落收条"
        else:
            verdict = ALLOW_NOT_FROZEN
            note = f"冻结窗关闭，投递{delivery['id']}按正常冲投放行"
        return {
            "投递ID": delivery["id"],
            "当前状态": state,
            "冻结": fz.get("freeze", "否"),
            "深度档": fz.get("freeze_depth", DEPTH_REJECT_ALL),
            "冻结轮次": int(fz.get("freeze_epoch") or 0),
            "出生轮次": int(delivery["born_epoch"] or 0) if "born_epoch" in delivery.keys() else 0,
            "入廊阶段": phase,
            "可冲": True,
            "裁决": verdict,
            "说明": note,
        }
    return {
        "投递ID": delivery["id"],
        "当前状态": state,
        "冻结": "是",
        "深度档": fz.get("freeze_depth"),
        "冻结轮次": int(fz.get("freeze_epoch") or 0),
        "出生轮次": int(delivery["born_epoch"] or 0) if "born_epoch" in delivery.keys() else 0,
        "入廊阶段": phase,
        "可冲": False,
        "裁决": block["code"],
        "说明": block["说明"],
    }
