import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Sessions() {
  const [ov, setOv] = useState(null);
  const [list, setList] = useState([]);
  const [did, setDid] = useState(1);
  const [cid, setCid] = useState("cli-new-01");
  const [msg, setMsg] = useState("");
  const load = async () => {
    setOv(await api.overview(did));
    setList((await api.sessions(did)).列表 || []);
  };
  useEffect(() => { load().catch(console.error); }, [did]);
  const open = async () => {
    setMsg(formatResult(await api.openSession({ 端ID: did, 客户端号: cid })));
    await load();
  };
  return (
    <div>
      <h1>会话簿</h1>
      <p className="lead">登记边端会话在线态。会话要挂遗言，才进后续离线投递链路。</p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>客户端号<input value={cid} onChange={(e) => setCid(e.target.value)} /></label>
        <button onClick={open}>开会话</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      {ov && (
        <div className="kpi">
          <div className="cell"><div className="n">{ov.在线会话}</div><div className="l">在线会话</div></div>
          <div className="cell"><div className="n">{ov.附着遗言}</div><div className="l">附着遗言</div></div>
          <div className="cell"><div className="n">{ov.待投条数}</div><div className="l">待投条数</div></div>
          <div className="cell"><div className="n">{ov.端?.name || "-"}</div><div className="l">当前端</div></div>
        </div>
      )}
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>端</th><th>客户端</th><th>状态</th><th>遗言ID</th><th>开时</th></tr></thead>
          <tbody>
            {list.map((s) => (
              <tr key={s.id}>
                <td>{s.id}</td><td>{s.device_id}</td><td>{s.client_id}</td>
                <td>{s.state}</td><td>{s.attached_will_id || "-"}</td><td>{s.opened_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
