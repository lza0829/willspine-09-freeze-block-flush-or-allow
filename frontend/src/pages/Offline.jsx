import React, { useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Offline() {
  const [sid, setSid] = useState(1);
  const [abn, setAbn] = useState("是");
  const [msg, setMsg] = useState("");
  const go = async () => {
    setMsg(formatResult(await api.offline({ 会话ID: sid, 异常: abn === "是" })));
  };
  return (
    <div>
      <h1>离线槌</h1>
      <p className="lead">标记会话离线。异常断开且规钉允许自动投递时，会把附着遗言推进投递廊。</p>
      <div className="row">
        <label>会话ID<input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 1)} /></label>
        <label>异常断开
          <select value={abn} onChange={(e) => setAbn(e.target.value)}>
            <option value="是">是</option>
            <option value="否">否（主动卸线）</option>
          </select>
        </label>
        <button onClick={go}>打离线</button>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
