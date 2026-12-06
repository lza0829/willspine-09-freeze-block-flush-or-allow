from __future__ import annotations
from app.db import db
from app.services.common import now, row, rows
from app.services import freeze as F


def overview(device_id: int = 1) -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        fz = F.get_device_freeze(conn, device_id)
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投'",
            (device_id,),
        ).fetchone()["c"]
        wills = conn.execute(
            "SELECT COUNT(*) AS c FROM wills WHERE device_id=? AND state='已附着'",
            (device_id,),
        ).fetchone()["c"]
        return {
            "端": d,
            "规钉": pol,
            "端冻结": fz,
            "冻结": fz["freeze"],
            "深度档": fz["freeze_depth"],
            "在线会话": online,
            "待投条数": pending,
            "附着遗言": wills,
        }


def list_devices() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM devices ORDER BY id").fetchall())


def list_sessions(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM sessions WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def open_session(device_id: int, client_id: str) -> dict:
    # 冻结窗不再封死会话入口：冻结期仍要能开 sess-frz-new 这样的新会话、
    # 打出「新异常」，由冲投裁决按深度档决定能不能冲成功。
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (device_id, client_id, "在线", None, now()),
        )
        sid = cur.lastrowid
        fz = F.get_device_freeze(conn, device_id)
        tag = f"；冻结中({fz['freeze_depth']}·轮{fz['freeze_epoch']})" if fz["freeze"] == "是" else ""
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "开会话", f"{client_id}#{sid}{tag}", now()),
        )
        return row(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def list_wills(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM wills ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM wills WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def attach_will(session_id: int, topic: str, payload: str, qos: int = 1, retain: str = "否") -> dict:
    # 同开会话：附着链在冻结期保持可用，新异常才能显形入廊。
    with db() as conn:
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        if sess["state"] != "在线":
            return {"结果": "拒附", "说明": "仅在线会话可附着遗言"}
        cur = conn.execute(
            "INSERT INTO wills(device_id, session_id, topic, payload, qos, retain, state, at) VALUES (?,?,?,?,?,?,?,?)",
            (sess["device_id"], session_id, topic, payload, qos, retain, "已附着", now()),
        )
        wid = cur.lastrowid
        conn.execute("UPDATE sessions SET attached_will_id=? WHERE id=?", (wid, session_id))
        fz = F.get_device_freeze(conn, sess["device_id"])
        tag = "；冻结期附着" if fz["freeze"] == "是" else ""
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "附着", f"会话{session_id}->遗言{wid}:{topic}{tag}", now()),
        )
        return row(conn.execute("SELECT * FROM wills WHERE id=?", (wid,)).fetchone())


def mark_offline(session_id: int, abnormal: bool = True) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        fz = F.get_device_freeze(conn, sess["device_id"])
        if sess["state"] != "在线":
            return {"结果": "已离线", "会话": sess}
        reason = "异常断开" if abnormal else "主动卸线"
        conn.execute(
            "UPDATE sessions SET state=?, closed_at=? WHERE id=?",
            ("离线", now(), session_id),
        )
        delivery = None
        if abnormal and pol.get("auto_fire") == "是" and sess.get("attached_will_id"):
            will = row(
                conn.execute("SELECT * FROM wills WHERE id=?", (sess["attached_will_id"],)).fetchone()
            )
            if will and will["state"] == "已附着":
                # 入廊即盖冻结轮次戳：冻结期出生 = 当前轮次，供深度裁决区分新异常。
                cur = conn.execute(
                    "INSERT INTO deliveries(will_id, session_id, device_id, topic, payload, state, reason, at, born_epoch) VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        will["id"],
                        session_id,
                        sess["device_id"],
                        will["topic"],
                        will["payload"],
                        "待投",
                        reason,
                        now(),
                        int(fz["freeze_epoch"] or 0),
                    ),
                )
                did = cur.lastrowid
                conn.execute(
                    "UPDATE wills SET state=? WHERE id=?",
                    ("待投", will["id"]),
                )
                delivery = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
                conn.execute(
                    "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
                    (
                        sess["device_id"],
                        "入廊",
                        f"投递{did}:{will['topic']} 原因={reason} 出生轮次={fz['freeze_epoch']}"
                        + ("（冻结期新异常）" if fz["freeze"] == "是" else ""),
                        now(),
                    ),
                )
        elif not abnormal and sess.get("attached_will_id"):
            conn.execute(
                "UPDATE wills SET state=? WHERE id=?",
                ("卸线作废", sess["attached_will_id"]),
            )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "离线", f"会话{session_id}:{reason}", now()),
        )
        sess2 = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        return {"结果": "已离线", "会话": sess2, "投递": delivery, "原因": reason}


def _annotate_phase(conn, d: dict) -> dict:
    fz = F.get_device_freeze(conn, d["device_id"])
    d["冻结阶段"] = F.delivery_phase(d, fz)
    d["冻结开闭"] = fz["freeze"]
    d["深度档"] = fz["freeze_depth"]
    d["冻结轮次"] = fz["freeze_epoch"]
    return d


def list_deliveries(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            data = rows(conn.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT 80").fetchall())
        else:
            data = rows(
                conn.execute(
                    "SELECT * FROM deliveries WHERE device_id=? ORDER BY id DESC LIMIT 80",
                    (device_id,),
                ).fetchall()
            )
        return [_annotate_phase(conn, d) for d in data]


def _record_flush_event(conn, d: dict, kind: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
        (d["device_id"], kind, detail, now()),
    )


def flush_delivery(delivery_id: int) -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
        if d["state"] != "待投":
            # 普通不可冲（已投/作废/半投）也要留事件，和「冻结拦截」在事件读里分得开。
            _record_flush_event(
                conn, d, "冲投失败",
                f"投递{delivery_id}（主题{d['topic']}）状态={d['state']}，非待投不可冲",
            )
            return {"结果": "不可投", "说明": f"投递{delivery_id}当前状态为{d['state']}", "投递": d}

        fz = F.get_device_freeze(conn, d["device_id"])
        block = F.adjudicate(d, fz)
        if block is not None:
            # 冻结裁决拦截：状态保持待投、绝不写收条；事件种类独立为「冻结拦截」。
            _record_flush_event(
                conn, d, "冻结拦截",
                f"投递{delivery_id}（主题{d['topic']}）冲投被拦｜裁决={block['code']}"
                f"｜冻结={block['冻结']}｜深度档={block['深度']}｜阶段={block['阶段']}"
                f"｜出生轮次={d['born_epoch']}｜当前轮次={fz['freeze_epoch']}",
            )
            return {
                "结果": block["结果"],
                "说明": block["说明"],
                "裁决": block["code"],
                "冻结": block["冻结"],
                "深度档": block["深度"],
                "入廊阶段": block["阶段"],
                "投递": d,
            }

        # 放行：正常冲成、落收条。若正处于冻结窗（待投可冲档的冻前待投），
        # 在投递事件里补一句深度放行口径，事件读可旁证裁决面。
        conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", delivery_id))
        conn.execute(
            "UPDATE wills SET state=? WHERE id=?",
            ("已投", d["will_id"]),
        )
        cur = conn.execute(
            "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
            (delivery_id, "OK", f"主题{d['topic']}", now()),
        )
        rid = cur.lastrowid
        note = ""
        verdict = "正常冲投"
        if fz["freeze"] == "是":
            phase = F.delivery_phase(d, fz)
            note = f"；冻结中按深度档[{fz['freeze_depth']}]放行{phase}"
            verdict = F.ALLOW_LEGACY_PENDING
        _record_flush_event(
            conn, d, "投递",
            f"投递{delivery_id}->收条{rid}（主题{d['topic']}）{note}".rstrip(),
        )
        return {
            "结果": "已投",
            "裁决": verdict,
            "冻结": fz["freeze"],
            "深度档": fz["freeze_depth"],
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
            "收条": row(conn.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone()),
        }


def flush_eligibility(delivery_id: int) -> dict:
    """冲投资格旁读：只裁决不落库、不写事件。"""
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"投递ID": delivery_id, "可冲": False, "裁决": "无投递", "说明": f"投递{delivery_id}不存在"}
        fz = F.get_device_freeze(conn, d["device_id"])
        return F.eligibility(d, fz)


def void_delivery(delivery_id: int, reason: str = "作废") -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递"}
        if d["state"] not in ("待投", "半投"):
            return {"结果": "不可作废", "投递": d}
        conn.execute(
            "UPDATE deliveries SET state=?, reason=? WHERE id=?",
            ("作废", reason, delivery_id),
        )
        conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", d["will_id"]))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "作废投递", f"投递{delivery_id}:{reason}", now()),
        )
        return {
            "结果": "已作废",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
        }


def list_receipts(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(
                conn.execute(
                    """
                    SELECT r.* FROM receipts r
                    JOIN deliveries d ON d.id = r.delivery_id
                    ORDER BY r.id DESC LIMIT 80
                    """
                ).fetchall()
            )
        return rows(
            conn.execute(
                """
                SELECT r.* FROM receipts r
                JOIN deliveries d ON d.id = r.delivery_id
                WHERE d.device_id=?
                ORDER BY r.id DESC LIMIT 80
                """,
                (device_id,),
            ).fetchall()
        )


def reconnect(session_id: int, new_client_id: str | None = None) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        fz = F.get_device_freeze(conn, sess["device_id"])
        if fz["freeze"] == "是":
            return {"结果": "冻结拒连", "说明": f"端{sess['device_id']}规钉冻结中（深度档{fz['freeze_depth']}）"}
        void_flag = pol.get("void_on_reconnect") == "是"
        pending = rows(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投'",
                (session_id,),
            ).fetchall()
        )
        actions = []
        if void_flag:
            for p in pending:
                conn.execute(
                    "UPDATE deliveries SET state=?, reason=? WHERE id=?",
                    ("作废", "重连作废", p["id"]),
                )
                conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", p["will_id"]))
                actions.append({"投递ID": p["id"], "动作": "作废"})
        else:
            for p in pending:
                actions.append({"投递ID": p["id"], "动作": "仍待投"})
        cid = new_client_id or sess["client_id"]
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (sess["device_id"], cid, "在线", None, now()),
        )
        new_sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (
                sess["device_id"],
                "重连",
                f"旧{session_id}->新{new_sid};void={void_flag};pending={len(pending)}",
                now(),
            ),
        )
        return {
            "结果": "已重连",
            "旧会话": session_id,
            "新会话": row(conn.execute("SELECT * FROM sessions WHERE id=?", (new_sid,)).fetchone()),
            "规钉作废": "是" if void_flag else "否",
            "待投处置": actions,
        }


def _policy_payload(conn, device_id: int = 1) -> dict:
    p = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
    fz = F.get_device_freeze(conn, device_id)
    return {
        **p,
        "端ID": fz["device_id"],
        "端名": fz["name"],
        # 选中端的冻结开闭与深度档：两格独立旁读，互不覆盖。
        "freeze": fz["freeze"],
        "freeze_depth": fz["freeze_depth"],
        "freeze_epoch": fz["freeze_epoch"],
        "深度档": fz["freeze_depth"],
        "冻结轮次": fz["freeze_epoch"],
        "全局冻结": p.get("freeze", "否"),
    }


def get_policy(device_id: int = 1) -> dict:
    with db() as conn:
        return _policy_payload(conn, device_id)


def set_policy(
    端ID: int = 1,
    ttl_sec: int | None = None,
    auto_fire: str | None = None,
    void_on_reconnect: str | None = None,
    freeze: str | None = None,
    freeze_depth: str | None = None,
) -> dict:
    # 先整包校验，避免半写：深度档非法时不落任何字段。
    depth_norm = F.normalize_depth(freeze_depth) if freeze_depth is not None else None
    if freeze_depth is not None and depth_norm is None:
        return {
            "结果": "深度档非法",
            "说明": f"冻结冲投深度档只支持：{ '、'.join(F.DEPTH_CHOICES) }",
        }
    freeze_norm: str | None = None
    if freeze is not None:
        freeze_norm = "是" if str(freeze).strip() in ("是", "开", "true", "True", "1") else "否"

    global_fields = {
        "ttl_sec": ttl_sec,
        "auto_fire": auto_fire,
        "void_on_reconnect": void_on_reconnect,
    }
    global_fields = {k: v for k, v in global_fields.items() if v is not None}

    with db() as conn:
        if global_fields:
            sets = ", ".join(f"{k}=?" for k in global_fields)
            conn.execute(f"UPDATE policy SET {sets} WHERE id=1", tuple(global_fields.values()))
            conn.execute(
                "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '规钉', ?, ?)",
                (str(global_fields), now()),
            )

        if freeze is not None or freeze_depth is not None:
            fz = F.get_device_freeze(conn, 端ID)
            old_freeze = fz["freeze"]
            new_freeze = freeze_norm if freeze_norm is not None else old_freeze
            new_depth = depth_norm if depth_norm is not None else fz["freeze_depth"]
            new_epoch = fz["freeze_epoch"]
            if old_freeze != "是" and new_freeze == "是":
                # 每开一轮冻结窗，轮次加一；关窗不加、开窗不重置深度。
                new_epoch = int(fz["freeze_epoch"] or 0) + 1
            conn.execute(
                "UPDATE devices SET freeze=?, freeze_depth=?, freeze_epoch=? WHERE id=?",
                (new_freeze, new_depth, new_epoch, 端ID),
            )
            if freeze_norm is not None and freeze_norm != old_freeze:
                conn.execute(
                    "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
                    (
                        端ID,
                        "规钉冻结",
                        f"端{端ID}({fz['name'] or '?'}) 冻结开闭 {old_freeze}->{new_freeze}；冻结轮次={new_epoch}；深度档保持={new_depth}",
                        now(),
                    ),
                )
            elif freeze_norm is not None:
                conn.execute(
                    "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
                    (
                        端ID,
                        "规钉冻结",
                        f"端{端ID}({fz['name'] or '?'}) 冻结开闭保存为{new_freeze}；冻结轮次={new_epoch}；深度档={new_depth}",
                        now(),
                    ),
                )
            if depth_norm is not None:
                conn.execute(
                    "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
                    (
                        端ID,
                        "规钉深度",
                        f"端{端ID}({fz['name'] or '?'}) 冻结冲投深度档保存为[{new_depth}]；冻结开闭={new_freeze}；轮次={new_epoch}",
                        now(),
                    ),
                )
        # 必须在同一连接/事务内回读，避免新连接在提交前读到旧值。
        return _policy_payload(conn, 端ID)


def list_inflight(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM inflight ORDER BY id DESC LIMIT 40").fetchall())
        return rows(
            conn.execute(
                """
                SELECT i.* FROM inflight i
                JOIN sessions s ON s.id = i.session_id
                WHERE s.device_id=?
                ORDER BY i.id DESC LIMIT 40
                """,
                (device_id,),
            ).fetchall()
        )


def half_start(session_id: int, kind: str = "投递") -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        fz = F.get_device_freeze(conn, sess["device_id"])
        if fz["freeze"] == "是":
            return {"结果": "冻结拒半投", "说明": f"端{sess['device_id']}规钉冻结中（深度档{fz['freeze_depth']}）"}
        snap = (
            f"ttl={pol['ttl_sec']};auto={pol['auto_fire']};void={pol['void_on_reconnect']}"
            f";freeze={fz['freeze']};depth={fz['freeze_depth']};epoch={fz['freeze_epoch']}"
        )
        pending = row(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投' ORDER BY id LIMIT 1",
                (session_id,),
            ).fetchone()
        )
        target = f"delivery:{pending['id']}" if pending else f"session:{session_id}"
        if pending:
            conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("半投", pending["id"]))
        cur = conn.execute(
            "INSERT INTO inflight(session_id, kind, target, state, policy_snap, at) VALUES (?,?,?,?,?,?)",
            (session_id, kind, target, "进行中", snap, now()),
        )
        hid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "半投起", f"inflight{hid}:{target}", now()),
        )
        return row(conn.execute("SELECT * FROM inflight WHERE id=?", (hid,)).fetchone())


def half_finish(inflight_id: int, success: bool = True) -> dict:
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可收", "半投": inf}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (inf["session_id"],)).fetchone())
        device_id = sess["device_id"] if sess else 1

        # 半投收口若指向一笔投递，同样过冻结深度裁决，避免在途路径绕开冲投口径落收条。
        target_delivery = None
        block = None
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            target_delivery = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
            if target_delivery and target_delivery["state"] == "半投":
                fz = F.get_device_freeze(conn, device_id)
                block = F.adjudicate(target_delivery, fz)

        if block is not None:
            did = target_delivery["id"]
            conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("待投", did))
            conn.execute("UPDATE inflight SET state=? WHERE id=?", ("冻结回退", inflight_id))
            _record_flush_event(
                conn, target_delivery, "冻结拦截",
                f"半投收口 inflight{inflight_id}->投递{did} 被冻结裁决拦截｜裁决={block['code']}"
                f"｜深度档={block['深度']}｜阶段={block['阶段']}（在途半投不得绕开口径落收条）",
            )
            return {
                "结果": "冻结拒半收",
                "说明": block["说明"],
                "裁决": block["code"],
                "半投": row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone()),
            }

        new_state = "完成" if success else "失败回退"
        conn.execute("UPDATE inflight SET state=? WHERE id=?", (new_state, inflight_id))
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            if success:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", did))
                d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
                if d:
                    conn.execute("UPDATE wills SET state=? WHERE id=?", ("已投", d["will_id"]))
                    conn.execute(
                        "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
                        (did, "OK", "半投收口", now()),
                    )
            else:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("待投", did))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "半投收", f"inflight{inflight_id}:{new_state}", now()),
        )
        return {
            "结果": new_state,
            "半投": row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone()),
        }


def list_events(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM events WHERE device_id=? ORDER BY id DESC LIMIT 100",
                (device_id,),
            ).fetchall()
        )


def get_verify(device_id: int = 1) -> dict:
    with db() as conn:
        proj = rows(
            conn.execute(
                "SELECT * FROM verify_proj WHERE device_id=? ORDER BY id DESC LIMIT 20",
                (device_id,),
            ).fetchall()
        )
        fz = F.get_device_freeze(conn, device_id)
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state IN ('待投','半投')",
            (device_id,),
        ).fetchone()["c"]
        receipts = conn.execute(
            """
            SELECT COUNT(*) AS c FROM receipts r
            JOIN deliveries d ON d.id = r.delivery_id
            WHERE d.device_id=?
            """,
            (device_id,),
        ).fetchone()["c"]
        blocked_pending = conn.execute(
            """
            SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投'
            AND born_epoch = ?
            """,
            (device_id, int(fz["freeze_epoch"] or 0)) if fz["freeze"] == "是" else (device_id, -1),
        ).fetchone()["c"]
        measured = f"在线{online}/在途{pending}/收条{receipts}"
        return {
            "投影列表": proj,
            "实测": measured,
            "在线": online,
            "在途": pending,
            "收条数": receipts,
            "冻结": fz["freeze"],
            "深度档": fz["freeze_depth"],
            "冻结轮次": fz["freeze_epoch"],
            "冻结期新异常待投": blocked_pending if fz["freeze"] == "是" else 0,
        }


def set_verify(device_id: int, kind: str, projection: str) -> dict:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO verify_proj(device_id, kind, projection, at) VALUES (?,?,?,?)",
            (device_id, kind, projection, now()),
        )
        vid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "互证投影", f"{kind}:{projection}", now()),
        )
        return row(conn.execute("SELECT * FROM verify_proj WHERE id=?", (vid,)).fetchone())
