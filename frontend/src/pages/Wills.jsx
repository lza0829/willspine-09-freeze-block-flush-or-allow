import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Wills() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const load = async () => setList((await api.wills(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);
  return (
    <div>
      <h1>遗言格</h1>
      <p className="lead">已登记遗言主题、载荷与附着状态。异常断开后这里会跟投递廊联动。</p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>会话</th><th>主题</th><th>载荷</th><th>QoS</th><th>状态</th><th>时间</th></tr></thead>
          <tbody>
            {list.map((w) => (
              <tr key={w.id}>
                <td>{w.id}</td><td>{w.session_id}</td><td>{w.topic}</td>
                <td>{w.payload}</td><td>{w.qos}</td><td>{w.state}</td><td>{w.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
