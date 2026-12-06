from __future__ import annotations
from app.db import db, init_schema
from app.services.common import now


def seed_if_empty() -> None:
    with db() as conn:
        init_schema(conn)
        n = conn.execute("SELECT COUNT(*) AS c FROM devices").fetchone()["c"]
        if n:
            return
        t = now()
        conn.executemany(
            "INSERT INTO devices(id, name, site, active, freeze, freeze_depth, freeze_epoch) VALUES (?,?,?,?,?,?,?)",
            [
                (1, "边端甲", "仓东", "是", "否", "全拒冲", 0),
                (2, "边端乙", "仓西", "是", "否", "全拒冲", 0),
                (3, "边端丙", "仓北", "是", "否", "全拒冲", 0),
            ],
        )
        conn.execute(
            "INSERT INTO policy(id, ttl_sec, auto_fire, void_on_reconnect, freeze) VALUES (1, 300, '是', '否', '否')"
        )
        conn.execute(
            "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (1, 1, 'cli-jia-01', '在线', NULL, ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (2, 2, 'cli-yi-01', '在线', NULL, ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO wills(id, device_id, session_id, topic, payload, qos, retain, state, at) VALUES (1, 1, 1, 'edge/jia/lwt', 'offline-jia', 1, '否', '已附着', ?)",
            (t,),
        )
        conn.execute("UPDATE sessions SET attached_will_id=1 WHERE id=1")
        conn.execute(
            "INSERT INTO verify_proj(id, device_id, kind, projection, at) VALUES (1, 1, '会话册', '甲在线且遗言已附着', ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '种子', '会话甲附着遗言格1', ?)",
            (t,),
        )

        # ---- 冻结冲投深度走查的定型对照袋（初始即待投，冻结前可冲） ----
        # 甲侧主标袋 d-frz-pend：冻结试验的开场试冲对象。
        conn.execute(
            "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (3, 1, 'sess-d-frz-pend', '在线', NULL, ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO wills(id, device_id, session_id, topic, payload, qos, retain, state, at) VALUES (2, 1, 3, 'frz/d-frz-pend', '单号 d-frz-pend｜边端甲投递廊定型待投袋', 1, '否', '待投', ?)",
            (t,),
        )
        conn.execute("UPDATE sessions SET attached_will_id=2 WHERE id=3")
        conn.execute(
            "INSERT INTO deliveries(id, will_id, session_id, device_id, topic, payload, state, reason, at, born_epoch) VALUES (1, 2, 3, 1, 'frz/d-frz-pend', '单号 d-frz-pend｜边端甲投递廊定型待投袋', '待投', '异常断开', ?, 0)",
            (t,),
        )
        # 甲侧第二深度轮标识袋 frz-pend-pack2（标识必须与 d-frz-pend 不同）。
        conn.execute(
            "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (4, 1, 'sess-frz-pack2', '在线', NULL, ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO wills(id, device_id, session_id, topic, payload, qos, retain, state, at) VALUES (3, 1, 4, 'frz/frz-pend-pack2', '单号 frz-pend-pack2｜甲侧第二冻结轮待投袋', 1, '否', '待投', ?)",
            (t,),
        )
        conn.execute("UPDATE sessions SET attached_will_id=3 WHERE id=4")
        conn.execute(
            "INSERT INTO deliveries(id, will_id, session_id, device_id, topic, payload, state, reason, at, born_epoch) VALUES (2, 3, 4, 1, 'frz/frz-pend-pack2', '单号 frz-pend-pack2｜甲侧第二冻结轮待投袋', '待投', '异常断开', ?, 0)",
            (t,),
        )
        # 乙侧对照袋 unfrz-eth：乙端冻结开闭恒为否，两档深度下都必须能冲成功。
        conn.execute(
            "INSERT INTO sessions(id, device_id, client_id, state, attached_will_id, opened_at) VALUES (5, 2, 'sess-unfrz-eth', '在线', NULL, ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO wills(id, device_id, session_id, topic, payload, qos, retain, state, at) VALUES (4, 2, 5, 'frz/unfrz-eth', '单号 unfrz-eth｜边端乙未冻结对照袋', 1, '否', '待投', ?)",
            (t,),
        )
        conn.execute("UPDATE sessions SET attached_will_id=4 WHERE id=5")
        conn.execute(
            "INSERT INTO deliveries(id, will_id, session_id, device_id, topic, payload, state, reason, at, born_epoch) VALUES (3, 4, 5, 2, 'frz/unfrz-eth', '单号 unfrz-eth｜边端乙未冻结对照袋', '待投', '异常断开', ?, 0)",
            (t,),
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '种子', '冻结深度走查袋就位：甲 d-frz-pend#投递1、frz-pend-pack2#投递2', ?)",
            (t,),
        )
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (2, '种子', '乙侧对照袋 unfrz-eth#投递3（乙端不冻结）', ?)",
            (t,),
        )
