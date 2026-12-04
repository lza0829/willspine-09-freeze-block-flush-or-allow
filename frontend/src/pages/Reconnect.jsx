import React, { useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Reconnect() {
  const [sid, setSid] = useState(1);
  const [ncid, setNcid] = useState("cli-re-01");
  const [msg, setMsg] = useState("");
  const go = async () => {
    setMsg(formatResult(await api.reconnect({
      会话ID: sid, 新客户端号: ncid || null,
    })));
  };
  return (
    <div>
      <h1>重连口</h1>
      <p className="lead">旧会话离线后重新拉起。规钉若开「重连作废」，待投遗言会被废掉；否则仍待投。</p>
      <div className="row">
        <label>旧会话ID<input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 1)} /></label>
        <label>新客户端号<input value={ncid} onChange={(e) => setNcid(e.target.value)} /></label>
        <button onClick={go}>重连</button>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
