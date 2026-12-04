import React, { useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Attach() {
  const [sid, setSid] = useState(1);
  const [topic, setTopic] = useState("edge/jia/lwt");
  const [payload, setPayload] = useState("offline");
  const [qos, setQos] = useState(1);
  const [retain, setRetain] = useState("否");
  const [msg, setMsg] = useState("");
  const go = async () => {
    setMsg(formatResult(await api.attach({
      会话ID: sid, 主题: topic, 载荷: payload, QoS: qos, 保留: retain,
    })));
  };
  return (
    <div>
      <h1>附着条</h1>
      <p className="lead">给在线会话钉一条遗言主题与载荷。只有在线会话允许附着。</p>
      <div className="row">
        <label>会话ID<input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 1)} /></label>
        <label>主题<input value={topic} onChange={(e) => setTopic(e.target.value)} /></label>
        <label>载荷<input value={payload} onChange={(e) => setPayload(e.target.value)} /></label>
        <label>QoS<input type="number" value={qos} onChange={(e) => setQos(+e.target.value || 0)} /></label>
        <label>保留
          <select value={retain} onChange={(e) => setRetain(e.target.value)}>
            <option value="否">否</option>
            <option value="是">是</option>
          </select>
        </label>
        <button onClick={go}>附着</button>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
